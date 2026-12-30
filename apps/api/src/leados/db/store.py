"""Repository contract and thread-safe in-memory store enforcing all DB invariants."""

from __future__ import annotations

import copy
import threading
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from leados.normalisation.schemas import LeadStatus, NormalisedEvent


class ImmutableTableError(RuntimeError):
    """Raised if caller attempts to mutate or delete an append-only ledger record."""


class OptimisticLockError(RuntimeError):
    """Raised when a concurrent writer incremented lead.version."""


class DuplicateKeyError(RuntimeError):
    """Raised on UNIQUE constraint conflict."""


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _now() -> datetime:
    return datetime.now(UTC)


def _uuid() -> str:
    return str(uuid.uuid4())


class LeadOSStore(Protocol):
    """Storage abstraction implemented by InMemoryLeadOSStore and PostgresLeadOSStore."""

    backend_name: str

    def check_health(self) -> bool: ...
    def record_inbound_event(self, event: NormalisedEvent, *, signature_valid: bool, correlation_id: str) -> tuple[dict[str, Any], bool]: ...
    def resolve_or_create_lead(self, event: NormalisedEvent, *, is_synthetic: bool = False) -> tuple[dict[str, Any], bool]: ...
    def update_event_status(self, event_id: str, *, lead_id: str | None = None, status: str, last_error: str | None = None, increment_attempt: bool = False) -> dict[str, Any]: ...
    def append_message(self, *, lead_id: str, channel: str, direction: str, sender_type: str, body: str, inbound_event_id: str | None = None, prompt_version: str | None = None, delivery_status: str = "received", metadata: dict[str, Any] | None = None) -> dict[str, Any]: ...
    def get_messages(self, lead_id: str, limit: int = 20) -> list[dict[str, Any]]: ...
    def get_lead(self, lead_id: str) -> dict[str, Any] | None: ...
    def list_leads(self, *, tier: str | None = None, status: str | None = None, channel: str | None = None, opt_out: bool | None = None, min_score: int | None = None, search: str | None = None, is_synthetic: bool | None = None, limit: int = 50, offset: int = 0) -> tuple[list[dict[str, Any]], int]: ...
    def update_lead_state(self, lead_id: str, *, expected_version: int, updates: dict[str, Any]) -> dict[str, Any]: ...
    def record_opt_out(self, *, lead_id: str, channel: str, source: str, evidence_text: str | None, actor_id: str, is_re_opt_in: bool = False) -> dict[str, Any]: ...
    def is_lead_opted_out(self, lead_id: str) -> bool: ...
    def save_qualification_run(self, data: dict[str, Any]) -> dict[str, Any]: ...
    def get_latest_qualification_run(self, lead_id: str) -> dict[str, Any] | None: ...
    def save_lead_score(self, data: dict[str, Any]) -> dict[str, Any]: ...
    def get_latest_score(self, lead_id: str) -> dict[str, Any] | None: ...
    def save_routing_decision(self, data: dict[str, Any]) -> dict[str, Any]: ...
    def get_latest_routing(self, lead_id: str) -> dict[str, Any] | None: ...
    def create_review_task(self, data: dict[str, Any]) -> dict[str, Any]: ...
    def get_review_task(self, task_id: str) -> dict[str, Any] | None: ...
    def list_review_tasks(self, *, status: str | None = None, limit: int = 50) -> list[dict[str, Any]]: ...
    def resolve_review_task(self, task_id: str, *, status: str, reviewer_id: str, reviewer_notes: str | None) -> dict[str, Any]: ...
    def enqueue_followup_job(self, data: dict[str, Any]) -> tuple[dict[str, Any], bool]: ...
    def get_followup_job(self, job_id: str) -> dict[str, Any] | None: ...
    def list_followup_jobs(self, *, status: str | None = None, lead_id: str | None = None, limit: int = 100) -> list[dict[str, Any]]: ...
    def claim_next_followup_job(self, *, worker_id: str, stale_lock_seconds: int = 300) -> dict[str, Any] | None: ...
    def update_followup_job(self, job_id: str, updates: dict[str, Any]) -> dict[str, Any]: ...
    def cancel_pending_followups(self, lead_id: str, *, reason_status: str = "cancelled") -> int: ...
    def create_meeting(self, data: dict[str, Any]) -> dict[str, Any]: ...
    def get_meeting(self, meeting_id: str) -> dict[str, Any] | None: ...
    def list_meetings(self, *, lead_id: str | None = None, status: str | None = None, limit: int = 50) -> list[dict[str, Any]]: ...
    def update_meeting(self, meeting_id: str, updates: dict[str, Any]) -> dict[str, Any]: ...
    def append_audit_log(self, *, lead_id: str | None, actor_type: str, actor_id: str, action: str, entity_type: str, entity_id: str | None, correlation_id: str, before_state: dict[str, Any] | None = None, after_state: dict[str, Any] | None = None, metadata: dict[str, Any] | None = None) -> dict[str, Any]: ...
    def list_audit_logs(self, *, lead_id: str | None = None, action: str | None = None, actor_type: str | None = None, correlation_id: str | None = None, limit: int = 100) -> list[dict[str, Any]]: ...
    def get_timeline(self, lead_id: str) -> list[dict[str, Any]]: ...
    def save_checkpoint(self, *, thread_id: str, state_payload: dict[str, Any], status: str = "active") -> dict[str, Any]: ...
    def get_latest_checkpoint(self, thread_id: str) -> dict[str, Any] | None: ...
    def save_eval_run(self, run: dict[str, Any], case_results: list[dict[str, Any]]) -> dict[str, Any]: ...
    def list_eval_runs(self) -> list[dict[str, Any]]: ...
    def get_eval_run(self, run_id: str) -> dict[str, Any] | None: ...
    def get_dlq_items(self) -> dict[str, list[dict[str, Any]]]: ...
    def get_analytics_overview(self) -> dict[str, Any]: ...
    def get_analytics_funnel(self) -> dict[str, Any]: ...


class InMemoryLeadOSStore:
    """Thread-safe store replicating PostgreSQL constraints for local dev & tests."""

    backend_name = "memory"

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self.leads: dict[str, dict[str, Any]] = {}
        self.identities: dict[tuple[str, str], str] = {}  # (type, value) -> lead_id
        self.inbound_events: dict[str, dict[str, Any]] = {}
        self._event_by_idemp: dict[str, str] = {}
        self._event_by_provider_id: dict[str, str] = {}
        self.messages: list[dict[str, Any]] = []
        self.qualification_runs: dict[str, dict[str, Any]] = {}
        self.lead_scores: list[dict[str, Any]] = []
        self.routing_decisions: list[dict[str, Any]] = []
        self.review_tasks: dict[str, dict[str, Any]] = {}
        self.follow_up_jobs: dict[str, dict[str, Any]] = {}
        self._followup_by_idemp: dict[str, str] = {}
        self.meetings: dict[str, dict[str, Any]] = {}
        self._meeting_by_ext_id: dict[str, str] = {}
        self.opt_out_events: list[dict[str, Any]] = []
        self.audit_logs: list[dict[str, Any]] = []
        self.checkpoints: dict[str, list[dict[str, Any]]] = {}
        self.eval_runs: dict[str, dict[str, Any]] = {}
        self.eval_case_results: dict[str, list[dict[str, Any]]] = {}

    def check_health(self) -> bool:
        return True

    def record_inbound_event(
        self,
        event: NormalisedEvent,
        *,
        signature_valid: bool,
        correlation_id: str,
    ) -> tuple[dict[str, Any], bool]:
        """Returns (event_record, is_duplicate)."""
        with self._lock:
            if event.idempotency_key in self._event_by_idemp:
                existing = self.inbound_events[self._event_by_idemp[event.idempotency_key]]
                return copy.deepcopy(existing), True
            if event.provider_event_id and event.provider_event_id in self._event_by_provider_id:
                existing = self.inbound_events[self._event_by_provider_id[event.provider_event_id]]
                return copy.deepcopy(existing), True

            eid = _uuid()
            rec: dict[str, Any] = {
                "id": eid,
                "lead_id": None,
                "channel": event.channel.value,
                "provider_event_id": event.provider_event_id,
                "idempotency_key": event.idempotency_key,
                "payload_hash": event.payload_hash,
                "raw_payload": copy.deepcopy(event.raw_payload),
                "signature_valid": signature_valid,
                "processing_status": "received",
                "attempt_count": 0,
                "last_error": None,
                "correlation_id": correlation_id,
                "received_at": (event.received_at or _now()).isoformat(),
                "processed_at": None,
            }
            self.inbound_events[eid] = rec
            self._event_by_idemp[event.idempotency_key] = eid
            if event.provider_event_id:
                self._event_by_provider_id[event.provider_event_id] = eid
            return copy.deepcopy(rec), False

    def resolve_or_create_lead(
        self, event: NormalisedEvent, *, is_synthetic: bool = False
    ) -> tuple[dict[str, Any], bool]:
        """Returns (lead_record, created_new)."""
        with self._lock:
            matched_lead_id: str | None = None
            for ident in event.identities:
                key = (ident.identity_type, ident.identity_value.lower())
                if key in self.identities:
                    matched_lead_id = self.identities[key]
                    break

            if matched_lead_id and matched_lead_id in self.leads:
                lead = self.leads[matched_lead_id]
                # Backfill missing canonical profile fields safely
                if not lead["full_name"] and event.full_name:
                    lead["full_name"] = event.full_name
                if not lead["primary_email"] and event.email:
                    lead["primary_email"] = event.email
                if not lead["primary_phone"] and event.phone:
                    lead["primary_phone"] = event.phone
                if not lead["company_name"] and event.company_name:
                    lead["company_name"] = event.company_name
                for ident in event.identities:
                    self.identities.setdefault(
                        (ident.identity_type, ident.identity_value.lower()), matched_lead_id
                    )
                lead["updated_at"] = _now_iso()
                return copy.deepcopy(lead), False

            lid = _uuid()
            now = _now_iso()
            lead = {
                "id": lid,
                "full_name": event.full_name,
                "primary_email": event.email,
                "primary_phone": event.phone,
                "company_name": event.company_name,
                "status": LeadStatus.NEW.value,
                "current_tier": "unscored",
                "current_score": None,
                "current_confidence": None,
                "opt_out": False,
                "opt_out_at": None,
                "opt_out_reason": None,
                "source_channel": event.channel.value,
                "clarification_turns": 0,
                "is_synthetic": is_synthetic,
                "version": 1,
                "created_at": now,
                "updated_at": now,
            }
            self.leads[lid] = lead
            for ident in event.identities:
                self.identities[(ident.identity_type, ident.identity_value.lower())] = lid
            return copy.deepcopy(lead), True

    def update_event_status(
        self,
        event_id: str,
        *,
        lead_id: str | None = None,
        status: str,
        last_error: str | None = None,
        increment_attempt: bool = False,
    ) -> dict[str, Any]:
        with self._lock:
            rec = self.inbound_events[event_id]
            if lead_id is not None:
                rec["lead_id"] = lead_id
            rec["processing_status"] = status
            if last_error is not None:
                rec["last_error"] = last_error
            if increment_attempt:
                rec["attempt_count"] += 1
            if status in ("completed", "failed", "dlq"):
                rec["processed_at"] = _now_iso()
            return copy.deepcopy(rec)

    def append_message(
        self,
        *,
        lead_id: str,
        channel: str,
        direction: str,
        sender_type: str,
        body: str,
        inbound_event_id: str | None = None,
        prompt_version: str | None = None,
        delivery_status: str = "received",
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            rec = {
                "id": _uuid(),
                "lead_id": lead_id,
                "inbound_event_id": inbound_event_id,
                "channel": channel,
                "direction": direction,
                "sender_type": sender_type,
                "body": body,
                "metadata": copy.deepcopy(metadata or {}),
                "prompt_version": prompt_version,
                "delivery_status": delivery_status,
                "created_at": _now_iso(),
            }
            self.messages.append(rec)
            return copy.deepcopy(rec)

    def get_messages(self, lead_id: str, limit: int = 20) -> list[dict[str, Any]]:
        with self._lock:
            items = [m for m in self.messages if m["lead_id"] == lead_id]
            return copy.deepcopy(items[-limit:])

    def get_lead(self, lead_id: str) -> dict[str, Any] | None:
        with self._lock:
            lead = self.leads.get(lead_id)
            return copy.deepcopy(lead) if lead else None

    def list_leads(
        self,
        *,
        tier: str | None = None,
        status: str | None = None,
        channel: str | None = None,
        opt_out: bool | None = None,
        min_score: int | None = None,
        search: str | None = None,
        is_synthetic: bool | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[dict[str, Any]], int]:
        with self._lock:
            items = list(self.leads.values())
            if tier:
                items = [l for l in items if l["current_tier"] == tier]
            if status:
                items = [l for l in items if l["status"] == status]
            if channel:
                items = [l for l in items if l["source_channel"] == channel]
            if opt_out is not None:
                items = [l for l in items if l["opt_out"] is opt_out]
            if min_score is not None:
                items = [l for l in items if (l["current_score"] or -1) >= min_score]
            if is_synthetic is not None:
                items = [l for l in items if l["is_synthetic"] is is_synthetic]
            if search:
                q = search.lower().strip()
                items = [
                    l for l in items
                    if q in (l.get("full_name") or "").lower()
                    or q in (l.get("primary_email") or "").lower()
                    or q in (l.get("company_name") or "").lower()
                ]
            items.sort(key=lambda l: (l["current_score"] if l["current_score"] is not None else -1, l["updated_at"]), reverse=True)
            total = len(items)
            return copy.deepcopy(items[offset : offset + limit]), total

    def update_lead_state(
        self,
        lead_id: str,
        *,
        expected_version: int,
        updates: dict[str, Any],
    ) -> dict[str, Any]:
        with self._lock:
            lead = self.leads[lead_id]
            if lead["version"] != expected_version:
                raise OptimisticLockError(
                    f"Lead {lead_id} version mismatch: expected {expected_version}, got {lead['version']}"
                )
            for k, v in updates.items():
                if k in ("id", "created_at", "version"):
                    continue
                lead[k] = v
            lead["version"] += 1
            lead["updated_at"] = _now_iso()
            return copy.deepcopy(lead)

    def record_opt_out(
        self,
        *,
        lead_id: str,
        channel: str,
        source: str,
        evidence_text: str | None,
        actor_id: str,
        is_re_opt_in: bool = False,
    ) -> dict[str, Any]:
        with self._lock:
            ev = {
                "id": _uuid(),
                "lead_id": lead_id,
                "channel": channel,
                "source": source,
                "evidence_text": evidence_text,
                "is_re_opt_in": is_re_opt_in,
                "actor_id": actor_id,
                "created_at": _now_iso(),
            }
            self.opt_out_events.append(ev)
            lead = self.leads[lead_id]
            if is_re_opt_in:
                lead["opt_out"] = False
                lead["opt_out_at"] = None
                lead["opt_out_reason"] = None
            else:
                lead["opt_out"] = True
                lead["opt_out_at"] = ev["created_at"]
                lead["opt_out_reason"] = source
                lead["status"] = LeadStatus.OPTED_OUT.value
            lead["version"] += 1
            lead["updated_at"] = ev["created_at"]
            return copy.deepcopy(ev)

    def is_lead_opted_out(self, lead_id: str) -> bool:
        with self._lock:
            lead = self.leads.get(lead_id)
            return bool(lead and lead["opt_out"])

    def save_qualification_run(self, data: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            rec = copy.deepcopy(data)
            rec.setdefault("id", _uuid())
            rec.setdefault("started_at", _now_iso())
            self.qualification_runs[rec["id"]] = rec
            return copy.deepcopy(rec)

    def get_latest_qualification_run(self, lead_id: str) -> dict[str, Any] | None:
        with self._lock:
            runs = [r for r in self.qualification_runs.values() if r["lead_id"] == lead_id]
            if not runs:
                return None
            runs.sort(key=lambda r: r["started_at"], reverse=True)
            return copy.deepcopy(runs[0])

    def save_lead_score(self, data: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            rec = copy.deepcopy(data)
            rec.setdefault("id", _uuid())
            rec.setdefault("created_at", _now_iso())
            self.lead_scores.append(rec)
            return copy.deepcopy(rec)

    def get_latest_score(self, lead_id: str) -> dict[str, Any] | None:
        with self._lock:
            scores = [s for s in self.lead_scores if s["lead_id"] == lead_id]
            return copy.deepcopy(scores[-1]) if scores else None

    def save_routing_decision(self, data: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            rec = copy.deepcopy(data)
            rec.setdefault("id", _uuid())
            rec.setdefault("created_at", _now_iso())
            self.routing_decisions.append(rec)
            return copy.deepcopy(rec)

    def get_latest_routing(self, lead_id: str) -> dict[str, Any] | None:
        with self._lock:
            items = [r for r in self.routing_decisions if r["lead_id"] == lead_id]
            return copy.deepcopy(items[-1]) if items else None

    def create_review_task(self, data: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            rec = copy.deepcopy(data)
            rec.setdefault("id", _uuid())
            rec.setdefault("status", "open")
            rec.setdefault("priority", "normal")
            rec.setdefault("created_at", _now_iso())
            rec.setdefault("sla_due_at", (_now() + timedelta(hours=4 if rec["priority"] == "high" else 24)).isoformat())
            self.review_tasks[rec["id"]] = rec
            return copy.deepcopy(rec)

    def get_review_task(self, task_id: str) -> dict[str, Any] | None:
        with self._lock:
            rec = self.review_tasks.get(task_id)
            return copy.deepcopy(rec) if rec else None

    def list_review_tasks(self, *, status: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock:
            items = list(self.review_tasks.values())
            if status:
                items = [t for t in items if t["status"] == status]
            prio_rank = {"high": 0, "normal": 1, "low": 2}
            items.sort(key=lambda t: (prio_rank.get(t.get("priority", "normal"), 1), t.get("created_at", "")))
            return copy.deepcopy(items[:limit])

    def resolve_review_task(
        self, task_id: str, *, status: str, reviewer_id: str, reviewer_notes: str | None
    ) -> dict[str, Any]:
        with self._lock:
            rec = self.review_tasks[task_id]
            rec["status"] = status
            rec["reviewer_id"] = reviewer_id
            rec["reviewer_notes"] = reviewer_notes
            rec["resolved_at"] = _now_iso()
            return copy.deepcopy(rec)

    def enqueue_followup_job(self, data: dict[str, Any]) -> tuple[dict[str, Any], bool]:
        """Returns (job_record, is_duplicate)."""
        with self._lock:
            idemp = data["idempotency_key"]
            if idemp in self._followup_by_idemp:
                return copy.deepcopy(self.follow_up_jobs[self._followup_by_idemp[idemp]]), True
            now = _now_iso()
            rec = copy.deepcopy(data)
            rec.setdefault("id", _uuid())
            rec.setdefault("status", "queued")
            rec.setdefault("attempts", 0)
            rec.setdefault("max_attempts", 4)
            rec.setdefault("scheduled_for", now)
            rec.setdefault("next_retry_at", now)
            rec.setdefault("locked_by", None)
            rec.setdefault("locked_at", None)
            rec.setdefault("last_error", None)
            rec.setdefault("sent_at", None)
            rec.setdefault("created_at", now)
            self.follow_up_jobs[rec["id"]] = rec
            self._followup_by_idemp[idemp] = rec["id"]
            return copy.deepcopy(rec), False

    def get_followup_job(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            rec = self.follow_up_jobs.get(job_id)
            return copy.deepcopy(rec) if rec else None

    def list_followup_jobs(
        self, *, status: str | None = None, lead_id: str | None = None, limit: int = 100
    ) -> list[dict[str, Any]]:
        with self._lock:
            items = list(self.follow_up_jobs.values())
            if status:
                items = [j for j in items if j["status"] == status]
            if lead_id:
                items = [j for j in items if j["lead_id"] == lead_id]
            items.sort(key=lambda j: j["created_at"], reverse=True)
            return copy.deepcopy(items[:limit])

    def claim_next_followup_job(
        self, *, worker_id: str, stale_lock_seconds: int = 300
    ) -> dict[str, Any] | None:
        with self._lock:
            now = _now()
            stale_cutoff = now - timedelta(seconds=stale_lock_seconds)
            candidates: list[dict[str, Any]] = []
            for job in self.follow_up_jobs.values():
                if job["status"] in ("queued", "retry_scheduled"):
                    due = datetime.fromisoformat(job["next_retry_at"])
                    if due <= now:
                        candidates.append(job)
                elif job["status"] == "locked" and job.get("locked_at"):
                    locked_at = datetime.fromisoformat(job["locked_at"])
                    if locked_at < stale_cutoff:
                        candidates.append(job)
            if not candidates:
                return None
            candidates.sort(key=lambda j: j["next_retry_at"])
            chosen = candidates[0]
            chosen["status"] = "locked"
            chosen["locked_by"] = worker_id
            chosen["locked_at"] = now.isoformat()
            return copy.deepcopy(chosen)

    def update_followup_job(self, job_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            rec = self.follow_up_jobs[job_id]
            rec.update(updates)
            return copy.deepcopy(rec)

    def cancel_pending_followups(self, lead_id: str, *, reason_status: str = "cancelled") -> int:
        with self._lock:
            count = 0
            for job in self.follow_up_jobs.values():
                if job["lead_id"] == lead_id and job["status"] in ("queued", "retry_scheduled", "locked"):
                    job["status"] = reason_status
                    job["last_error"] = "lead_opted_out" if reason_status == "blocked_opt_out" else "cancelled"
                    count += 1
            return count

    def create_meeting(self, data: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            ext_id = data.get("external_booking_id")
            if ext_id and ext_id in self._meeting_by_ext_id:
                raise DuplicateKeyError(f"Duplicate external_booking_id: {ext_id}")
            now = _now_iso()
            rec = copy.deepcopy(data)
            rec.setdefault("id", _uuid())
            rec.setdefault("status", "proposed")
            rec.setdefault("created_at", now)
            rec.setdefault("updated_at", now)
            self.meetings[rec["id"]] = rec
            if ext_id:
                self._meeting_by_ext_id[ext_id] = rec["id"]
            return copy.deepcopy(rec)

    def get_meeting(self, meeting_id: str) -> dict[str, Any] | None:
        with self._lock:
            rec = self.meetings.get(meeting_id)
            return copy.deepcopy(rec) if rec else None

    def list_meetings(
        self, *, lead_id: str | None = None, status: str | None = None, limit: int = 50
    ) -> list[dict[str, Any]]:
        with self._lock:
            items = list(self.meetings.values())
            if lead_id:
                items = [m for m in items if m["lead_id"] == lead_id]
            if status:
                items = [m for m in items if m["status"] == status]
            items.sort(key=lambda m: m["created_at"], reverse=True)
            return copy.deepcopy(items[:limit])

    def update_meeting(self, meeting_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            rec = self.meetings[meeting_id]
            ext_id = updates.get("external_booking_id")
            if ext_id and ext_id in self._meeting_by_ext_id and self._meeting_by_ext_id[ext_id] != meeting_id:
                raise DuplicateKeyError(f"Duplicate external_booking_id: {ext_id}")
            rec.update(updates)
            rec["updated_at"] = _now_iso()
            if ext_id:
                self._meeting_by_ext_id[ext_id] = meeting_id
            return copy.deepcopy(rec)

    def append_audit_log(
        self,
        *,
        lead_id: str | None,
        actor_type: str,
        actor_id: str,
        action: str,
        entity_type: str,
        entity_id: str | None,
        correlation_id: str,
        before_state: dict[str, Any] | None = None,
        after_state: dict[str, Any] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            rec = {
                "id": _uuid(),
                "lead_id": lead_id,
                "actor_type": actor_type,
                "actor_id": actor_id,
                "action": action,
                "entity_type": entity_type,
                "entity_id": entity_id,
                "before_state": copy.deepcopy(before_state),
                "after_state": copy.deepcopy(after_state),
                "correlation_id": correlation_id,
                "metadata": copy.deepcopy(metadata or {}),
                "created_at": _now_iso(),
            }
            self.audit_logs.append(rec)
            return copy.deepcopy(rec)

    def list_audit_logs(
        self,
        *,
        lead_id: str | None = None,
        action: str | None = None,
        actor_type: str | None = None,
        correlation_id: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        with self._lock:
            items = list(self.audit_logs)
            if lead_id:
                items = [a for a in items if a["lead_id"] == lead_id]
            if action:
                items = [a for a in items if action.lower() in a["action"].lower()]
            if actor_type:
                items = [a for a in items if a["actor_type"] == actor_type]
            if correlation_id:
                items = [a for a in items if a["correlation_id"] == correlation_id]
            items.sort(key=lambda a: a["created_at"], reverse=True)
            return copy.deepcopy(items[:limit])

    def get_timeline(self, lead_id: str) -> list[dict[str, Any]]:
        with self._lock:
            events: list[dict[str, Any]] = []
            for m in self.messages:
                if m["lead_id"] == lead_id:
                    events.append({"kind": "message", "ts": m["created_at"], "data": copy.deepcopy(m)})
            for r in self.qualification_runs.values():
                if r["lead_id"] == lead_id:
                    events.append({"kind": "qualification_run", "ts": r["started_at"], "data": copy.deepcopy(r)})
            for s in self.lead_scores:
                if s["lead_id"] == lead_id:
                    events.append({"kind": "score", "ts": s["created_at"], "data": copy.deepcopy(s)})
            for d in self.routing_decisions:
                if d["lead_id"] == lead_id:
                    events.append({"kind": "routing", "ts": d["created_at"], "data": copy.deepcopy(d)})
            for t in self.review_tasks.values():
                if t["lead_id"] == lead_id:
                    events.append({"kind": "review_task", "ts": t["created_at"], "data": copy.deepcopy(t)})
            for m in self.meetings.values():
                if m["lead_id"] == lead_id:
                    events.append({"kind": "meeting", "ts": m["created_at"], "data": copy.deepcopy(m)})
            for a in self.audit_logs:
                if a["lead_id"] == lead_id:
                    events.append({"kind": "audit", "ts": a["created_at"], "data": copy.deepcopy(a)})
            events.sort(key=lambda e: e["ts"], reverse=True)
            return events

    def save_checkpoint(
        self, *, thread_id: str, state_payload: dict[str, Any], status: str = "active"
    ) -> dict[str, Any]:
        with self._lock:
            cp = {
                "thread_id": thread_id,
                "checkpoint_id": _uuid(),
                "status": status,
                "state_payload": copy.deepcopy(state_payload),
                "created_at": _now_iso(),
            }
            self.checkpoints.setdefault(thread_id, []).append(cp)
            return copy.deepcopy(cp)

    def get_latest_checkpoint(self, thread_id: str) -> dict[str, Any] | None:
        with self._lock:
            lst = self.checkpoints.get(thread_id)
            return copy.deepcopy(lst[-1]) if lst else None

    def save_eval_run(
        self, run: dict[str, Any], case_results: list[dict[str, Any]]
    ) -> dict[str, Any]:
        with self._lock:
            rid = run.get("id") or _uuid()
            rec = copy.deepcopy(run)
            rec["id"] = rid
            rec.setdefault("created_at", _now_iso())
            self.eval_runs[rid] = rec
            stored_cases = []
            for c in case_results:
                cc = copy.deepcopy(c)
                cc.setdefault("id", _uuid())
                cc["eval_run_id"] = rid
                stored_cases.append(cc)
            self.eval_case_results[rid] = stored_cases
            return copy.deepcopy(rec)

    def list_eval_runs(self) -> list[dict[str, Any]]:
        with self._lock:
            items = list(self.eval_runs.values())
            items.sort(key=lambda r: r["created_at"], reverse=True)
            return copy.deepcopy(items)

    def get_eval_run(self, run_id: str) -> dict[str, Any] | None:
        with self._lock:
            rec = self.eval_runs.get(run_id)
            if not rec:
                return None
            out = copy.deepcopy(rec)
            out["case_results"] = copy.deepcopy(self.eval_case_results.get(run_id, []))
            return out

    def get_dlq_items(self) -> dict[str, list[dict[str, Any]]]:
        with self._lock:
            dlq_events = [e for e in self.inbound_events.values() if e["processing_status"] in ("dlq", "failed")]
            dlq_jobs = [j for j in self.follow_up_jobs.values() if j["status"] == "dlq"]
            return {
                "inbound_events": copy.deepcopy(dlq_events),
                "follow_up_jobs": copy.deepcopy(dlq_jobs),
            }

    def get_analytics_overview(self) -> dict[str, Any]:
        with self._lock:
            leads = list(self.leads.values())
            runs = list(self.qualification_runs.values())
            tier_counts = {"hot": 0, "warm": 0, "cold": 0, "unscored": 0}
            channel_counts = {"instagram": 0, "web_form": 0}
            for l in leads:
                tier_counts[l["current_tier"]] = tier_counts.get(l["current_tier"], 0) + 1
                channel_counts[l["source_channel"]] = channel_counts.get(l["source_channel"], 0) + 1
            latencies = sorted(r.get("latency_ms", 0) for r in runs if r.get("latency_ms") is not None)
            costs = [float(r.get("estimated_cost_usd", 0.0)) for r in runs]
            median_lat = latencies[len(latencies) // 2] if latencies else 0
            avg_cost = round(sum(costs) / len(costs), 6) if costs else 0.0
            open_reviews = sum(1 for t in self.review_tasks.values() if t["status"] == "open")
            opt_outs = sum(1 for l in leads if l["opt_out"])
            dlq_count = sum(1 for j in self.follow_up_jobs.values() if j["status"] == "dlq")
            sent_followups = sum(1 for j in self.follow_up_jobs.values() if j["status"] == "sent")
            confirmed_meetings = sum(1 for m in self.meetings.values() if m["status"] == "confirmed")
            proposed_meetings = sum(1 for m in self.meetings.values() if m["status"] == "proposed")

            return {
                "total_leads": len(leads),
                "synthetic_leads": sum(1 for l in leads if l["is_synthetic"]),
                "tier_counts": tier_counts,
                "channel_counts": channel_counts,
                "qualification_runs": len(runs),
                "median_latency_ms": median_lat,
                "avg_cost_usd": avg_cost,
                "open_review_tasks": open_reviews,
                "opt_out_count": opt_outs,
                "dlq_count": dlq_count,
                "sent_followups": sent_followups,
                "meetings_proposed": proposed_meetings,
                "meetings_confirmed": confirmed_meetings,
                "storage_backend": self.backend_name,
            }

    def get_analytics_funnel(self) -> dict[str, Any]:
        with self._lock:
            leads = list(self.leads.values())
            qualified_ids = {r["lead_id"] for r in self.qualification_runs.values() if r["status"] in ("completed", "awaiting_review")}
            meeting_proposed_ids = {m["lead_id"] for m in self.meetings.values() if m["status"] in ("proposed", "confirmed")}
            meeting_confirmed_ids = {m["lead_id"] for m in self.meetings.values() if m["status"] == "confirmed"}
            return {
                "stages": [
                    {"stage": "Captured", "count": len(leads)},
                    {"stage": "Qualified", "count": len(qualified_ids)},
                    {"stage": "Hot Tier", "count": sum(1 for l in leads if l["current_tier"] == "hot")},
                    {"stage": "Warm Tier", "count": sum(1 for l in leads if l["current_tier"] == "warm")},
                    {"stage": "Meeting Proposed", "count": len(meeting_proposed_ids)},
                    {"stage": "Meeting Confirmed", "count": len(meeting_confirmed_ids)},
                ]
            }
