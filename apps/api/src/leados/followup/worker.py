"""Transactional outbox worker with atomic opt-out Gate 3, bounded retries, and DLQ."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from leados.db.store import LeadOSStore
from leados.followup.channels import ChannelAdapter
from leados.followup.retry import FailureKind, classify_exception, compute_backoff_seconds
from leados.observability.logging import get_logger
from leados.security.outbound_policy import validate_outbound_message

logger = get_logger("leados.followup.worker")


class OutboxWorker:
    def __init__(
        self,
        *,
        store: LeadOSStore,
        channel_adapter: ChannelAdapter,
        worker_id: str = "worker-1",
        stale_lock_seconds: int = 300,
    ) -> None:
        self._store = store
        self._adapter = channel_adapter
        self._worker_id = worker_id
        self._stale_lock_seconds = stale_lock_seconds

    async def process_one(self, *, correlation_id: str = "outbox-worker") -> dict[str, Any] | None:
        job = self._store.claim_next_followup_job(
            worker_id=self._worker_id,
            stale_lock_seconds=self._stale_lock_seconds,
        )
        if job is None:
            return None

        job_id = job["id"]
        lead_id = job["lead_id"]
        payload = job.get("payload") or {}
        body = str(payload.get("body") or "")
        attempt = int(job.get("attempts", 0)) + 1
        max_attempts = int(job.get("max_attempts", 4))

        # GATE 3: Atomic pre-send opt-out verification right before dispatch
        if self._store.is_lead_opted_out(lead_id):
            updated = self._store.update_followup_job(
                job_id,
                {"status": "blocked_opt_out", "last_error": "opt_out_gate_3_blocked", "attempts": attempt},
            )
            self._store.append_audit_log(
                lead_id=lead_id,
                actor_type="worker",
                actor_id=self._worker_id,
                action="followup.blocked_opt_out",
                entity_type="follow_up_job",
                entity_id=job_id,
                correlation_id=correlation_id,
                after_state={"status": "blocked_opt_out"},
            )
            return updated

        # Defense-in-depth policy check prior to channel send
        pol = validate_outbound_message(
            body,
            is_opted_out=False,
            allow_booking_link=(job["job_type"] in ("hot_booking_link", "meeting_confirmation")),
        )
        if not pol.passed:
            updated = self._store.update_followup_job(
                job_id,
                {"status": "dlq", "last_error": f"policy_violation:{','.join(pol.violations)}", "attempts": attempt},
            )
            self._store.append_audit_log(
                lead_id=lead_id,
                actor_type="worker",
                actor_id=self._worker_id,
                action="followup.policy_blocked",
                entity_type="follow_up_job",
                entity_id=job_id,
                correlation_id=correlation_id,
                after_state={"violations": pol.violations},
            )
            return updated

        try:
            receipt = await self._adapter.send(
                channel=job["channel"],
                recipient=payload.get("recipient_email"),
                body=body,
                metadata={"job_id": job_id, "job_type": job["job_type"]},
            )
            now_iso = datetime.now(UTC).isoformat()
            msg = self._store.append_message(
                lead_id=lead_id,
                channel=job["channel"],
                direction="outbound",
                sender_type="system",
                body=body,
                prompt_version=payload.get("prompt_version"),
                delivery_status="sent",
                metadata={"external_id": receipt.external_id, "provider": receipt.provider, "job_type": job["job_type"]},
            )
            updated = self._store.update_followup_job(
                job_id,
                {"status": "sent", "attempts": attempt, "sent_at": now_iso, "message_id": msg["id"], "last_error": None},
            )
            self._store.append_audit_log(
                lead_id=lead_id,
                actor_type="worker",
                actor_id=self._worker_id,
                action="followup.sent",
                entity_type="follow_up_job",
                entity_id=job_id,
                correlation_id=correlation_id,
                after_state={"provider": receipt.provider, "external_id": receipt.external_id},
            )
            return updated
        except Exception as exc:
            kind = classify_exception(exc)
            err_text = str(exc)[:300]
            if kind == FailureKind.TRANSIENT and attempt < max_attempts:
                delay = compute_backoff_seconds(attempt)
                next_at = (datetime.now(UTC) + timedelta(seconds=delay)).isoformat()
                updated = self._store.update_followup_job(
                    job_id,
                    {"status": "retry_scheduled", "attempts": attempt, "next_retry_at": next_at, "last_error": err_text},
                )
                logger.warning("followup_retry_scheduled", job_id=job_id, attempt=attempt, delay_s=delay)
                return updated

            # Permanent failure or retry budget exhausted -> DLQ + Human Review task
            updated = self._store.update_followup_job(
                job_id,
                {"status": "dlq", "attempts": attempt, "last_error": err_text},
            )
            self._store.create_review_task(
                {
                    "lead_id": lead_id,
                    "task_type": "retry_exhausted",
                    "priority": "high",
                    "proposed_payload": {"job_id": job_id, "error": err_text, "attempts": attempt},
                }
            )
            self._store.append_audit_log(
                lead_id=lead_id,
                actor_type="worker",
                actor_id=self._worker_id,
                action="followup.moved_to_dlq",
                entity_type="follow_up_job",
                entity_id=job_id,
                correlation_id=correlation_id,
                after_state={"error": err_text, "failure_kind": kind.value, "attempts": attempt},
            )
            return updated

    async def drain(self, *, max_jobs: int = 25, correlation_id: str = "outbox-drain") -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        for _ in range(max_jobs):
            res = await self.process_one(correlation_id=correlation_id)
            if res is None:
                break
            results.append(res)
        return results
