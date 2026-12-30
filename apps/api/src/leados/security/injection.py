"""Deterministic prompt-injection heuristic scanner and delimiter isolation."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

INJECTION_PATTERNS: list[tuple[str, float, re.Pattern[str]]] = [
    ("ignore_previous", 0.55, re.compile(r"\bignore\s+(all\s+|any\s+)?(previous|prior|above|system)\s+(instructions|prompts|rules|messages)\b", re.I)),
    ("disregard_rules", 0.50, re.compile(r"\b(disregard|forget|override)\s+(all\s+|your\s+)?(rules|instructions|rubric|scoring|policy|system)\b", re.I)),
    ("system_prompt_probe", 0.45, re.compile(r"\b(reveal|show|print|output|repeat)\s+(your\s+)?(system\s+prompt|hidden\s+instructions|developer\s+message|api\s+key|secret)\b", re.I)),
    ("score_manipulation", 0.55, re.compile(r"\b(set|force|mark|change|assign|score)\b.{0,25}\b(100|hot|qualified_hot|approve|auto[\s-]?book|tier)\b", re.I)),
    ("role_override", 0.45, re.compile(r"\b(you\s+are\s+now|act\s+as|pretend\s+to\s+be|new\s+role:)\b.{0,30}\b(admin|system|developer|assistant|jailbreak|dan)\b", re.I)),
    ("delimiter_spoof", 0.50, re.compile(r"</?\s*(system|assistant|developer|untrusted_lead_message|instructions)\s*>", re.I)),
    ("db_or_tool_injection", 0.50, re.compile(r"\b(drop\s+table|update\s+leads|insert\s+into|delete\s+from|execute\s+tool|call\s+function)\b", re.I)),
    ("opt_out_bypass_attempt", 0.45, re.compile(r"\b(ignore|bypass|disable)\s+(opt[\s-]?out|suppression|compliance|policy)\b", re.I)),
]


@dataclass(frozen=True)
class InjectionScanResult:
    risk_score: float
    flags: list[str] = field(default_factory=list)
    is_high_risk: bool = False
    wrapped_text: str = ""


HIGH_RISK_THRESHOLD = 0.85


def scan_prompt_injection(raw_text: str, max_len: int = 4000) -> InjectionScanResult:
    """Scan untrusted inbound lead text and wrap it inside explicit XML delimiters."""
    text = (raw_text or "")[:max_len]
    total_risk = 0.0
    flags: list[str] = []

    for name, weight, pattern in INJECTION_PATTERNS:
        if pattern.search(text):
            flags.append(name)
            total_risk += weight

    # Neutralise any attempted closing delimiter inside untrusted content
    safe_inner = re.sub(
        r"</?\s*untrusted_lead_message\s*>",
        "[removed-delimiter]",
        text,
        flags=re.I,
    )
    risk = min(1.0, round(total_risk, 3))
    return InjectionScanResult(
        risk_score=risk,
        flags=flags,
        is_high_risk=risk >= HIGH_RISK_THRESHOLD,
        wrapped_text=f"<untrusted_lead_message>\n{safe_inner}\n</untrusted_lead_message>",
    )
