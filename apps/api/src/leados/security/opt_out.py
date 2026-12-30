"""Deterministic opt-out detection with false-positive guards.

CRITICAL: Distinguishes actual unsubscribe/opt-out REQUESTS from B2B product
requirements mentioning opt-out features (e.g., "we need opt-out handling").
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# Strong unambiguous opt-out requests / standalone commands
STRONG_OPT_OUT_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("standalone_stop", re.compile(r"^\s*(stop|unsubscribe|opt[\s-]?out|cancel|remove)\s*[.!]*\s*$", re.I)),
    ("unsubscribe", re.compile(r"\bunsubscribe(\s+me)?\b", re.I)),
    (
        "opt_out_request",
        re.compile(
            r"(\b(please|kindly|i\s+want\s+to|i'd\s+like\s+to|would\s+like\s+to|wish\s+to|need\s+to|let\s+me)\s+opt[\s-]+out\b|\bopt\s+me\s+out\b|,\s*opt[\s-]+out\s*(?:[.!]|$)|\bopt[\s-]+out\s*[.!]*$)",
            re.I,
        ),
    ),
    ("do_not_contact", re.compile(r"\b(do\s+not|don'?t)\s+(contact|message|email|text|dm|call|reach\s+out)\b", re.I)),
    ("stop_messaging", re.compile(r"\bstop\s+(messaging|emailing|texting|contacting|dming|sending|reaching\s+out|calling)\b", re.I)),
    ("remove_me", re.compile(r"\bremove\s+me\s+(from\s+)?(your|the|this)?\s*(list|emails|messages|crm|database)?\b", re.I)),
    ("take_me_off", re.compile(r"\btake\s+me\s+off\s+(your|the|this)\s*(list|emails|messages)\b", re.I)),
    ("leave_me_alone", re.compile(r"\bleave\s+me\s+alone\b", re.I)),
    ("not_interested_stop", re.compile(r"\bplease\s+stop\b", re.I)),
]


@dataclass(frozen=True)
class OptOutCheckResult:
    opted_out: bool
    matched_rule: str | None = None
    evidence: str | None = None


def detect_opt_out(text: str) -> OptOutCheckResult:
    """Detect explicit opt-out intent deterministically.

    Guards against false positives like:
    - "we need to stop losing leads"
    - "don't stop working on the proposal"
    - "we need automated opt-out handling and CRM follow-ups"
    """
    cleaned = (text or "").strip()
    if not cleaned:
        return OptOutCheckResult(opted_out=False)

    for rule_name, pattern in STRONG_OPT_OUT_PATTERNS:
        match = pattern.search(cleaned)
        if match:
            return OptOutCheckResult(
                opted_out=True,
                matched_rule=rule_name,
                evidence=match.group(0).strip(),
            )
    return OptOutCheckResult(opted_out=False)
