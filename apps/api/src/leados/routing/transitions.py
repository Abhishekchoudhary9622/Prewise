"""Allowed lead status transitions enforced strictly in Python."""

from __future__ import annotations

from leados.normalisation.schemas import LeadStatus

ALLOWED_TRANSITIONS: dict[LeadStatus, set[LeadStatus]] = {
    LeadStatus.NEW: {
        LeadStatus.QUALIFYING,
        LeadStatus.AWAITING_REVIEW,
        LeadStatus.OPTED_OUT,
        LeadStatus.DISQUALIFIED,
    },
    LeadStatus.QUALIFYING: {
        LeadStatus.AWAITING_CLARIFICATION,
        LeadStatus.AWAITING_REVIEW,
        LeadStatus.QUALIFIED_HOT,
        LeadStatus.QUALIFIED_WARM,
        LeadStatus.COLD_NURTURE,
        LeadStatus.MEETING_PROPOSED,
        LeadStatus.DISQUALIFIED,
        LeadStatus.OPTED_OUT,
    },
    LeadStatus.AWAITING_CLARIFICATION: {
        LeadStatus.QUALIFYING,
        LeadStatus.AWAITING_REVIEW,
        LeadStatus.QUALIFIED_HOT,
        LeadStatus.QUALIFIED_WARM,
        LeadStatus.COLD_NURTURE,
        LeadStatus.MEETING_PROPOSED,
        LeadStatus.OPTED_OUT,
        LeadStatus.ARCHIVED,
    },
    LeadStatus.AWAITING_REVIEW: {
        LeadStatus.QUALIFYING,
        LeadStatus.AWAITING_CLARIFICATION,
        LeadStatus.QUALIFIED_HOT,
        LeadStatus.QUALIFIED_WARM,
        LeadStatus.COLD_NURTURE,
        LeadStatus.MEETING_PROPOSED,
        LeadStatus.DISQUALIFIED,
        LeadStatus.OPTED_OUT,
        LeadStatus.ARCHIVED,
    },
    LeadStatus.QUALIFIED_HOT: {
        LeadStatus.MEETING_PROPOSED,
        LeadStatus.MEETING_CONFIRMED,
        LeadStatus.AWAITING_REVIEW,
        LeadStatus.QUALIFYING,
        LeadStatus.OPTED_OUT,
        LeadStatus.ARCHIVED,
    },
    LeadStatus.QUALIFIED_WARM: {
        LeadStatus.QUALIFYING,
        LeadStatus.AWAITING_CLARIFICATION,
        LeadStatus.AWAITING_REVIEW,
        LeadStatus.QUALIFIED_HOT,
        LeadStatus.MEETING_PROPOSED,
        LeadStatus.COLD_NURTURE,
        LeadStatus.OPTED_OUT,
        LeadStatus.ARCHIVED,
    },
    LeadStatus.COLD_NURTURE: {
        LeadStatus.QUALIFYING,
        LeadStatus.AWAITING_CLARIFICATION,
        LeadStatus.AWAITING_REVIEW,
        LeadStatus.QUALIFIED_WARM,
        LeadStatus.QUALIFIED_HOT,
        LeadStatus.OPTED_OUT,
        LeadStatus.ARCHIVED,
    },
    LeadStatus.MEETING_PROPOSED: {
        LeadStatus.MEETING_CONFIRMED,
        LeadStatus.QUALIFIED_HOT,
        LeadStatus.AWAITING_REVIEW,
        LeadStatus.OPTED_OUT,
        LeadStatus.ARCHIVED,
    },
    LeadStatus.MEETING_CONFIRMED: {
        LeadStatus.MEETING_PROPOSED,
        LeadStatus.OPTED_OUT,
        LeadStatus.ARCHIVED,
    },
    LeadStatus.DISQUALIFIED: {
        LeadStatus.QUALIFYING,
        LeadStatus.AWAITING_REVIEW,
        LeadStatus.OPTED_OUT,
        LeadStatus.ARCHIVED,
    },
    # OPTED_OUT can only return via explicit audited re-opt-in handled separately
    LeadStatus.OPTED_OUT: {LeadStatus.OPTED_OUT},
    LeadStatus.ARCHIVED: {LeadStatus.QUALIFYING, LeadStatus.OPTED_OUT},
}


class InvalidStateTransitionError(ValueError):
    """Raised when code attempts an illegal lead status transition."""


def can_transition(current: LeadStatus, target: LeadStatus) -> bool:
    if current == target:
        return True
    return target in ALLOWED_TRANSITIONS.get(current, set())


def validate_transition(current: LeadStatus, target: LeadStatus) -> None:
    if not can_transition(current, target):
        raise InvalidStateTransitionError(
            f"Illegal lead state transition: {current.value} -> {target.value}"
        )
