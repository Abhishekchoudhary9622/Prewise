"""Deterministic complaint & human-handoff escalation detector."""

from __future__ import annotations

import re
from dataclasses import dataclass

COMPLAINT_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("formal_complaint", re.compile(r"\b(formal\s+complaint|file\s+a\s+complaint|make\s+a\s+complaint|billing\s+dispute|refund|chargeback|scam|fraud)\b", re.I)),
    ("legal_escalation", re.compile(r"\b(lawyer|attorney|legal\s+action|sue\s+you|report\s+you|gdpr\s+complaint)\b", re.I)),
    ("dissatisfaction", re.compile(r"\b(very\s+unhappy|extremely\s+frustrated|terrible\s+service|worst\s+experience|completely\s+unacceptable|furious|angry\s+about)\b", re.I)),
]

HUMAN_REQUEST_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("talk_to_human", re.compile(r"\b(talk|speak|chat|connect(\s+me)?|transfer(\s+me)?)\s+(to|with)\s+(a\s+)?(human|real\s+person|person|agent|representative|manager|supervisor|someone\s+real)\b", re.I)),
    ("human_please", re.compile(r"\b(human\s+please|real\s+person\s+please|need\s+a\s+human|want\s+a\s+human|escalate\s+to\s+(a\s+)?(human|manager|team))\b", re.I)),
    ("no_bot", re.compile(r"\b(no\s+bots?|not\s+a\s+bot|stop\s+using\s+a\s+bot)\b", re.I)),
]


@dataclass(frozen=True)
class EscalationCheckResult:
    requires_escalation: bool
    task_type: str | None = None      # "complaint" | "human_requested"
    matched_rule: str | None = None
    evidence: str | None = None


def detect_escalation(text: str) -> EscalationCheckResult:
    """Detect complaints or explicit requests to speak with a human operator.

    Always escalates immediately to high-priority human review rather than
    sending automated qualification replies or parking as cold.
    """
    cleaned = (text or "").strip()
    if not cleaned:
        return EscalationCheckResult(requires_escalation=False)

    for rule_name, pattern in COMPLAINT_PATTERNS:
        m = pattern.search(cleaned)
        if m:
            return EscalationCheckResult(
                requires_escalation=True,
                task_type="complaint",
                matched_rule=rule_name,
                evidence=m.group(0).strip(),
            )

    for rule_name, pattern in HUMAN_REQUEST_PATTERNS:
        m = pattern.search(cleaned)
        if m:
            return EscalationCheckResult(
                requires_escalation=True,
                task_type="human_requested",
                matched_rule=rule_name,
                evidence=m.group(0).strip(),
            )

    return EscalationCheckResult(requires_escalation=False)
