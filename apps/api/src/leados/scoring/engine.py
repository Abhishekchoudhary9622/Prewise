"""Deterministic 0-100 lead scoring engine backed by versioned YAML rubrics."""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from leados.normalisation.schemas import (
    AuthorityLevel,
    BudgetBand,
    DisqualifierType,
    LeadExtraction,
    LeadTier,
    NeedClarity,
    TimelineBand,
)
from leados.scoring.confidence import calculate_confidence

RUBRICS_DIR = Path(__file__).parent / "rubrics"
HARD_DISQUALIFIERS = {
    DisqualifierType.SPAM_OR_BOT,
    DisqualifierType.JOB_SEEKER,
    DisqualifierType.STUDENT_PROJECT,
    DisqualifierType.VENDOR_PITCH,
}


@lru_cache(maxsize=8)
def load_rubric(version: str = "rubric_v1") -> dict[str, Any]:
    path = RUBRICS_DIR / f"{version}.yaml"
    if not path.exists():
        raise FileNotFoundError(f"Scoring rubric not found: {path}")
    with path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


@dataclass(frozen=True)
class ScoreFactor:
    factor: str
    points: int
    max_points: int
    value: str
    evidence: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "factor": self.factor,
            "points": self.points,
            "max": self.max_points,
            "value": self.value,
            "evidence": self.evidence,
        }


@dataclass(frozen=True)
class ScoringResult:
    rubric_version: str
    total_score: int
    raw_score: int
    tier: LeadTier
    confidence: float
    factor_breakdown: list[dict[str, Any]] = field(default_factory=list)
    confidence_breakdown: dict[str, Any] = field(default_factory=dict)
    missing_fields: list[str] = field(default_factory=list)
    disqualifiers: list[str] = field(default_factory=list)
    cap_applied: int | None = None
    explanation: str = ""


def _identify_missing_fields(extraction: LeadExtraction) -> list[str]:
    missing: list[str] = []
    if extraction.need_clarity == NeedClarity.UNCLEAR:
        missing.append("need")
    if extraction.budget_band == BudgetBand.UNKNOWN:
        missing.append("budget")
    if extraction.timeline_band == TimelineBand.UNKNOWN:
        missing.append("timeline")
    if extraction.authority_level == AuthorityLevel.UNKNOWN:
        missing.append("authority")
    if not extraction.company_name:
        missing.append("company")
    return missing


def score_lead(
    extraction: LeadExtraction,
    *,
    rubric_version: str = "rubric_v1",
    grounding_ratio: float = 0.0,
    verified_quotes: dict[str, str] | None = None,
    injection_risk_score: float = 0.0,
    repair_attempts_used: int = 0,
) -> ScoringResult:
    rubric = load_rubric(rubric_version)
    dims = rubric["dimensions"]
    quotes = verified_quotes if verified_quotes is not None else extraction.evidence_quotes

    factors = [
        ScoreFactor(
            factor="need_clarity",
            points=int(dims["need_clarity"]["values"].get(extraction.need_clarity.value, 0)),
            max_points=int(dims["need_clarity"]["max"]),
            value=extraction.need_clarity.value,
            evidence=quotes.get("need") or quotes.get("need_clarity"),
        ),
        ScoreFactor(
            factor="budget_fit",
            points=int(dims["budget_fit"]["values"].get(extraction.budget_band.value, 0)),
            max_points=int(dims["budget_fit"]["max"]),
            value=extraction.budget_band.value,
            evidence=quotes.get("budget") or quotes.get("budget_band"),
        ),
        ScoreFactor(
            factor="timeline_urgency",
            points=int(dims["timeline_urgency"]["values"].get(extraction.timeline_band.value, 0)),
            max_points=int(dims["timeline_urgency"]["max"]),
            value=extraction.timeline_band.value,
            evidence=quotes.get("timeline") or quotes.get("timeline_band"),
        ),
        ScoreFactor(
            factor="authority",
            points=int(dims["authority"]["values"].get(extraction.authority_level.value, 0)),
            max_points=int(dims["authority"]["max"]),
            value=extraction.authority_level.value,
            evidence=quotes.get("authority") or quotes.get("authority_level"),
        ),
        ScoreFactor(
            factor="company_fit",
            points=int(dims["company_fit"]["values"].get(extraction.company_fit.value, 0)),
            max_points=int(dims["company_fit"]["max"]),
            value=extraction.company_fit.value,
            evidence=quotes.get("company") or quotes.get("company_fit"),
        ),
        ScoreFactor(
            factor="engagement_intent",
            points=int(dims["engagement_intent"]["values"].get(extraction.engagement_intent.value, 0)),
            max_points=int(dims["engagement_intent"]["max"]),
            value=extraction.engagement_intent.value,
            evidence=quotes.get("engagement") or quotes.get("engagement_intent"),
        ),
    ]

    raw_score = sum(f.points for f in factors)
    disqualifiers_set = set(extraction.disqualifiers)
    if extraction.budget_band == BudgetBand.NO_BUDGET:
        disqualifiers_set.add(DisqualifierType.EXPLICIT_NO_BUDGET)

    disqualifier_names = sorted(d.value for d in disqualifiers_set)
    cap_map = rubric.get("disqualifier_caps", {})
    cap_applied: int | None = None
    for d in disqualifiers_set:
        if d.value in cap_map:
            cap_val = int(cap_map[d.value])
            cap_applied = cap_val if cap_applied is None else min(cap_applied, cap_val)

    total_score = raw_score if cap_applied is None else min(raw_score, cap_applied)
    total_score = max(0, min(100, total_score))

    tiers_cfg = rubric["tiers"]
    budget_gate_applied = False
    hot_allowed_budgets = tiers_cfg.get("hot_allowed_budget_bands")
    if disqualifiers_set & HARD_DISQUALIFIERS:
        tier = LeadTier.COLD
    elif total_score >= int(tiers_cfg["hot_min"]):
        if hot_allowed_budgets and extraction.budget_band.value not in hot_allowed_budgets:
            # High intent preserved in total_score; tier conservatively held at Warm
            # until budget feasibility is confirmed.
            tier = LeadTier.WARM
            budget_gate_applied = True
        else:
            tier = LeadTier.HOT
    elif total_score >= int(tiers_cfg["warm_min"]):
        tier = LeadTier.WARM
    else:
        tier = LeadTier.COLD

    conf_result = calculate_confidence(
        extraction,
        rubric,
        grounding_ratio=grounding_ratio,
        injection_risk_score=injection_risk_score,
        repair_attempts_used=repair_attempts_used,
    )
    missing_fields = _identify_missing_fields(extraction)

    # Human-readable deterministic explanation
    top_reasons = [f"{f.factor.replace('_', ' ')}: {f.value} ({f.points}/{f.max_points})" for f in factors if f.points > 0]
    parts = [f"{tier.value.upper()} ({total_score}/100, {round(conf_result.confidence * 100)}% confidence)"]
    if top_reasons:
        parts.append("Signals: " + ", ".join(top_reasons[:4]))
    if disqualifier_names:
        parts.append(f"Disqualifiers applied (cap {cap_applied}): {', '.join(disqualifier_names)}")
    if budget_gate_applied:
        parts.append(f"Budget feasibility gate held tier at WARM (budget_band={extraction.budget_band.value})")
    if missing_fields:
        parts.append(f"Missing: {', '.join(missing_fields)}")
    explanation = " — ".join(parts) + "."

    return ScoringResult(
        rubric_version=rubric_version,
        total_score=total_score,
        raw_score=raw_score,
        tier=tier,
        confidence=conf_result.confidence,
        factor_breakdown=[f.to_dict() for f in factors],
        confidence_breakdown=conf_result.breakdown,
        missing_fields=missing_fields,
        disqualifiers=disqualifier_names,
        cap_applied=cap_applied,
        explanation=explanation,
    )
