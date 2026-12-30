"""PostgreSQL / Supabase repository implementation using psycopg2-binary.

Matches supabase/migrations/0001..0004 strictly, using:
- ON CONFLICT DO NOTHING for atomic webhook/outbox idempotency
- FOR UPDATE SKIP LOCKED for outbox worker claiming
- FOR SHARE opt-out checks
- Optimistic locking on leads.version
"""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import psycopg2
import psycopg2.extras

from leados.db.store import DuplicateKeyError, OptimisticLockError
from leados.normalisation.schemas import LeadStatus, NormalisedEvent


def _serialise(obj: Any) -> Any:
    if isinstance(obj, datetime):
        return obj.isoformat()
    if isinstance(obj, uuid.UUID):
        return str(obj)
    return obj


def _clean_row(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {k: _serialise(v) for k, v in row.items()}


class PostgresLeadOSStore:
    """Production PostgreSQL / Supabase LeadOSStore implementation."""

    backend_name = "postgres"

    def __init__(self, database_url: str) -> None:
        # Normalise SQLAlchemy URL prefixes if provided
        self._dsn = database_url.replace("postgresql+asyncpg://", "postgresql://").replace(
            "postgresql+psycopg://", "postgresql://"
        )

    def _conn(self) -> Any:
        return psycopg2.connect(self._dsn, cursor_factory=psycopg2.extras.RealDictCursor)

    def check_health(self) -> bool:
        try:
            with self._conn() as conn, conn.cursor() as cur:
                cur.execute("SELECT 1")
                return cur.fetchone() is not None
        except Exception:
            return False

    def record_inbound_event(
        self,
        event: NormalisedEvent,
        *,
        signature_valid: bool,
        correlation_id: str,
    ) -> tuple[dict[str, Any], bool]:
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO inbound_events (
                    channel, provider_event_id, idempotency_key, payload_hash,
                    raw_payload, signature_valid, processing_status, correlation_id
                ) VALUES (%s, %s, %s, %s, %s::jsonb, %s, 'received', %s)
                ON CONFLICT (idempotency_key) DO NOTHING
                RETURNING *
                """,
                (
                    event.channel.value,
                    event.provider_event_id,
                    event.idempotency_key,
                    event.payload_hash,
                    json.dumps(event.raw_payload, default=str),
                    signature_valid,
                    correlation_id,
                ),
            )
            inserted = cur.fetchone()
            if inserted:
                return _clean_row(dict(inserted)) or {}, False

            cur.execute(
                "SELECT * FROM inbound_events WHERE idempotency_key = %s OR (provider_event_id IS NOT NULL AND provider_event_id = %s) LIMIT 1",
                (event.idempotency_key, event.provider_event_id),
            )
            existing = cur.fetchone()
            return _clean_row(dict(existing)) or {}, True

    def resolve_or_create_lead(
        self, event: NormalisedEvent, *, is_synthetic: bool = False
    ) -> tuple[dict[str, Any], bool]:
        with self._conn() as conn, conn.cursor() as cur:
            lead_row = None
            for ident in event.identities:
                cur.execute(
                    """
                    SELECT l.* FROM leads l
                    JOIN lead_identities li ON li.lead_id = l.id
                    WHERE li.identity_type = %s AND li.identity_value = %s
                    LIMIT 1
                    """,
                    (ident.identity_type, ident.identity_value.lower()),
                )
                lead_row = cur.fetchone()
                if lead_row:
                    break

            created = False
            if lead_row:
                lid = str(lead_row["id"])
                cur.execute(
                    """
                    UPDATE leads
                    SET full_name = COALESCE(full_name, %s),
                        primary_email = COALESCE(primary_email, %s),
                        primary_phone = COALESCE(primary_phone, %s),
                        company_name = COALESCE(company_name, %s)
                    WHERE id = %s
                    RETURNING *
                    """,
                    (event.full_name, event.email, event.phone, event.company_name, lid),
                )
                lead_row = cur.fetchone()
            else:
                created = True
                cur.execute(
                    """
                    INSERT INTO leads (
                        full_name, primary_email, primary_phone, company_name,
                        status, source_channel, is_synthetic
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                    RETURNING *
                    """,
                    (
                        event.full_name,
                        event.email,
                        event.phone,
                        event.company_name,
                        LeadStatus.NEW.value,
                        event.channel.value,
                        is_synthetic,
                    ),
                )
                lead_row = cur.fetchone()
                lid = str(lead_row["id"])

            for ident in event.identities:
                cur.execute(
                    """
                    INSERT INTO lead_identities (lead_id, identity_type, identity_value, channel)
                    VALUES (%s, %s, %s, %s)
                    ON CONFLICT (identity_type, identity_value) DO NOTHING
                    """,
                    (lid, ident.identity_type, ident.identity_value.lower(), ident.channel.value),
                )
            return _clean_row(dict(lead_row)) or {}, created

    def update_event_status(
        self,
        event_id: str,
        *,
        lead_id: str | None = None,
        status: str,
        last_error: str | None = None,
        increment_attempt: bool = False,
    ) -> dict[str, Any]:
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(
                """
                UPDATE inbound_events
                SET lead_id = COALESCE(%s, lead_id),
                    processing_status = %s,
                    last_error = COALESCE(%s, last_error),
                    attempt_count = attempt_count + %s,
                    processed_at = CASE WHEN %s IN ('completed','failed','dlq') THEN NOW() ELSE processed_at END
                WHERE id = %s
                RETURNING *
                """,
                (lead_id, status, last_error, 1 if increment_attempt else 0, status, event_id),
            )
            return _clean_row(dict(cur.fetchone())) or {}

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
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO messages (
                    lead_id, inbound_event_id, channel, direction, sender_type,
                    body, metadata, prompt_version, delivery_status
                ) VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s)
                RETURNING *
                """,
                (
                    lead_id,
                    inbound_event_id,
                    channel,
                    direction,
                    sender_type,
                    body,
                    json.dumps(metadata or {}, default=str),
                    prompt_version,
                    delivery_status,
                ),
            )
            return _clean_row(dict(cur.fetchone())) or {}

    def get_messages(self, lead_id: str, limit: int = 20) -> list[dict[str, Any]]:
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM messages WHERE lead_id = %s ORDER BY created_at DESC LIMIT %s",
                (lead_id, limit),
            )
            rows = cur.fetchall()
            return [_clean_row(dict(r)) or {} for r in reversed(rows)]

    def get_lead(self, lead_id: str) -> dict[str, Any] | None:
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute("SELECT * FROM leads WHERE id = %s", (lead_id,))
            return _clean_row(dict(r)) if (r := cur.fetchone()) else None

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
        where: list[str] = ["TRUE"]
        params: list[Any] = []
        if tier:
            where.append("current_tier = %s")
            params.append(tier)
        if status:
            where.append("status = %s")
            params.append(status)
        if channel:
            where.append("source_channel = %s")
            params.append(channel)
        if opt_out is not None:
            where.append("opt_out = %s")
            params.append(opt_out)
        if min_score is not None:
            where.append("current_score >= %s")
            params.append(min_score)
        if is_synthetic is not None:
            where.append("is_synthetic = %s")
            params.append(is_synthetic)
        if search:
            where.append("(LOWER(COALESCE(full_name,'')) LIKE %s OR LOWER(COALESCE(primary_email,'')) LIKE %s OR LOWER(COALESCE(company_name,'')) LIKE %s)")
            like = f"%{search.lower().strip()}%"
            params.extend([like, like, like])

        where_sql = " AND ".join(where)
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(f"SELECT COUNT(*) AS cnt FROM leads WHERE {where_sql}", params)
            total = int(cur.fetchone()["cnt"])
            cur.execute(
                f"SELECT * FROM leads WHERE {where_sql} ORDER BY current_score DESC NULLS LAST, updated_at DESC LIMIT %s OFFSET %s",
                [*params, limit, offset],
            )
            return [_clean_row(dict(r)) or {} for r in cur.fetchall()], total

    def update_lead_state(
        self, lead_id: str, *, expected_version: int, updates: dict[str, Any]
    ) -> dict[str, Any]:
        allowed = {k: v for k, v in updates.items() if k not in ("id", "created_at", "version")}
        if not allowed:
            return self.get_lead(lead_id) or {}
        set_cols = ", ".join(f"{k} = %s" for k in allowed)
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(
                f"UPDATE leads SET {set_cols}, version = version + 1 WHERE id = %s AND version = %s RETURNING *",
                [*allowed.values(), lead_id, expected_version],
            )
            row = cur.fetchone()
            if not row:
                raise OptimisticLockError(f"Lead {lead_id} optimistic lock failed at version {expected_version}")
            return _clean_row(dict(row)) or {}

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
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO opt_out_events (lead_id, channel, source, evidence_text, is_re_opt_in, actor_id)
                VALUES (%s, %s, %s, %s, %s, %s)
                RETURNING *
                """,
                (lead_id, channel, source, evidence_text, is_re_opt_in, actor_id),
            )
            ev = _clean_row(dict(cur.fetchone())) or {}
            if is_re_opt_in:
                cur.execute(
                    "UPDATE leads SET opt_out = FALSE, opt_out_at = NULL, opt_out_reason = NULL, version = version + 1 WHERE id = %s",
                    (lead_id,),
                )
            else:
                cur.execute(
                    "UPDATE leads SET opt_out = TRUE, opt_out_at = NOW(), opt_out_reason = %s, status = 'opted_out', version = version + 1 WHERE id = %s",
                    (source, lead_id),
                )
            return ev

    def is_lead_opted_out(self, lead_id: str) -> bool:
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute("SELECT opt_out FROM leads WHERE id = %s FOR SHARE", (lead_id,))
            row = cur.fetchone()
            return bool(row and row["opt_out"])

    def save_qualification_run(self, data: dict[str, Any]) -> dict[str, Any]:
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO qualification_runs (
                    lead_id, trigger_event_id, status, thread_id, prompt_version, prompt_hash,
                    model_provider, model_name, schema_version, extracted_fields, missing_fields,
                    evidence_quotes, evidence_grounding_ratio, injection_risk_score, injection_flags,
                    latency_ms, input_tokens, output_tokens, estimated_cost_usd, error_message, completed_at
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s::jsonb,%s::jsonb,%s,%s,%s::jsonb,%s,%s,%s,%s,%s,%s)
                RETURNING *
                """,
                (
                    data["lead_id"], data.get("trigger_event_id"), data.get("status", "completed"),
                    data["thread_id"], data["prompt_version"], data["prompt_hash"],
                    data["model_provider"], data["model_name"], data.get("schema_version", "extraction_v1"),
                    json.dumps(data.get("extracted_fields", {}), default=str),
                    json.dumps(data.get("missing_fields", []), default=str),
                    json.dumps(data.get("evidence_quotes", {}), default=str),
                    data.get("evidence_grounding_ratio"), data.get("injection_risk_score", 0.0),
                    json.dumps(data.get("injection_flags", []), default=str),
                    data.get("latency_ms", 0), data.get("input_tokens", 0), data.get("output_tokens", 0),
                    data.get("estimated_cost_usd", 0.0), data.get("error_message"), data.get("completed_at"),
                ),
            )
            return _clean_row(dict(cur.fetchone())) or {}

    def get_latest_qualification_run(self, lead_id: str) -> dict[str, Any] | None:
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute("SELECT * FROM qualification_runs WHERE lead_id = %s ORDER BY started_at DESC LIMIT 1", (lead_id,))
            return _clean_row(dict(r)) if (r := cur.fetchone()) else None

    def save_lead_score(self, data: dict[str, Any]) -> dict[str, Any]:
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO lead_scores (
                    lead_id, qualification_run_id, rubric_version, total_score, tier, confidence,
                    factor_breakdown, confidence_breakdown, disqualifiers, explanation,
                    overridden_by, override_reason
                ) VALUES (%s,%s,%s,%s,%s,%s,%s::jsonb,%s::jsonb,%s::jsonb,%s,%s,%s)
                RETURNING *
                """,
                (
                    data["lead_id"], data.get("qualification_run_id"), data["rubric_version"],
                    data["total_score"], data["tier"], data["confidence"],
                    json.dumps(data.get("factor_breakdown", []), default=str),
                    json.dumps(data.get("confidence_breakdown", {}), default=str),
                    json.dumps(data.get("disqualifiers", []), default=str),
                    data["explanation"], data.get("overridden_by"), data.get("override_reason"),
                ),
            )
            return _clean_row(dict(cur.fetchone())) or {}

    def get_latest_score(self, lead_id: str) -> dict[str, Any] | None:
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute("SELECT * FROM lead_scores WHERE lead_id = %s ORDER BY created_at DESC LIMIT 1", (lead_id,))
            return _clean_row(dict(r)) if (r := cur.fetchone()) else None

    def save_routing_decision(self, data: dict[str, Any]) -> dict[str, Any]:
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO routing_decisions (
                    lead_id, lead_score_id, rule_version, route, reasons,
                    allowed_actions, requires_human_review, blocked_by_opt_out
                ) VALUES (%s,%s,%s,%s,%s::jsonb,%s::jsonb,%s,%s)
                RETURNING *
                """,
                (
                    data["lead_id"], data.get("lead_score_id"), data["rule_version"], data["route"],
                    json.dumps(data.get("reasons", []), default=str),
                    json.dumps(data.get("allowed_actions", []), default=str),
                    data.get("requires_human_review", False), data.get("blocked_by_opt_out", False),
                ),
            )
            return _clean_row(dict(cur.fetchone())) or {}

    def get_latest_routing(self, lead_id: str) -> dict[str, Any] | None:
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute("SELECT * FROM routing_decisions WHERE lead_id = %s ORDER BY created_at DESC LIMIT 1", (lead_id,))
            return _clean_row(dict(r)) if (r := cur.fetchone()) else None

    def create_review_task(self, data: dict[str, Any]) -> dict[str, Any]:
        priority = data.get("priority", "normal")
        sla = datetime.now(UTC) + timedelta(hours=4 if priority == "high" else 24)
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO review_tasks (
                    lead_id, qualification_run_id, task_type, status, priority, proposed_payload, sla_due_at
                ) VALUES (%s,%s,%s,'open',%s,%s::jsonb,%s)
                RETURNING *
                """,
                (data["lead_id"], data.get("qualification_run_id"), data["task_type"], priority, json.dumps(data.get("proposed_payload", {}), default=str), sla),
            )
            return _clean_row(dict(cur.fetchone())) or {}

    def get_review_task(self, task_id: str) -> dict[str, Any] | None:
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute("SELECT * FROM review_tasks WHERE id = %s", (task_id,))
            return _clean_row(dict(r)) if (r := cur.fetchone()) else None

    def list_review_tasks(self, *, status: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        with self._conn() as conn, conn.cursor() as cur:
            if status:
                cur.execute(
                    "SELECT * FROM review_tasks WHERE status = %s ORDER BY CASE priority WHEN 'high' THEN 0 WHEN 'normal' THEN 1 ELSE 2 END, created_at ASC LIMIT %s",
                    (status, limit),
                )
            else:
                cur.execute(
                    "SELECT * FROM review_tasks ORDER BY CASE priority WHEN 'high' THEN 0 WHEN 'normal' THEN 1 ELSE 2 END, created_at DESC LIMIT %s",
                    (limit,),
                )
            return [_clean_row(dict(r)) or {} for r in cur.fetchall()]

    def resolve_review_task(self, task_id: str, *, status: str, reviewer_id: str, reviewer_notes: str | None) -> dict[str, Any]:
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(
                "UPDATE review_tasks SET status=%s, reviewer_id=%s, reviewer_notes=%s, resolved_at=NOW() WHERE id=%s RETURNING *",
                (status, reviewer_id, reviewer_notes, task_id),
            )
            return _clean_row(dict(cur.fetchone())) or {}

    def enqueue_followup_job(self, data: dict[str, Any]) -> tuple[dict[str, Any], bool]:
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO follow_up_jobs (
                    lead_id, routing_decision_id, message_id, idempotency_key,
                    channel, job_type, payload, max_attempts
                ) VALUES (%s,%s,%s,%s,%s,%s,%s::jsonb,%s)
                ON CONFLICT (idempotency_key) DO NOTHING
                RETURNING *
                """,
                (
                    data["lead_id"], data.get("routing_decision_id"), data.get("message_id"),
                    data["idempotency_key"], data["channel"], data["job_type"],
                    json.dumps(data.get("payload", {}), default=str), data.get("max_attempts", 4),
                ),
            )
            row = cur.fetchone()
            if row:
                return _clean_row(dict(row)) or {}, False
            cur.execute("SELECT * FROM follow_up_jobs WHERE idempotency_key = %s", (data["idempotency_key"],))
            return _clean_row(dict(cur.fetchone())) or {}, True

    def get_followup_job(self, job_id: str) -> dict[str, Any] | None:
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute("SELECT * FROM follow_up_jobs WHERE id = %s", (job_id,))
            return _clean_row(dict(r)) if (r := cur.fetchone()) else None

    def list_followup_jobs(self, *, status: str | None = None, lead_id: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        where, params = ["TRUE"], []
        if status:
            where.append("status = %s")
            params.append(status)
        if lead_id:
            where.append("lead_id = %s")
            params.append(lead_id)
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(f"SELECT * FROM follow_up_jobs WHERE {' AND '.join(where)} ORDER BY created_at DESC LIMIT %s", [*params, limit])
            return [_clean_row(dict(r)) or {} for r in cur.fetchall()]

    def claim_next_followup_job(self, *, worker_id: str, stale_lock_seconds: int = 300) -> dict[str, Any] | None:
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(
                """
                UPDATE follow_up_jobs
                SET status = 'locked', locked_by = %s, locked_at = NOW()
                WHERE id = (
                    SELECT id FROM follow_up_jobs
                    WHERE (status IN ('queued','retry_scheduled') AND next_retry_at <= NOW())
                       OR (status = 'locked' AND locked_at < NOW() - make_interval(secs => %s))
                    ORDER BY next_retry_at ASC
                    LIMIT 1
                    FOR UPDATE SKIP LOCKED
                )
                RETURNING *
                """,
                (worker_id, stale_lock_seconds),
            )
            return _clean_row(dict(r)) if (r := cur.fetchone()) else None

    def update_followup_job(self, job_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        cols = ", ".join(f"{k} = %s" for k in updates)
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(f"UPDATE follow_up_jobs SET {cols} WHERE id = %s RETURNING *", [*updates.values(), job_id])
            return _clean_row(dict(cur.fetchone())) or {}

    def cancel_pending_followups(self, lead_id: str, *, reason_status: str = "cancelled") -> int:
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(
                "UPDATE follow_up_jobs SET status = %s WHERE lead_id = %s AND status IN ('queued','retry_scheduled','locked')",
                (reason_status, lead_id),
            )
            return int(cur.rowcount)

    def create_meeting(self, data: dict[str, Any]) -> dict[str, Any]:
        try:
            with self._conn() as conn, conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO meetings (
                        lead_id, qualification_run_id, status, proposed_slots, timezone,
                        calendar_provider, external_booking_id, booking_url, handoff_brief
                    ) VALUES (%s,%s,%s,%s::jsonb,%s,%s,%s,%s,%s)
                    RETURNING *
                    """,
                    (
                        data["lead_id"], data.get("qualification_run_id"), data.get("status", "proposed"),
                        json.dumps(data.get("proposed_slots", []), default=str), data.get("timezone", "UTC"),
                        data.get("calendar_provider", "mock"), data.get("external_booking_id"),
                        data.get("booking_url"), data.get("handoff_brief"),
                    ),
                )
                return _clean_row(dict(cur.fetchone())) or {}
        except psycopg2.errors.UniqueViolation as exc:
            raise DuplicateKeyError(str(exc)) from exc

    def get_meeting(self, meeting_id: str) -> dict[str, Any] | None:
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute("SELECT * FROM meetings WHERE id = %s", (meeting_id,))
            return _clean_row(dict(r)) if (r := cur.fetchone()) else None

    def list_meetings(self, *, lead_id: str | None = None, status: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        where, params = ["TRUE"], []
        if lead_id:
            where.append("lead_id = %s")
            params.append(lead_id)
        if status:
            where.append("status = %s")
            params.append(status)
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(f"SELECT * FROM meetings WHERE {' AND '.join(where)} ORDER BY created_at DESC LIMIT %s", [*params, limit])
            return [_clean_row(dict(r)) or {} for r in cur.fetchall()]

    def update_meeting(self, meeting_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        cols = ", ".join(f"{k} = %s" for k in updates)
        try:
            with self._conn() as conn, conn.cursor() as cur:
                cur.execute(f"UPDATE meetings SET {cols} WHERE id = %s RETURNING *", [*updates.values(), meeting_id])
                return _clean_row(dict(cur.fetchone())) or {}
        except psycopg2.errors.UniqueViolation as exc:
            raise DuplicateKeyError(str(exc)) from exc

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
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO audit_logs (
                    lead_id, actor_type, actor_id, action, entity_type, entity_id,
                    before_state, after_state, correlation_id, metadata
                ) VALUES (%s,%s,%s,%s,%s,%s,%s::jsonb,%s::jsonb,%s,%s::jsonb)
                RETURNING *
                """,
                (
                    lead_id, actor_type, actor_id, action, entity_type, entity_id,
                    json.dumps(before_state, default=str) if before_state is not None else None,
                    json.dumps(after_state, default=str) if after_state is not None else None,
                    correlation_id, json.dumps(metadata or {}, default=str),
                ),
            )
            return _clean_row(dict(cur.fetchone())) or {}

    def list_audit_logs(
        self, *, lead_id: str | None = None, action: str | None = None, actor_type: str | None = None, correlation_id: str | None = None, limit: int = 100
    ) -> list[dict[str, Any]]:
        where, params = ["TRUE"], []
        if lead_id:
            where.append("lead_id = %s")
            params.append(lead_id)
        if action:
            where.append("LOWER(action) LIKE %s")
            params.append(f"%{action.lower()}%")
        if actor_type:
            where.append("actor_type = %s")
            params.append(actor_type)
        if correlation_id:
            where.append("correlation_id = %s")
            params.append(correlation_id)
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(f"SELECT * FROM audit_logs WHERE {' AND '.join(where)} ORDER BY created_at DESC LIMIT %s", [*params, limit])
            return [_clean_row(dict(r)) or {} for r in cur.fetchall()]

    def get_timeline(self, lead_id: str) -> list[dict[str, Any]]:
        events: list[dict[str, Any]] = []
        with self._conn() as conn, conn.cursor() as cur:
            for tbl, kind, ts_col in [
                ("messages", "message", "created_at"),
                ("qualification_runs", "qualification_run", "started_at"),
                ("lead_scores", "score", "created_at"),
                ("routing_decisions", "routing", "created_at"),
                ("review_tasks", "review_task", "created_at"),
                ("meetings", "meeting", "created_at"),
                ("audit_logs", "audit", "created_at"),
            ]:
                cur.execute(f"SELECT * FROM {tbl} WHERE lead_id = %s ORDER BY {ts_col} DESC LIMIT 50", (lead_id,))
                for r in cur.fetchall():
                    d = _clean_row(dict(r)) or {}
                    events.append({"kind": kind, "ts": d[ts_col], "data": d})
        events.sort(key=lambda e: e["ts"], reverse=True)
        return events

    def save_checkpoint(self, *, thread_id: str, state_payload: dict[str, Any], status: str = "active") -> dict[str, Any]:
        cid = str(uuid.uuid4())
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(
                "INSERT INTO workflow_checkpoints (thread_id, checkpoint_id, status, state_payload) VALUES (%s,%s,%s,%s::jsonb) RETURNING *",
                (thread_id, cid, status, json.dumps(state_payload, default=str)),
            )
            return _clean_row(dict(cur.fetchone())) or {}

    def get_latest_checkpoint(self, thread_id: str) -> dict[str, Any] | None:
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute("SELECT * FROM workflow_checkpoints WHERE thread_id = %s ORDER BY created_at DESC LIMIT 1", (thread_id,))
            return _clean_row(dict(r)) if (r := cur.fetchone()) else None

    def save_eval_run(self, run: dict[str, Any], case_results: list[dict[str, Any]]) -> dict[str, Any]:
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO eval_runs (
                    name, dataset_version, total_cases, prompt_version, prompt_hash,
                    model_provider, model_name, rubric_version, summary_metrics,
                    confusion_matrix, avg_latency_ms, p95_latency_ms, avg_cost_usd
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s::jsonb,%s,%s,%s)
                RETURNING *
                """,
                (
                    run["name"], run["dataset_version"], run["total_cases"],
                    run["prompt_version"], run["prompt_hash"], run["model_provider"],
                    run["model_name"], run["rubric_version"],
                    json.dumps(run["summary_metrics"], default=str),
                    json.dumps(run["confusion_matrix"], default=str),
                    run["avg_latency_ms"], run["p95_latency_ms"], run["avg_cost_usd"],
                ),
            )
            saved = _clean_row(dict(cur.fetchone())) or {}
            for c in case_results:
                cur.execute(
                    """
                    INSERT INTO eval_case_results (
                        eval_run_id, case_id, expected_tier, predicted_tier, expected_route,
                        predicted_route, predicted_score, predicted_confidence, extraction_checks,
                        tier_correct, route_correct, latency_ms, cost_usd, error_message
                    ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s,%s,%s,%s,%s)
                    """,
                    (
                        saved["id"], c["case_id"], c["expected_tier"], c["predicted_tier"],
                        c["expected_route"], c["predicted_route"], c.get("predicted_score"),
                        c.get("predicted_confidence"), json.dumps(c.get("extraction_checks", {}), default=str),
                        c["tier_correct"], c["route_correct"], c.get("latency_ms", 0),
                        c.get("cost_usd", 0.0), c.get("error_message"),
                    ),
                )
            return saved

    def list_eval_runs(self) -> list[dict[str, Any]]:
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute("SELECT * FROM eval_runs ORDER BY created_at DESC")
            return [_clean_row(dict(r)) or {} for r in cur.fetchall()]

    def get_eval_run(self, run_id: str) -> dict[str, Any] | None:
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute("SELECT * FROM eval_runs WHERE id = %s", (run_id,))
            run = cur.fetchone()
            if not run:
                return None
            out = _clean_row(dict(run)) or {}
            cur.execute("SELECT * FROM eval_case_results WHERE eval_run_id = %s ORDER BY case_id ASC", (run_id,))
            out["case_results"] = [_clean_row(dict(r)) or {} for r in cur.fetchall()]
            return out

    def get_dlq_items(self) -> dict[str, list[dict[str, Any]]]:
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute("SELECT * FROM inbound_events WHERE processing_status IN ('dlq','failed') ORDER BY received_at DESC LIMIT 50")
            evs = [_clean_row(dict(r)) or {} for r in cur.fetchall()]
            cur.execute("SELECT * FROM follow_up_jobs WHERE status = 'dlq' ORDER BY created_at DESC LIMIT 50")
            jobs = [_clean_row(dict(r)) or {} for r in cur.fetchall()]
            return {"inbound_events": evs, "follow_up_jobs": jobs}

    def get_analytics_overview(self) -> dict[str, Any]:
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute("SELECT current_tier, COUNT(*) AS cnt FROM leads GROUP BY current_tier")
            tier_counts = {"hot": 0, "warm": 0, "cold": 0, "unscored": 0}
            for r in cur.fetchall():
                tier_counts[r["current_tier"]] = int(r["cnt"])
            cur.execute("SELECT source_channel, COUNT(*) AS cnt FROM leads GROUP BY source_channel")
            channel_counts = {"instagram": 0, "web_form": 0}
            for r in cur.fetchall():
                channel_counts[r["source_channel"]] = int(r["cnt"])
            cur.execute("SELECT COUNT(*) AS total, SUM(CASE WHEN is_synthetic THEN 1 ELSE 0 END) AS syn, SUM(CASE WHEN opt_out THEN 1 ELSE 0 END) AS opt FROM leads")
            lr = cur.fetchone()
            cur.execute("SELECT COUNT(*) AS runs, COALESCE(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY latency_ms),0) AS med_lat, COALESCE(AVG(estimated_cost_usd),0) AS avg_cost FROM qualification_runs")
            rr = cur.fetchone()
            cur.execute("SELECT COUNT(*) AS cnt FROM review_tasks WHERE status='open'")
            open_rev = int(cur.fetchone()["cnt"])
            cur.execute("SELECT COUNT(*) FILTER (WHERE status='dlq') AS dlq, COUNT(*) FILTER (WHERE status='sent') AS sent FROM follow_up_jobs")
            fr = cur.fetchone()
            cur.execute("SELECT COUNT(*) FILTER (WHERE status='proposed') AS prop, COUNT(*) FILTER (WHERE status='confirmed') AS conf FROM meetings")
            mr = cur.fetchone()
            return {
                "total_leads": int(lr["total"] or 0),
                "synthetic_leads": int(lr["syn"] or 0),
                "tier_counts": tier_counts,
                "channel_counts": channel_counts,
                "qualification_runs": int(rr["runs"] or 0),
                "median_latency_ms": int(float(rr["med_lat"] or 0)),
                "avg_cost_usd": round(float(rr["avg_cost"] or 0), 6),
                "open_review_tasks": open_rev,
                "opt_out_count": int(lr["opt"] or 0),
                "dlq_count": int(fr["dlq"] or 0),
                "sent_followups": int(fr["sent"] or 0),
                "meetings_proposed": int(mr["prop"] or 0),
                "meetings_confirmed": int(mr["conf"] or 0),
                "storage_backend": self.backend_name,
            }

    def get_analytics_funnel(self) -> dict[str, Any]:
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS cnt FROM leads")
            captured = int(cur.fetchone()["cnt"])
            cur.execute("SELECT COUNT(DISTINCT lead_id) AS cnt FROM qualification_runs WHERE status IN ('completed','awaiting_review')")
            qualified = int(cur.fetchone()["cnt"])
            cur.execute("SELECT COUNT(*) FILTER (WHERE current_tier='hot') AS h, COUNT(*) FILTER (WHERE current_tier='warm') AS w FROM leads")
            tw = cur.fetchone()
            cur.execute("SELECT COUNT(DISTINCT lead_id) FILTER (WHERE status IN ('proposed','confirmed')) AS p, COUNT(DISTINCT lead_id) FILTER (WHERE status='confirmed') AS c FROM meetings")
            mc = cur.fetchone()
            return {
                "stages": [
                    {"stage": "Captured", "count": captured},
                    {"stage": "Qualified", "count": qualified},
                    {"stage": "Hot Tier", "count": int(tw["h"] or 0)},
                    {"stage": "Warm Tier", "count": int(tw["w"] or 0)},
                    {"stage": "Meeting Proposed", "count": int(mc["p"] or 0)},
                    {"stage": "Meeting Confirmed", "count": int(mc["c"] or 0)},
                ]
            }
