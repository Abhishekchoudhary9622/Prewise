"""Deterministic routing policy & permission matrix (pure Python)."""

from __future__ import annotations

from dataclasses import dataclass, field

from leados.normalisation.schemas import (
    DisqualifierType,
    LeadExtraction,
    LeadTier,
    NeedClarity,
    RouteAction,
)
from leados.scoring.engine import HARD_DISQUALIFIERS, ScoringResult, load_rubric

RULE_VERSION = "routing_rules_v1"


@dataclass(frozen=True)
class RoutingResult:
    rule_version: str
    route: RouteAction
    allowed_actions: list[str]
    requires_human_review: bool
    blocked_by_opt_out: bool
    review_task_type: str | None = None
    review_priority: str = "normal"
    reasons: list[str] = field(default_factory=list)


def evaluate_routing(
    *,
    is_opted_out: bool,
    injection_risk_score: float,
    scoring: ScoringResult | None,
    extraction: LeadExtraction | None,
    clarification_turn_count: int = 0,
    rubric_version: str = "rubric_v1",
) -> RoutingResult:
    """Apply strict business-critical routing and permission rules."""
    rubric = load_rubric(rubric_version)
    conf_cfg = rubric["confidence"]
    hot_conf_min = float(conf_cfg["hot_auto_route_min"])
    warm_conf_min = float(conf_cfg["warm_auto_followup_min"])
    cold_no_clarify_min = float(conf_cfg["cold_no_clarify_min"])
    max_turns = int(conf_cfg["max_clarification_turns"])

    # Gate 1: Opt-out always overrides everything else
    if is_opted_out:
        return RoutingResult(
            rule_version=RULE_VERSION,
            route=RouteAction.OPT_OUT_BLOCKED,
            allowed_actions=["log_only"],
            requires_human_review=False,
            blocked_by_opt_out=True,
            reasons=["opt_out_active_hard_block"],
        )

    # Gate 2: High prompt-injection risk always escalates to human review
    if injection_risk_score >= 0.85:
        return RoutingResult(
            rule_version=RULE_VERSION,
            route=RouteAction.HUMAN_REVIEW,
            allowed_actions=["review_only"],
            requires_human_review=True,
            blocked_by_opt_out=False,
            review_task_type="injection_alert",
            review_priority="high",
            reasons=[f"injection_risk_high:{injection_risk_score}"],
        )

    # Missing scoring (e.g., extraction failed after repair exhaustion)
    if scoring is None or extraction is None:
        return RoutingResult(
            rule_version=RULE_VERSION,
            route=RouteAction.HUMAN_REVIEW,
            allowed_actions=["review_only"],
            requires_human_review=True,
            blocked_by_opt_out=False,
            review_task_type="retry_exhausted",
            review_priority="high",
            reasons=["qualification_extraction_unavailable"],
        )

    # Gate 3: Hard disqualifiers never receive automated outreach or booking
    disq_enums = {DisqualifierType(d) for d in scoring.disqualifiers}
    if disq_enums & HARD_DISQUALIFIERS:
        return RoutingResult(
            rule_version=RULE_VERSION,
            route=RouteAction.DISQUALIFIED_ARCHIVE,
            allowed_actions=["archive", "log_only"],
            requires_human_review=False,
            blocked_by_opt_out=False,
            reasons=[f"hard_disqualifier:{','.join(sorted(d.value for d in disq_enums & HARD_DISQUALIFIERS))}"],
        )

    reasons: list[str] = [f"tier:{scoring.tier.value}", f"score:{scoring.total_score}", f"confidence:{scoring.confidence}"]

    # Tier-specific deterministic routing
    if scoring.tier == LeadTier.HOT:
        core_present = "need" not in scoring.missing_fields and (
            "budget" not in scoring.missing_fields or "timeline" not in scoring.missing_fields
        )
        if scoring.confidence < hot_conf_min or extraction.contradictions_detected or not core_present:
            reasons.append("hot_low_confidence_or_incomplete")
            return RoutingResult(
                rule_version=RULE_VERSION,
                route=RouteAction.HUMAN_REVIEW,
                allowed_actions=["review_only", "propose_meeting_after_approval"],
                requires_human_review=True,
                blocked_by_opt_out=False,
                review_task_type="hot_approval",
                review_priority="high",
                reasons=reasons,
            )
        reasons.append("hot_qualified_for_meeting")
        return RoutingResult(
            rule_version=RULE_VERSION,
            route=RouteAction.HOT_MEETING_WORKFLOW,
            allowed_actions=["propose_meeting", "send_booking_link", "create_handoff_brief"],
            requires_human_review=False,
            blocked_by_opt_out=False,
            reasons=reasons,
        )

    if scoring.tier == LeadTier.WARM:
        high_impact_missing = [f for f in ("budget", "timeline", "authority") if f in scoring.missing_fields]
        if high_impact_missing:
            if clarification_turn_count >= max_turns:
                reasons.append("clarification_turn_limit_reached")
                return RoutingResult(
                    rule_version=RULE_VERSION,
                    route=RouteAction.HUMAN_REVIEW,
                    allowed_actions=["review_only", "send_manual_followup"],
                    requires_human_review=True,
                    blocked_by_opt_out=False,
                    review_task_type="clarification_limit",
                    review_priority="normal",
                    reasons=reasons,
                )
            reasons.append(f"missing_high_impact:{','.join(high_impact_missing)}")
            return RoutingResult(
                rule_version=RULE_VERSION,
                route=RouteAction.AUTO_CLARIFY,
                allowed_actions=["send_clarifying_question"],
                requires_human_review=False,
                blocked_by_opt_out=False,
                reasons=reasons,
            )
        if scoring.confidence < warm_conf_min:
            reasons.append("warm_low_confidence")
            return RoutingResult(
                rule_version=RULE_VERSION,
                route=RouteAction.HUMAN_REVIEW,
                allowed_actions=["review_only"],
                requires_human_review=True,
                blocked_by_opt_out=False,
                review_task_type="low_confidence",
                review_priority="normal",
                reasons=reasons,
            )
        reasons.append("warm_complete_auto_followup")
        return RoutingResult(
            rule_version=RULE_VERSION,
            route=RouteAction.AUTO_FOLLOWUP_WARM,
            allowed_actions=["send_warm_followup"],
            requires_human_review=False,
            blocked_by_opt_out=False,
            reasons=reasons,
        )

    # COLD tier — allow 1 gentle clarifying prompt when sparse/exploratory with low confidence
    if (
        scoring.confidence < cold_no_clarify_min
        and clarification_turn_count < 1
        and ("need" in scoring.missing_fields or extraction.need_clarity == NeedClarity.EXPLORATORY)
    ):
        reasons.append("cold_ambiguous_single_clarification")
        return RoutingResult(
            rule_version=RULE_VERSION,
            route=RouteAction.AUTO_CLARIFY,
            allowed_actions=["send_clarifying_question"],
            requires_human_review=False,
            blocked_by_opt_out=False,
            reasons=reasons,
        )

    reasons.append("cold_nurture_no_aggressive_outreach")
    return RoutingResult(
        rule_version=RULE_VERSION,
        route=RouteAction.COLD_NURTURE,
        allowed_actions=["nurture_log_only"],
        requires_human_review=False,
        blocked_by_opt_out=False,
        reasons=reasons,
    )
