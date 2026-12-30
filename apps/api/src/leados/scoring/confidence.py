"""Deterministic confidence calculator (decoupled from lead score)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from leados.normalisation.schemas import (
    AuthorityLevel,
    BudgetBand,
    CompanyFit,
    LeadExtraction,
    NeedClarity,
    TimelineBand,
)


@dataclass(frozen=True)
class ConfidenceResult:
    confidence: float
    breakdown: dict[str, Any] = field(default_factory=dict)


def calculate_confidence(
    extraction: LeadExtraction,
    rubric: dict[str, Any],
    *,
    grounding_ratio: float,
    injection_risk_score: float = 0.0,
    repair_attempts_used: int = 0,
) -> ConfidenceResult:
    conf_cfg = rubric["confidence"]
    weights = conf_cfg["weights"]
    comp_weights = conf_cfg["completeness_fields"]
    penalties = conf_cfg["penalties"]

    # 1. Completeness ratio over core business fields
    present_map = {
        "need": extraction.need_clarity != NeedClarity.UNCLEAR,
        "budget": extraction.budget_band != BudgetBand.UNKNOWN,
        "timeline": extraction.timeline_band != TimelineBand.UNKNOWN,
        "authority": extraction.authority_level != AuthorityLevel.UNKNOWN,
        "company": extraction.company_fit != CompanyFit.UNVERIFIED or bool(extraction.company_name),
    }
    completeness = sum(comp_weights[k] for k, is_present in present_map.items() if is_present)
    completeness = round(min(1.0, max(0.0, completeness)), 3)

    # 2. Evidence grounding ratio (deterministic quote check)
    grounding = round(min(1.0, max(0.0, grounding_ratio)), 3)

    # 3. Calibrated LLM field confidence (capped conservatively)
    llm_cap = float(penalties["llm_confidence_cap"])
    raw_confs = [
        min(llm_cap, max(0.0, float(v)))
        for v in extraction.field_confidence.values()
        if isinstance(v, (int, float))
    ]
    llm_cal = round(sum(raw_confs) / len(raw_confs), 3) if raw_confs else round(completeness * 0.85, 3)

    # 4. Consistency & signal integrity
    consistency = 1.0
    penalty_reasons: list[str] = []
    if extraction.contradictions_detected:
        delta = len(extraction.contradictions_detected) * float(penalties["per_contradiction"])
        consistency -= delta
        penalty_reasons.append(f"contradictions:{len(extraction.contradictions_detected)}")
    if injection_risk_score >= 0.85:
        consistency -= float(penalties["high_injection"])
        penalty_reasons.append("high_injection_risk")
    elif injection_risk_score >= 0.40:
        consistency -= float(penalties["medium_injection"])
        penalty_reasons.append("medium_injection_risk")
    if repair_attempts_used > 0:
        consistency -= float(penalties["repair_retry_used"])
        penalty_reasons.append(f"repair_retries:{repair_attempts_used}")
    consistency = round(max(0.0, min(1.0, consistency)), 3)

    total = (
        weights["completeness"] * completeness
        + weights["grounding"] * grounding
        + weights["llm_calibrated"] * llm_cal
        + weights["consistency"] * consistency
    )
    total = round(max(0.0, min(1.0, total)), 3)

    return ConfidenceResult(
        confidence=total,
        breakdown={
            "completeness": completeness,
            "grounding": grounding,
            "llm_calibrated": llm_cal,
            "consistency": consistency,
            "weights": weights,
            "present_fields": present_map,
            "penalty_reasons": penalty_reasons,
        },
    )
