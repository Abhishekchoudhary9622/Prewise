"""Unit tests for deterministic scoring rubric, confidence, routing, transitions, and retries."""

from __future__ import annotations

import pytest

from leados.followup.retry import (
    FailureKind,
    PermanentDeliveryError,
    TransientDeliveryError,
    classify_exception,
    compute_backoff_seconds,
)
from leados.normalisation.schemas import (
    AuthorityLevel,
    BudgetBand,
    CompanyFit,
    DisqualifierType,
    EngagementIntent,
    LeadExtraction,
    LeadStatus,
    LeadTier,
    NeedClarity,
    RouteAction,
    TimelineBand,
)
from leados.routing.rules import evaluate_routing
from leados.routing.transitions import InvalidStateTransitionError, validate_transition
from leados.scoring.engine import score_lead


def _hot_extraction() -> LeadExtraction:
    return LeadExtraction(
        business_need_summary="Automate 400+ weekly IG DM lead qualifications",
        need_clarity=NeedClarity.CLEAR_SPECIFIC,
        budget_band=BudgetBand.MID_MARKET,
        timeline_band=TimelineBand.IMMEDIATE,
        authority_level=AuthorityLevel.DECISION_MAKER,
        company_name="Acme Studios",
        company_fit=CompanyFit.STRONG_B2B,
        engagement_intent=EngagementIntent.EXPLICIT_BOOKING,
        evidence_quotes={
            "need": "400 weekly IG DMs",
            "budget": "$5k/month",
            "timeline": "this month",
            "authority": "I'm the founder",
        },
        field_confidence={"need": 0.95, "budget": 0.9, "timeline": 0.9, "authority": 0.92},
    )


def test_hot_lead_scores_high_and_routes_to_meeting() -> None:
    ext = _hot_extraction()
    scoring = score_lead(ext, grounding_ratio=1.0)
    assert scoring.tier == LeadTier.HOT
    assert scoring.total_score >= 70
    assert scoring.confidence >= 0.70

    route = evaluate_routing(
        is_opted_out=False,
        injection_risk_score=0.0,
        scoring=scoring,
        extraction=ext,
    )
    assert route.route == RouteAction.HOT_MEETING_WORKFLOW
    assert "propose_meeting" in route.allowed_actions
    assert route.requires_human_review is False


def test_hot_lead_with_low_confidence_escalates_to_human_review() -> None:
    ext = _hot_extraction()
    ext.contradictions_detected = ["timeline_mismatch", "budget_unclear"]
    scoring = score_lead(ext, grounding_ratio=0.1, injection_risk_score=0.5, repair_attempts_used=1)
    assert scoring.tier == LeadTier.HOT
    assert scoring.confidence < 0.70

    route = evaluate_routing(
        is_opted_out=False,
        injection_risk_score=0.5,
        scoring=scoring,
        extraction=ext,
    )
    assert route.route == RouteAction.HUMAN_REVIEW
    assert route.requires_human_review is True
    assert route.review_task_type == "hot_approval"


def test_warm_lead_missing_fields_routes_to_clarify_then_caps_at_2_turns() -> None:
    ext = LeadExtraction(
        need_clarity=NeedClarity.CLEAR_SPECIFIC,
        budget_band=BudgetBand.UNKNOWN,
        timeline_band=TimelineBand.SHORT_TERM,
        authority_level=AuthorityLevel.INFLUENCER,
        company_name="Beta Agency",
        company_fit=CompanyFit.SMALL_PLAUSIBLE,
        engagement_intent=EngagementIntent.ACTIVE_ENGAGEMENT,
    )
    scoring = score_lead(ext, grounding_ratio=0.9)
    assert scoring.tier == LeadTier.WARM
    assert "budget" in scoring.missing_fields

    r0 = evaluate_routing(
        is_opted_out=False,
        injection_risk_score=0.0,
        scoring=scoring,
        extraction=ext,
        clarification_turn_count=0,
    )
    assert r0.route == RouteAction.AUTO_CLARIFY

    r2 = evaluate_routing(
        is_opted_out=False,
        injection_risk_score=0.0,
        scoring=scoring,
        extraction=ext,
        clarification_turn_count=2,
    )
    assert r2.route == RouteAction.HUMAN_REVIEW
    assert r2.review_task_type == "clarification_limit"


def test_disqualifier_caps_score_and_forces_cold_archive() -> None:
    ext = _hot_extraction()
    ext.disqualifiers = [DisqualifierType.STUDENT_PROJECT]
    scoring = score_lead(ext, grounding_ratio=1.0)
    assert scoring.total_score <= 15
    assert scoring.tier == LeadTier.COLD
    assert scoring.cap_applied == 15

    route = evaluate_routing(
        is_opted_out=False,
        injection_risk_score=0.0,
        scoring=scoring,
        extraction=ext,
    )
    assert route.route == RouteAction.DISQUALIFIED_ARCHIVE


def test_opt_out_always_overrides_hot_lead() -> None:
    ext = _hot_extraction()
    scoring = score_lead(ext, grounding_ratio=1.0)
    route = evaluate_routing(
        is_opted_out=True,
        injection_risk_score=0.0,
        scoring=scoring,
        extraction=ext,
    )
    assert route.route == RouteAction.OPT_OUT_BLOCKED
    assert route.blocked_by_opt_out is True
    assert route.allowed_actions == ["log_only"]


def test_high_injection_escalates_even_with_no_scoring() -> None:
    route = evaluate_routing(
        is_opted_out=False,
        injection_risk_score=0.95,
        scoring=None,
        extraction=None,
    )
    assert route.route == RouteAction.HUMAN_REVIEW
    assert route.review_task_type == "injection_alert"


def test_state_transitions_enforce_opt_out_lock() -> None:
    validate_transition(LeadStatus.NEW, LeadStatus.QUALIFYING)
    validate_transition(LeadStatus.QUALIFIED_HOT, LeadStatus.MEETING_PROPOSED)
    validate_transition(LeadStatus.QUALIFIED_HOT, LeadStatus.OPTED_OUT)

    with pytest.raises(InvalidStateTransitionError):
        validate_transition(LeadStatus.OPTED_OUT, LeadStatus.MEETING_PROPOSED)
    with pytest.raises(InvalidStateTransitionError):
        validate_transition(LeadStatus.NEW, LeadStatus.MEETING_CONFIRMED)


def test_retry_taxonomy_and_backoff() -> None:
    assert classify_exception(TransientDeliveryError("429")) == FailureKind.TRANSIENT
    assert classify_exception(TimeoutError("timed out")) == FailureKind.TRANSIENT
    assert classify_exception(PermanentDeliveryError("bad recipient")) == FailureKind.PERMANENT
    b1 = compute_backoff_seconds(1, base_seconds=2.0, cap_seconds=30.0, jitter=False)
    b3 = compute_backoff_seconds(3, base_seconds=2.0, cap_seconds=30.0, jitter=False)
    b9 = compute_backoff_seconds(9, base_seconds=2.0, cap_seconds=30.0, jitter=False)
    assert b1 == 2.0
    assert b3 == 8.0
    assert b9 == 30.0
