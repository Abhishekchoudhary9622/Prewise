"""Unit tests verifying rubric_v1 remains untouched and rubric_v2 applies budget feasibility gate."""

from __future__ import annotations

from leados.normalisation.schemas import (
    AuthorityLevel,
    BudgetBand,
    CompanyFit,
    EngagementIntent,
    LeadExtraction,
    LeadTier,
    NeedClarity,
    TimelineBand,
)
from leados.scoring.engine import score_lead


def _high_intent_constrained_budget() -> LeadExtraction:
    # Mirrors W09 profile: clear need (25) + constrained budget (8) + short_term (14)
    # + decision_maker (15) + small_plausible (6) + active_engagement (3) = 71/100
    return LeadExtraction(
        business_need_summary="Automate Instagram DM lead replies and follow-ups",
        need_clarity=NeedClarity.CLEAR_SPECIFIC,
        budget_band=BudgetBand.CONSTRAINED,
        timeline_band=TimelineBand.SHORT_TERM,
        authority_level=AuthorityLevel.DECISION_MAKER,
        company_name="Atelier Decor",
        company_fit=CompanyFit.SMALL_PLAUSIBLE,
        engagement_intent=EngagementIntent.ACTIVE_ENGAGEMENT,
    )


def test_rubric_v1_unchanged_classifies_71_as_hot() -> None:
    res = score_lead(_high_intent_constrained_budget(), rubric_version="rubric_v1", grounding_ratio=1.0)
    assert res.total_score == 71
    assert res.tier == LeadTier.HOT
    assert "Budget feasibility gate" not in res.explanation


def test_rubric_v2_preserves_intent_score_but_holds_tier_at_warm() -> None:
    res = score_lead(_high_intent_constrained_budget(), rubric_version="rubric_v2", grounding_ratio=1.0)
    assert res.total_score == 71
    assert res.raw_score == 71
    assert res.tier == LeadTier.WARM
    assert "Budget feasibility gate held tier at WARM" in res.explanation


def test_rubric_v2_allows_hot_with_feasible_budget() -> None:
    ext = _high_intent_constrained_budget()
    ext.budget_band = BudgetBand.MID_MARKET
    res = score_lead(ext, rubric_version="rubric_v2", grounding_ratio=1.0)
    assert res.total_score == 79
    assert res.tier == LeadTier.HOT
