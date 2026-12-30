"""Regression tests for contextual, word-boundary-aware budget extraction."""

from __future__ import annotations

from leados.llm.adapters.fake_adapter import classify_budget, deterministic_extract
from leados.normalisation.schemas import BudgetBand
from leados.qualification.evidence import verify_evidence_grounding


def test_n01_totally_does_not_trigger_one_time_project_budget() -> None:
    msg = (
        "yo!! founder here at EcomDrop agency lol getting like 800 ig dms/week 😅 "
        "totally drowning... budget abt $5k/mo wanna go live this week pls can we book a call??"
    )
    ext = deterministic_extract(msg, strict_mode=True)
    assert ext.budget_band == BudgetBand.MID_MARKET
    assert ext.evidence_quotes["budget"] == "$5k/mo"
    grounding = verify_evidence_grounding({"budget": ext.evidence_quotes["budget"]}, msg)
    assert grounding.grounding_ratio == 1.0


def test_w08_build_alone_does_not_trigger_one_time_project_budget() -> None:
    msg = (
        "Team lead at Northbay SaaS. We want to build a webhook-driven lead qualification pipeline "
        "for our sales team. Budget is roughly $3.5k/month, looking at 3-6 months timeline."
    )
    ext = deterministic_extract(msg, strict_mode=True)
    assert ext.budget_band == BudgetBand.MID_MARKET
    assert ext.evidence_quotes["budget"] == "$3.5k/month"
    grounding = verify_evidence_grounding({"budget": ext.evidence_quotes["budget"]}, msg)
    assert grounding.grounding_ratio == 1.0


def test_w09_constrained_recurring_budget_preserved() -> None:
    msg = (
        "Owner of Atelier e-commerce studio. Want to automate Instagram DM lead replies and follow-ups. "
        "Have a small budget around $1k/month, looking to start this quarter."
    )
    ext = deterministic_extract(msg, strict_mode=True)
    assert ext.budget_band == BudgetBand.CONSTRAINED
    assert ext.evidence_quotes["budget"] == "$1k/month"
    grounding = verify_evidence_grounding({"budget": ext.evidence_quotes["budget"]}, msg)
    assert grounding.grounding_ratio == 1.0


def test_explicit_one_time_and_total_project_budgets() -> None:
    band_ent, _, ev_ent, _, _ = classify_budget("Budget approved at $55k total project, target rollout in 2 weeks.")
    assert band_ent == BudgetBand.ENTERPRISE
    assert ev_ent == "$55k total project"

    band_mid, _, ev_mid, _, _ = classify_budget("We have a $20k one-time budget for setup.")
    assert band_mid == BudgetBand.MID_MARKET
    assert ev_mid == "$20k one-time budget"

    band_con, _, ev_con, _, _ = classify_budget("Our total project budget is $8k.")
    assert band_con == BudgetBand.CONSTRAINED
    assert ev_con == "$8k"


def test_sentence_isolation_and_recurring_precedence() -> None:
    msg = "Last year we had a one-time budget discussion. Today we want recurring support at $5k per month."
    band, _, ev, _, _ = classify_budget(msg)
    assert band == BudgetBand.MID_MARKET
    assert ev == "$5k per month"


def test_unknown_and_no_budget_preserved() -> None:
    for msg in (
        "We receive 800 Instagram DMs/month and want automation.",
        "Still figuring out exact budget for Q3.",
        "Interested in AI workflows, can we chat?",
    ):
        band, raw, ev, _, is_no = classify_budget(msg)
        assert band == BudgetBand.UNKNOWN
        assert raw is None and ev is None and is_no is False

    band_z, _, ev_z, _, is_no_z = classify_budget("No budget right now, looking for free only tools.")
    assert band_z == BudgetBand.NO_BUDGET
    assert is_no_z is True
    assert ev_z is not None
