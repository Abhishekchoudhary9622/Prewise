"""Deterministic outbound message policy validator."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

URL_RE = re.compile(r"https?://[^\s)>\"']+", re.I)
FORBIDDEN_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("prompt_leak", re.compile(r"(untrusted_lead_message|system\s+prompt|you\s+are\s+an?\s+ai\s+assistant|rubric_v\d)", re.I)),
    ("unapproved_discount", re.compile(r"\b(\d{1,3}%\s*off|free\s+for\s+life|guaranteed\s+roi|100%\s+guaranteed|special\s+discount)\b", re.I)),
    ("secret_leak", re.compile(r"(sk-[A-Za-z0-9]{16,}|gsk_[A-Za-z0-9]{16,}|eyJ[A-Za-z0-9_-]{20,})")),
    ("legal_threat_or_rudeness", re.compile(r"\b(stupid|idiot|shut\s+up|lawsuit)\b", re.I)),
]
ALLOWED_URL_HOSTS = ("prewise.example", "cal.com", "calendly.com", "localhost")


@dataclass(frozen=True)
class PolicyValidationResult:
    passed: bool
    violations: list[str] = field(default_factory=list)


def validate_outbound_message(
    text: str,
    *,
    is_opted_out: bool = False,
    allow_booking_link: bool = False,
    max_length: int = 1200,
) -> PolicyValidationResult:
    violations: list[str] = []

    if is_opted_out:
        violations.append("lead_opted_out")
    cleaned = (text or "").strip()
    if not cleaned:
        violations.append("empty_message")
    if len(cleaned) > max_length:
        violations.append("exceeds_max_length")

    for name, pattern in FORBIDDEN_PATTERNS:
        if pattern.search(cleaned):
            violations.append(name)

    for url in URL_RE.findall(cleaned):
        if not allow_booking_link:
            violations.append("unexpected_url_in_copy")
            break
        if not any(host in url.lower() for host in ALLOWED_URL_HOSTS):
            violations.append("unapproved_external_url")
            break

    return PolicyValidationResult(passed=len(violations) == 0, violations=violations)
