"""Workflow runner coordinating idempotent event ingestion and LangGraph execution."""

from __future__ import annotations

import uuid
from typing import Any

from leados.config import Settings
from leados.db.store import LeadOSStore
from leados.followup.worker import OutboxWorker
from leados.llm.base import LLMProvider
from leados.normalisation.schemas import NormalisedEvent
from leados.observability.logging import get_logger
from leados.orchestration.workflow import build_leados_graph

logger = get_logger("leados.runner")


class LeadWorkflowService:
    def __init__(
        self,
        *,
        store: LeadOSStore,
        llm_provider: LLMProvider,
        model_name: str,
        settings: Settings,
        outbox_worker: OutboxWorker | None = None,
    ) -> None:
        self._store = store
        self._llm = llm_provider
        self._model_name = model_name
        self._settings = settings
        self._outbox_worker = outbox_worker
        self._graph = build_leados_graph(
            store=store,
            llm_provider=llm_provider,
            model_name=model_name,
            prompt_version=settings.default_prompt_version,
            rubric_version=settings.default_rubric_version,
            max_repair_attempts=settings.llm_max_repair_attempts,
            persist=True,
        )

    async def ingest_and_process(
        self,
        event: NormalisedEvent,
        *,
        signature_valid: bool,
        correlation_id: str,
        is_synthetic: bool = False,
        drain_outbox: bool = False,
    ) -> dict[str, Any]:
        # 1. Atomic idempotency gate
        event_rec, is_duplicate = self._store.record_inbound_event(
            event, signature_valid=signature_valid, correlation_id=correlation_id
        )
        if is_duplicate:
            logger.info(
                "inbound_event_duplicate_skipped",
                idempotency_key=event.idempotency_key,
                event_id=event_rec["id"],
            )
            return {
                "status": "duplicate",
                "duplicate": True,
                "event_id": event_rec["id"],
                "lead_id": event_rec.get("lead_id"),
            }

        # 2. Identity resolution / canonical lead creation
        lead, created_new = self._store.resolve_or_create_lead(event, is_synthetic=is_synthetic)
        lead_id = lead["id"]
        self._store.update_event_status(event_rec["id"], lead_id=lead_id, status="processing")

        # 3. Record inbound message
        self._store.append_message(
            lead_id=lead_id,
            inbound_event_id=event_rec["id"],
            channel=event.channel.value,
            direction="inbound",
            sender_type="lead",
            body=event.message_text,
            delivery_status="received",
            metadata=event.metadata,
        )

        # 4. Append audit log for capture
        self._store.append_audit_log(
            lead_id=lead_id,
            actor_type="webhook",
            actor_id=event.channel.value,
            action="lead.created" if created_new else "lead.inbound_received",
            entity_type="inbound_event",
            entity_id=event_rec["id"],
            correlation_id=correlation_id,
            after_state={"channel": event.channel.value, "signature_valid": signature_valid},
        )

        # 5. Execute LangGraph workflow (NO open DB transaction held across LLM calls)
        history = self._store.get_messages(lead_id, limit=8)
        thread_id = f"lead:{lead_id}:evt:{event_rec['id']}"
        initial_state: dict[str, Any] = {
            "correlation_id": correlation_id,
            "inbound_event_id": event_rec["id"],
            "lead_id": lead_id,
            "thread_id": thread_id,
            "channel": event.channel.value,
            "canonical_lead": lead,
            "conversation_history": history[:-1] if len(history) > 1 else [],
            "latest_message_text": event.message_text,
            "lead_version": lead["version"],
            "is_opted_out": bool(lead["opt_out"]),
            "clarification_turn_count": int(lead.get("clarification_turns", 0)),
        }

        try:
            final_state = await self._graph.ainvoke(initial_state)
        except Exception as exc:
            logger.error("workflow_failed", lead_id=lead_id, event_id=event_rec["id"], error=str(exc))
            self._store.update_event_status(
                event_rec["id"], lead_id=lead_id, status="dlq", last_error=str(exc)[:300], increment_attempt=True
            )
            self._store.append_audit_log(
                lead_id=lead_id,
                actor_type="system",
                actor_id="workflow_runner",
                action="workflow.failed_to_dlq",
                entity_type="inbound_event",
                entity_id=event_rec["id"],
                correlation_id=correlation_id,
                after_state={"error": str(exc)[:300]},
            )
            raise

        # 6. Optionally drain outbox immediately (helpful for local simulation/testing)
        if drain_outbox and self._outbox_worker is not None:
            await self._outbox_worker.drain(max_jobs=5, correlation_id=correlation_id)

        return {
            "status": final_state.get("final_status", "completed"),
            "duplicate": False,
            "event_id": event_rec["id"],
            "lead_id": lead_id,
            "qualification_run_id": final_state.get("qualification_run_id"),
            "tier": final_state.get("tier"),
            "score": final_state.get("total_score"),
            "confidence": final_state.get("confidence"),
            "route": final_state.get("route"),
            "requires_human_review": bool(final_state.get("requires_human_review")),
            "review_task_id": final_state.get("review_task_id"),
            "meeting_id": final_state.get("meeting_id"),
            "followup_job_id": final_state.get("followup_job_id"),
            "correlation_id": correlation_id,
        }

    async def reprocess_lead(
        self,
        lead_id: str,
        *,
        actor_id: str,
        correlation_id: str | None = None,
    ) -> dict[str, Any]:
        cid = correlation_id or f"reproc-{uuid.uuid4().hex[:10]}"
        lead = self._store.get_lead(lead_id)
        if not lead:
            raise LookupError(f"Lead not found: {lead_id}")
        msgs = self._store.get_messages(lead_id, limit=12)
        inbound = [m for m in msgs if m["direction"] == "inbound"]
        latest_text = inbound[-1]["body"] if inbound else ""

        thread_id = f"lead:{lead_id}:reproc:{uuid.uuid4().hex[:8]}"
        final_state = await self._graph.ainvoke(
            {
                "correlation_id": cid,
                "inbound_event_id": None,
                "lead_id": lead_id,
                "thread_id": thread_id,
                "channel": lead["source_channel"],
                "canonical_lead": lead,
                "conversation_history": msgs[:-1] if len(msgs) > 1 else [],
                "latest_message_text": latest_text,
                "lead_version": lead["version"],
                "is_opted_out": bool(lead["opt_out"]),
                "clarification_turn_count": int(lead.get("clarification_turns", 0)),
            }
        )
        self._store.append_audit_log(
            lead_id=lead_id,
            actor_type="operator",
            actor_id=actor_id,
            action="lead.reprocessed",
            entity_type="lead",
            entity_id=lead_id,
            correlation_id=cid,
            after_state={"tier": final_state.get("tier"), "score": final_state.get("total_score"), "route": final_state.get("route")},
        )
        return {
            "lead_id": lead_id,
            "tier": final_state.get("tier"),
            "score": final_state.get("total_score"),
            "confidence": final_state.get("confidence"),
            "route": final_state.get("route"),
            "qualification_run_id": final_state.get("qualification_run_id"),
            "review_task_id": final_state.get("review_task_id"),
        }
