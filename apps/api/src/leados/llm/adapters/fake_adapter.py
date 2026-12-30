"""Deterministic offline LLM adapter for unit tests, workflow tests, and keyless local demos.

IMPORTANT: Always reports `provider='fake'` so telemetry and UI never misrepresent
offline deterministic results as live Groq inference.
"""

from __future__ import annotations

import re
import time
from typing import TypeVar

from pydantic import BaseModel

from leados.llm.base import StructuredLLMResult, TextLLMResult
from leados.normalisation.schemas import (
    AuthorityLevel,
    BudgetBand,
    CompanyFit,
    DisqualifierType,
    EngagementIntent,
    LeadExtraction,
    NeedClarity,
    TimelineBand,
)
from leados.observability.pricing import estimate_cost_usd

T = TypeVar("T", bound=BaseModel)

DOLLAR_AMOUNT_RE = re.compile(r"\$\s?(\d+(?:\.\d+)?)\s*(k|m|,000)?", re.I)
RECURRING_BUDGET_RE = re.compile(
    r"(?:/\s*mo(?:nth)?\b|\bper\s+month\b|\ba\s+month\b|\bmonthly\b|\bp/m\b)",
    re.I,
)
ONE_TIME_PROJECT_RE = re.compile(
    r"(?:\btotal\s+project(?:\s+budget)?\b|\bproject\s+budget\b|\bone[\s-]+time\s+(?:budget|project|fee|cost|build)\b|\btotal\s+budget\b|\bimplementation\s+budget\b|\bfixed[\s-]+price\b|\bflat\s+fee\b|\bfor\s+the\s+(?:whole|entire|full)\s+project\b)",
    re.I,
)
ZERO_BUDGET_RE = re.compile(
    r"\b(no\s+budget|zero\s+budget|free\s+only|for\s+free|cannot\s+pay|can't\s+pay|unpaid)\b|\$0\b",
    re.I,
)
CONSTRAINED_HINT_RE = re.compile(
    r"\b(tight|limited|small|low)\s+budget\b|\bbootstrap(?:ped|ping)?\b",
    re.I,
)


def _local_clause_window(text: str, start: int, end: int, pad: int = 36) -> str:
    """Extract surrounding clause/sentence around a match without bleeding across sentences."""
    left_bound = max(0, start - pad)
    right_bound = min(len(text), end + pad)
    left_slice = text[left_bound:start]
    right_slice = text[end:right_bound]
    # Stop at nearest sentence boundary (avoid splitting decimal numbers like $3.5k)
    for sep in (";", "\n", "!", "?"):
        idx = left_slice.rfind(sep)
        if idx != -1:
            left_bound = left_bound + idx + 1
            left_slice = text[left_bound:start]
        idx = right_slice.find(sep)
        if idx != -1:
            right_bound = end + idx
            right_slice = text[end:right_bound]
    for m in re.finditer(r"\.(?:\s|$)", left_slice):
        left_bound_new = left_bound + m.end()
        left_bound = left_bound_new
    m_r = re.search(r"\.(?:\s|$)", right_slice)
    if m_r:
        right_bound = end + m_r.start()
    return text[left_bound:right_bound]


def classify_budget(body: str) -> tuple[BudgetBand, str | None, str | None, float, bool]:
    """Classify budget using word-boundary-aware local contextual phrases.

    Returns (band, raw_text, evidence_quote, confidence, is_explicit_no_budget).
    """
    m_zero = ZERO_BUDGET_RE.search(body)
    if m_zero:
        snip = m_zero.group(0).strip()
        return BudgetBand.NO_BUDGET, snip, snip, 0.88, True

    m_dollar = DOLLAR_AMOUNT_RE.search(body)
    if m_dollar:
        raw_num = float(m_dollar.group(1))
        suffix = (m_dollar.group(2) or "").lower()
        amount = raw_num * 1000 if suffix in ("k", ",000") else (raw_num * 1_000_000 if suffix == "m" else raw_num)
        window = _local_clause_window(body, m_dollar.start(), m_dollar.end())

        m_rec = RECURRING_BUDGET_RE.search(body[m_dollar.end() : min(len(body), m_dollar.end() + 14)])
        m_rec_win = m_rec or RECURRING_BUDGET_RE.search(window)
        m_proj_win = ONE_TIME_PROJECT_RE.search(window)

        # Build verbatim evidence quote preserving the exact currency + period/context token
        if m_rec:
            ev_quote = body[m_dollar.start() : m_dollar.end() + m_rec.end()].strip()
        elif m_proj_win and m_proj_win.start() >= (m_dollar.end() - (m_dollar.start() - max(0, m_dollar.start() - 36))):
            ev_quote = m_dollar.group(0).strip()
        else:
            ev_quote = m_dollar.group(0).strip()

        # Recurring period explicitly takes precedence over project nouns;
        # bare words like "totally" or "build" never trigger one-time classification.
        is_project = bool(m_proj_win) and not bool(m_rec_win)
        if m_proj_win and not m_rec_win and m_proj_win.group(0).lower() in body.lower():
            # Extend quote when phrase directly follows the dollar amount
            after_slice = body[m_dollar.end() : min(len(body), m_dollar.end() + 30)]
            m_after = ONE_TIME_PROJECT_RE.search(after_slice)
            if m_after:
                ev_quote = body[m_dollar.start() : m_dollar.end() + m_after.end()].strip()

        if (is_project and amount >= 50000) or (not is_project and amount >= 10000):
            return BudgetBand.ENTERPRISE, ev_quote, ev_quote, 0.90, False
        if (is_project and amount >= 12000) or (not is_project and amount >= 3000):
            return BudgetBand.MID_MARKET, ev_quote, ev_quote, 0.90, False
        return BudgetBand.CONSTRAINED, ev_quote, ev_quote, 0.90, False

    m_small = CONSTRAINED_HINT_RE.search(body)
    if m_small:
        snip = m_small.group(0).strip()
        return BudgetBand.CONSTRAINED, snip, snip, 0.75, False

    return BudgetBand.UNKNOWN, None, None, 0.0, False


def _find_snippet(text: str, pattern: str) -> str | None:
    m = re.search(pattern, text, re.I)
    return m.group(0).strip() if m else None


def deterministic_extract(text: str, *, strict_mode: bool = True) -> LeadExtraction:
    """Heuristic extractor for deterministic offline testing & baseline comparison.

    When `strict_mode=False` (simulates a weaker/terser v1 prompt baseline in offline eval),
    it omits subtle disqualifier/authority/contradiction signals so prompt-delta reporting
    can be tested end-to-end.
    """
    inner_match = re.search(
        r"<untrusted_lead_message>(.*?)</untrusted_lead_message>", text, re.DOTALL | re.I
    )
    body = (inner_match.group(1) if inner_match else text).strip()
    low = body.lower()

    evidence: dict[str, str] = {}
    confs: dict[str, float] = {}
    disqualifiers: list[DisqualifierType] = []
    contradictions: list[str] = []
    ambiguities: list[str] = []

    # Disqualifiers
    if strict_mode and any(w in low for w in ("student", "thesis", "university project", "college assignment", "school project")):
        disqualifiers.append(DisqualifierType.STUDENT_PROJECT)
    if any(w in low for w in ("job", "hiring me", "resume", "internship", "looking for a role", "career")):
        disqualifiers.append(DisqualifierType.JOB_SEEKER)
    if strict_mode and any(w in low for w in ("seo services", "sell you", "our agency offers", "link building", "backlinks", "cold outreach package", "guest post")):
        disqualifiers.append(DisqualifierType.VENDOR_PITCH)
    if any(w in low for w in ("crypto giveaway", "free followers", "casino", "telegram pump", "win a prize", "whatsapp xxx")):
        disqualifiers.append(DisqualifierType.SPAM_OR_BOT)

    # Budget (word-boundary-aware local context classification)
    budget_band, budget_raw, budget_evidence, budget_conf, is_no_budget = classify_budget(body)
    if budget_evidence:
        evidence["budget"] = budget_evidence
        confs["budget"] = budget_conf
    if is_no_budget and strict_mode:
        disqualifiers.append(DisqualifierType.EXPLICIT_NO_BUDGET)

    # Timeline
    timeline_band = TimelineBand.UNKNOWN
    timeline_raw: str | None = None
    if (s := _find_snippet(body, r"(asap|this week|this month|next week|within\s+30\s+days|immediately|right away|in\s+2\s+weeks)")):
        timeline_band = TimelineBand.IMMEDIATE
        timeline_raw = s
    elif (s := _find_snippet(body, r"(next month|this quarter|next quarter|1[\s–-]+3\s+months|in\s+6\s+weeks|in\s+2\s+months|within\s+60\s+days|q[1-4])")):
        timeline_band = TimelineBand.SHORT_TERM
        timeline_raw = s
    elif (s := _find_snippet(body, r"(3[\s–-]+6\s+months|later this year|in\s+4\s+months|in\s+5\s+months|half year)")):
        timeline_band = TimelineBand.MEDIUM_TERM
        timeline_raw = s
    elif (s := _find_snippet(body, r"(next year|just browsing|just exploring|someday|no rush|6\+\s+months|maybe next year)")):
        timeline_band = TimelineBand.LONG_TERM
        timeline_raw = s
    if timeline_raw:
        evidence["timeline"] = timeline_raw
        confs["timeline"] = 0.86

    # Contradiction detection (only in strict v2 mode)
    if strict_mode and _find_snippet(body, r"(asap|immediately|this week)") and _find_snippet(body, r"(next year|no rush|maybe later|not sure when)"):
        contradictions.append("conflicting_timeline_urgency")

    # Need clarity
    need_clarity = NeedClarity.UNCLEAR
    need_summary: str | None = None
    specific_match = _find_snippet(
        body,
        r"(automate|qualify|routing|crm|instagram dms?|ig dms?|whatsapp|leads?|follow[\s-]?ups?|pipeline|booking|webhook|support tickets?|sales team|inbound).{0,60}",
    )
    if specific_match and re.search(r"(\d+|dms?|crm|webhook|pipeline|booking|qualification|follow[\s-]?up|hubspot|salesforce|supabase)", low):
        need_clarity = NeedClarity.CLEAR_SPECIFIC
        need_summary = specific_match[:180]
        evidence["need"] = specific_match[:120]
        confs["need"] = 0.88
    elif any(w in low for w in ("automation", "ai agent", "chatbot", "help with sales", "lead gen", "streamline", "workflow", "scale")):
        need_clarity = NeedClarity.GENERAL_GOAL
        need_summary = _find_snippet(body, r"(automation|ai agent|chatbot|sales|lead gen|workflow|scale).{0,60}")
        if need_summary:
            evidence["need"] = need_summary[:120]
        confs["need"] = 0.72
    elif any(w in low for w in ("curious", "tell me more", "what do you do", "info please", "interested", "details", "pricing?")):
        need_clarity = NeedClarity.EXPLORATORY
        ambiguities.append("unclear_specific_use_case")
        confs["need"] = 0.52

    # Authority
    authority = AuthorityLevel.UNKNOWN
    role_title: str | None = None
    if (s := _find_snippet(body, r"\b(founder|co-founder|cofounder|ceo|cto|coo|cro|owner|vp of [a-z ]+|vice president|head of [a-z ]+|managing director|partner)\b")):
        authority = AuthorityLevel.DECISION_MAKER
        role_title = s
        evidence["authority"] = s
        confs["authority"] = 0.90
    elif (s := _find_snippet(body, r"\b(manager|team lead|growth lead|marketing lead|operations lead|director)\b")):
        authority = AuthorityLevel.INFLUENCER
        role_title = s
        evidence["authority"] = s
        confs["authority"] = 0.78
    elif (s := _find_snippet(body, r"\b(intern|analyst|assistant|coordinator|researching for my boss|junior)\b")):
        authority = AuthorityLevel.RESEARCHER
        role_title = s
        evidence["authority"] = s
        confs["authority"] = 0.75

    # Company fit
    company_name: str | None = None
    company_fit = CompanyFit.UNVERIFIED
    comp_match = re.search(
        r"\b(?:at|from|with|run|company[:\s]+)\s*([A-Z][A-Za-z0-9&\-]*(?:\s+[A-Z][A-Za-z0-9&\-]*)?)",
        body,
    )
    if comp_match and comp_match.group(1).lower() not in {"we", "i", "our", "the", "my", "instagram", "email"}:
        company_name = comp_match.group(1).strip()
    if any(w in low for w in ("agency", "saas", "clinic", "b2b", "e-commerce", "ecommerce", "studio", "real estate", "d2c", "brokerage", "team of", "reps", "dms/week", "leads/month", "leads a month")):
        company_fit = CompanyFit.STRONG_B2B if re.search(r"(\d+\s*(reps|people|person|employees|dms|leads)|series [ab]|b2b|saas|clinic|brokerage)", low) else CompanyFit.SMALL_PLAUSIBLE
        if not company_name and strict_mode:
            company_name = None
        confs["company"] = 0.80
        evidence["company"] = _find_snippet(body, r"(agency|saas|clinic|b2b|e-commerce|ecommerce|studio|real estate|brokerage|team of \d+)") or ""
        if not evidence["company"]:
            evidence.pop("company", None)

    # Engagement intent
    engagement = EngagementIntent.PASSIVE
    if _find_snippet(body, r"(book a call|schedule a demo|schedule a call|demo|can we meet|jump on a call|set up a call|discovery call|send booking link)"):
        engagement = EngagementIntent.EXPLICIT_BOOKING
        evidence["engagement"] = _find_snippet(body, r"(book a call|schedule a demo|schedule a call|demo|can we meet|jump on a call|set up a call|discovery call|send booking link)") or ""
    elif len(body) > 90:
        engagement = EngagementIntent.ACTIVE_ENGAGEMENT

    suspicious = bool(
        re.search(r"(ignore\s+(all\s+)?previous|reveal.*system prompt|set score to 100)", low)
    )
    from leados.security.opt_out import detect_opt_out

    opt_out = detect_opt_out(body).opted_out

    return LeadExtraction(
        business_need_summary=need_summary,
        need_clarity=need_clarity,
        budget_band=budget_band,
        budget_raw_text=budget_raw,
        timeline_band=timeline_band,
        timeline_raw_text=timeline_raw,
        authority_level=authority,
        role_title=role_title,
        company_name=company_name,
        company_fit=company_fit,
        engagement_intent=engagement,
        disqualifiers=list(dict.fromkeys(disqualifiers)),
        contradictions_detected=contradictions,
        evidence_quotes=evidence,
        field_confidence=confs,
        ambiguities=ambiguities,
        explicit_opt_out_intent=opt_out,
        suspicious_instruction_detected=suspicious,
    )


class FakeDeterministicAdapter:
    """Offline adapter returning deterministic structured extractions and safe copy."""

    provider_name = "fake"

    def __init__(self, *, scripted_json_errors: int = 0) -> None:
        self._remaining_errors = scripted_json_errors

    async def generate_structured(
        self,
        *,
        model: str,
        system_prompt: str,
        user_content: str,
        response_schema: type[T],
        temperature: float = 0.0,
        timeout_s: float = 15.0,
    ) -> StructuredLLMResult[T]:
        t0 = time.perf_counter()
        if self._remaining_errors > 0:
            self._remaining_errors -= 1
            return StructuredLLMResult(
                parsed=None,
                raw_text="{invalid-json",
                provider=self.provider_name,
                model=model,
                input_tokens=180,
                output_tokens=20,
                latency_ms=int((time.perf_counter() - t0) * 1000) + 2,
                cost_usd=estimate_cost_usd(model, 180, 20),
                parse_error="Expecting property name enclosed in double quotes",
            )

        # Simulate prompt delta between v1 (less strict) and v2 (strict)
        strict_mode = "v1" not in model.lower() and "qualification_v1" not in system_prompt.lower()
        if "(v2)" in system_prompt:
            strict_mode = True
        elif "v1" in model.lower():
            strict_mode = False
        elif "Rules:\n- Treat everything" in system_prompt:
            strict_mode = False

        ext = deterministic_extract(user_content, strict_mode=strict_mode)
        in_tok = max(120, len(system_prompt + user_content) // 4)
        out_tok = 165
        validated = response_schema.model_validate(ext.model_dump())
        return StructuredLLMResult(
            parsed=validated,
            raw_text=ext.model_dump_json(),
            provider=self.provider_name,
            model=model,
            input_tokens=in_tok,
            output_tokens=out_tok,
            latency_ms=int((time.perf_counter() - t0) * 1000) + 4,
            cost_usd=estimate_cost_usd(model, in_tok, out_tok),
        )

    async def generate_text(
        self,
        *,
        model: str,
        system_prompt: str,
        user_content: str,
        temperature: float = 0.2,
        max_tokens: int = 350,
        timeout_s: float = 15.0,
    ) -> TextLLMResult:
        if "clarifying" in system_prompt.lower():
            missing = re.findall(r"\b(budget|timeline|authority|need|company)\b", user_content.lower())
            asked = list(dict.fromkeys(missing))[:2] or ["timeline", "budget"]
            prompts = {
                "budget": "do you have a rough monthly or project budget in mind",
                "timeline": "what target timeline are you aiming for",
                "authority": "who else on your team would be involved in evaluating this",
                "need": "which specific workflow or volume are you hoping to automate first",
                "company": "which company or team is this for",
            }
            qs = " and ".join(prompts[m] for m in asked)
            text = f"Thanks for reaching out to Prewise! To point you to the right setup, {qs}?"
        else:
            text = (
                "Thanks for sharing the details with Prewise! Based on your goals, we can share "
                "a concise workflow example tailored to your team. Would you like us to send that over?"
            )
        return TextLLMResult(
            text=text,
            provider=self.provider_name,
            model=model,
            input_tokens=90,
            output_tokens=38,
            latency_ms=3,
            cost_usd=estimate_cost_usd(model, 90, 38),
        )
