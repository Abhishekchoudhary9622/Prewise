"""Meeting booking workflow strictly gated by Hot tier/approval and opt-out rules."""

from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from leados.db.store import LeadOSStore
from leados.normalisation.schemas import LeadStatus


class MeetingPolicyError(ValueError):
    """Raised when a booking violates business rules (e.g., opted-out or non-Hot lead)."""


class CalendarAdapter(Protocol):
    provider_name: str

    def book_slot(self, *, lead_id: str, start: str, end: str, idempotency_key: str) -> dict[str, str]: ...


class MockCalendarAdapter:
    provider_name = "mock"

    def book_slot(self, *, lead_id: str, start: str, end: str, idempotency_key: str) -> dict[str, str]:
        ext_id = f"cal_mock_{hashlib.sha256(idempotency_key.encode()).hexdigest()[:14]}"
        return {
            "external_booking_id": ext_id,
            "booking_url": f"https://cal.com/prewise-leados/bookings/{ext_id}",
        }


def default_slots(count: int = 3) -> list[dict[str, str]]:
    base = datetime.now(UTC).replace(minute=0, second=0, microsecond=0) + timedelta(days=1)
    slots: list[dict[str, str]] = []
    hours = [10, 14, 16]
    cursor = base
    while len(slots) < count:
        if cursor.weekday() < 5:
            start = cursor.replace(hour=hours[len(slots) % len(hours)])
            slots.append({"start": start.isoformat(), "end": (start + timedelta(minutes=30)).isoformat(), "timezone": "UTC"})
        cursor += timedelta(days=1)
    return slots


class MeetingService:
    def __init__(self, *, store: LeadOSStore, calendar: CalendarAdapter | None = None) -> None:
        self._store = store
        self._calendar = calendar or MockCalendarAdapter()

    def propose_meeting(
        self,
        *,
        lead_id: str,
        actor_id: str,
        correlation_id: str,
        slots: list[dict[str, str]] | None = None,
        allow_override: bool = False,
    ) -> dict[str, Any]:
        lead = self._store.get_lead(lead_id)
        if not lead:
            raise LookupError(f"Lead not found: {lead_id}")
        if lead["opt_out"]:
            raise MeetingPolicyError("Cannot propose a meeting for an opted-out lead.")
        if not allow_override and lead["current_tier"] != "hot":
            raise MeetingPolicyError(
                f"Automated meeting booking is restricted to Hot leads (current tier: {lead['current_tier']})."
            )

        chosen_slots = slots or default_slots(3)
        latest_run = self._store.get_latest_qualification_run(lead_id)
        meeting = self._store.create_meeting(
            {
                "lead_id": lead_id,
                "qualification_run_id": latest_run["id"] if latest_run else None,
                "status": "proposed",
                "proposed_slots": chosen_slots,
                "timezone": "UTC",
                "calendar_provider": self._calendar.provider_name,
                "handoff_brief": f"Meeting proposed for {lead.get('full_name') or 'Lead'} (Score: {lead.get('current_score')}/100).",
            }
        )
        self._store.update_lead_state(
            lead_id,
            expected_version=lead["version"],
            updates={"status": LeadStatus.MEETING_PROPOSED.value},
        )
        self._store.append_audit_log(
            lead_id=lead_id,
            actor_type="operator",
            actor_id=actor_id,
            action="meeting.proposed",
            entity_type="meeting",
            entity_id=meeting["id"],
            correlation_id=correlation_id,
            after_state={"slots_count": len(chosen_slots)},
        )
        return meeting

    def confirm_meeting(
        self,
        *,
        meeting_id: str,
        slot_start: str,
        slot_end: str,
        actor_id: str,
        correlation_id: str,
    ) -> dict[str, Any]:
        meeting = self._store.get_meeting(meeting_id)
        if not meeting:
            raise LookupError(f"Meeting not found: {meeting_id}")
        if meeting["status"] == "confirmed":
            return meeting  # Idempotent confirmation

        lead = self._store.get_lead(meeting["lead_id"])
        if not lead:
            raise LookupError(f"Lead not found: {meeting['lead_id']}")
        if lead["opt_out"]:
            raise MeetingPolicyError("Cannot confirm a meeting for an opted-out lead.")

        idemp = f"meet:{meeting_id}:{slot_start}"
        booking = self._calendar.book_slot(
            lead_id=lead["id"], start=slot_start, end=slot_end, idempotency_key=idemp
        )
        now_iso = datetime.now(UTC).isoformat()
        updated = self._store.update_meeting(
            meeting_id,
            {
                "status": "confirmed",
                "scheduled_start": slot_start,
                "scheduled_end": slot_end,
                "external_booking_id": booking["external_booking_id"],
                "booking_url": booking["booking_url"],
                "confirmation_sent_at": now_iso,
            },
        )
        self._store.update_lead_state(
            lead["id"],
            expected_version=lead["version"],
            updates={"status": LeadStatus.MEETING_CONFIRMED.value},
        )
        self._store.enqueue_followup_job(
            {
                "lead_id": lead["id"],
                "idempotency_key": f"meet_conf:{meeting_id}",
                "channel": "email" if lead.get("primary_email") else "instagram",
                "job_type": "meeting_confirmation",
                "payload": {
                    "body": f"Your Prewise discovery call is confirmed for {slot_start}. Booking link: {booking['booking_url']}",
                    "recipient_email": lead.get("primary_email"),
                    "meeting_id": meeting_id,
                },
            }
        )
        self._store.append_audit_log(
            lead_id=lead["id"],
            actor_type="operator",
            actor_id=actor_id,
            action="meeting.confirmed",
            entity_type="meeting",
            entity_id=meeting_id,
            correlation_id=correlation_id,
            after_state={"scheduled_start": slot_start, "external_booking_id": booking["external_booking_id"]},
        )
        return updated

    def cancel_meeting(
        self,
        *,
        meeting_id: str,
        actor_id: str,
        correlation_id: str,
        reason: str = "cancelled_by_operator",
    ) -> dict[str, Any]:
        meeting = self._store.get_meeting(meeting_id)
        if not meeting:
            raise LookupError(f"Meeting not found: {meeting_id}")
        updated = self._store.update_meeting(meeting_id, {"status": "cancelled"})
        self._store.append_audit_log(
            lead_id=meeting["lead_id"],
            actor_type="operator",
            actor_id=actor_id,
            action="meeting.cancelled",
            entity_type="meeting",
            entity_id=meeting_id,
            correlation_id=correlation_id,
            after_state={"status": "cancelled", "reason": reason},
        )
        return updated
