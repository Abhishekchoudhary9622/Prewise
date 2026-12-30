"""Human-in-the-loop review queue resolution, override, and workflow resume."""

from __future__ import annotations

import hashlib
from typing import Any

from leados.db.store import LeadOSStore
from leados.normalisation.schemas import LeadStatus
from leados.security.outbound_policy import validate_outbound_message


class ReviewPolicyError(ValueError):
    """Raised when a review action violates compliance or state constraints."""


class ReviewService:
    def __init__(self, *, store: LeadOSStore) -> None:
        self._store = store

    def approve(
        self,
        *,
        task_id: str,
        reviewer_id: str,
        correlation_id: str,
        reviewer_notes: str | None = None,
        edited_message: str | None = None,
    ) -> dict[str, Any]:
        task = self._store.get_review_task(task_id)
        if not task:
            raise LookupError(f"Review task not found: {task_id}")
        if task["status"] != "open":
            raise ReviewPolicyError(f"Review task is already resolved with status={task['status']}")

        lead = self._store.get_lead(task["lead_id"])
        if not lead:
            raise LookupError(f"Lead not found: {task['lead_id']}")
        if lead["opt_out"]:
            raise ReviewPolicyError("Cannot approve outbound action: lead is opted out.")

        proposed = task.get("proposed_payload") or {}
        message_body = edited_message if edited_message is not None else proposed.get("draft_message")
        job_type = proposed.get("draft_job_type") or "warm_followup"
        queued_job = None

        if message_body:
            pol = validate_outbound_message(
                message_body,
                is_opted_out=False,
                allow_booking_link=(job_type in ("hot_booking_link", "meeting_confirmation")),
            )
            if not pol.passed:
                raise ReviewPolicyError(f"Edited message failed policy check: {pol.violations}")
            idemp = f"rev_approve:{hashlib.sha256(f'{task_id}:{job_type}'.encode()).hexdigest()[:20]}"
            queued_job, _ = self._store.enqueue_followup_job(
                {
                    "lead_id": lead["id"],
                    "idempotency_key": idemp,
                    "channel": "email" if lead.get("primary_email") else "instagram",
                    "job_type": job_type,
                    "payload": {"body": message_body, "recipient_email": lead.get("primary_email"), "approved_by": reviewer_id},
                }
            )

        resolved = self._store.resolve_review_task(
            task_id, status="approved", reviewer_id=reviewer_id, reviewer_notes=reviewer_notes
        )
        new_status = LeadStatus.QUALIFIED_HOT.value if lead["current_tier"] == "hot" else LeadStatus.QUALIFIED_WARM.value
        self._store.update_lead_state(lead["id"], expected_version=lead["version"], updates={"status": new_status})
        self._store.append_audit_log(
            lead_id=lead["id"],
            actor_type="operator",
            actor_id=reviewer_id,
            action="review.approved",
            entity_type="review_task",
            entity_id=task_id,
            correlation_id=correlation_id,
            after_state={"status": "approved", "followup_job_id": queued_job["id"] if queued_job else None},
        )
        return {"review_task": resolved, "followup_job": queued_job}

    def reject(
        self,
        *,
        task_id: str,
        reviewer_id: str,
        correlation_id: str,
        reviewer_notes: str | None = None,
    ) -> dict[str, Any]:
        task = self._store.get_review_task(task_id)
        if not task:
            raise LookupError(f"Review task not found: {task_id}")
        if task["status"] != "open":
            raise ReviewPolicyError(f"Review task is already resolved with status={task['status']}")

        resolved = self._store.resolve_review_task(
            task_id, status="rejected", reviewer_id=reviewer_id, reviewer_notes=reviewer_notes
        )
        lead = self._store.get_lead(task["lead_id"])
        if lead and not lead["opt_out"]:
            self._store.update_lead_state(
                lead["id"], expected_version=lead["version"], updates={"status": LeadStatus.ARCHIVED.value}
            )
        self._store.append_audit_log(
            lead_id=task["lead_id"],
            actor_type="operator",
            actor_id=reviewer_id,
            action="review.rejected",
            entity_type="review_task",
            entity_id=task_id,
            correlation_id=correlation_id,
            after_state={"status": "rejected", "notes": reviewer_notes},
        )
        return {"review_task": resolved}

    def override_tier(
        self,
        *,
        task_id: str,
        reviewer_id: str,
        correlation_id: str,
        new_tier: str,
        override_reason: str,
    ) -> dict[str, Any]:
        if new_tier not in ("hot", "warm", "cold"):
            raise ReviewPolicyError("new_tier must be one of: hot, warm, cold")
        if not override_reason or len(override_reason.strip()) < 5:
            raise ReviewPolicyError("override_reason (min 5 chars) is mandatory for audited overrides.")

        task = self._store.get_review_task(task_id)
        if not task:
            raise LookupError(f"Review task not found: {task_id}")
        lead = self._store.get_lead(task["lead_id"])
        if not lead:
            raise LookupError(f"Lead not found: {task['lead_id']}")
        if lead["opt_out"]:
            raise ReviewPolicyError("Cannot override tier to bypass opt-out suppression.")

        prev_tier = lead["current_tier"]
        score_val = lead["current_score"] if lead["current_score"] is not None else 50
        self._store.save_lead_score(
            {
                "lead_id": lead["id"],
                "qualification_run_id": task.get("qualification_run_id"),
                "rubric_version": "manual_override",
                "total_score": score_val,
                "tier": new_tier,
                "confidence": lead["current_confidence"] if lead["current_confidence"] is not None else 1.0,
                "factor_breakdown": [],
                "confidence_breakdown": {},
                "disqualifiers": [],
                "explanation": f"Manual override from {prev_tier} to {new_tier}: {override_reason.strip()}",
                "overridden_by": reviewer_id,
                "override_reason": override_reason.strip(),
            }
        )
        status_map = {
            "hot": LeadStatus.QUALIFIED_HOT.value,
            "warm": LeadStatus.QUALIFIED_WARM.value,
            "cold": LeadStatus.COLD_NURTURE.value,
        }
        updated_lead = self._store.update_lead_state(
            lead["id"],
            expected_version=lead["version"],
            updates={"current_tier": new_tier, "status": status_map[new_tier]},
        )
        resolved = self._store.resolve_review_task(
            task_id, status="overridden", reviewer_id=reviewer_id, reviewer_notes=override_reason.strip()
        )
        self._store.append_audit_log(
            lead_id=lead["id"],
            actor_type="operator",
            actor_id=reviewer_id,
            action="lead.tier_overridden",
            entity_type="review_task",
            entity_id=task_id,
            correlation_id=correlation_id,
            before_state={"tier": prev_tier},
            after_state={"tier": new_tier, "reason": override_reason.strip()},
        )
        return {"review_task": resolved, "lead": updated_lead}
