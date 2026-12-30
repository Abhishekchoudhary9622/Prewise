"""Deterministic evidence-quote grounding verification."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

TOKEN_RE = re.compile(r"[a-z0-9$%]+")


def _normalise_for_match(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def _token_overlap(quote: str, source: str) -> float:
    q_tokens = set(TOKEN_RE.findall(quote.lower()))
    if not q_tokens:
        return 0.0
    s_tokens = set(TOKEN_RE.findall(source.lower()))
    return len(q_tokens & s_tokens) / len(q_tokens)


@dataclass(frozen=True)
class GroundingResult:
    grounding_ratio: float
    verified_quotes: dict[str, str] = field(default_factory=dict)
    ungrounded_fields: list[str] = field(default_factory=list)


def verify_evidence_grounding(
    evidence_quotes: dict[str, str],
    source_text: str,
    *,
    overlap_threshold: float = 0.75,
) -> GroundingResult:
    """Verify every extracted evidence quote actually exists in the inbound source text.

    Prevents hallucinated facts from inflating confidence or masquerading as verified quotes.
    """
    if not evidence_quotes:
        return GroundingResult(grounding_ratio=0.0)

    norm_source = _normalise_for_match(source_text)
    verified: dict[str, str] = {}
    ungrounded: list[str] = []

    for field_name, quote in evidence_quotes.items():
        if not quote or not quote.strip():
            continue
        norm_quote = _normalise_for_match(quote)
        if norm_quote in norm_source or _token_overlap(norm_quote, norm_source) >= overlap_threshold:
            verified[field_name] = quote.strip()
        else:
            ungrounded.append(field_name)

    total_checked = len(verified) + len(ungrounded)
    ratio = round(len(verified) / total_checked, 3) if total_checked > 0 else 0.0
    return GroundingResult(
        grounding_ratio=ratio,
        verified_quotes=verified,
        ungrounded_fields=ungrounded,
    )
