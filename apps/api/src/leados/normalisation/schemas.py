"""Canonical domain schemas shared across ingestion, orchestration, scoring, and API."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class Channel(StrEnum):
    INSTAGRAM = "instagram"
    WEB_FORM = "web_form"


class OutboundChannel(StrEnum):
    EMAIL = "email"
    INSTAGRAM = "instagram"


class LeadTier(StrEnum):
    HOT = "hot"
    WARM = "warm"
    COLD = "cold"
    UNSCORED = "unscored"


class LeadStatus(StrEnum):
    NEW = "new"
    QUALIFYING = "qualifying"
    AWAITING_CLARIFICATION = "awaiting_clarification"
    AWAITING_REVIEW = "awaiting_review"
    QUALIFIED_HOT = "qualified_hot"
    QUALIFIED_WARM = "qualified_warm"
    COLD_NURTURE = "cold_nurture"
    MEETING_PROPOSED = "meeting_proposed"
    MEETING_CONFIRMED = "meeting_confirmed"
    DISQUALIFIED = "disqualified"
    OPTED_OUT = "opted_out"
    ARCHIVED = "archived"


class RouteAction(StrEnum):
    AUTO_CLARIFY = "auto_clarify"
    AUTO_FOLLOWUP_WARM = "auto_followup_warm"
    HOT_MEETING_WORKFLOW = "hot_meeting_workflow"
    COLD_NURTURE = "cold_nurture"
    HUMAN_REVIEW = "human_review"
    OPT_OUT_BLOCKED = "opt_out_blocked"
    DISQUALIFIED_ARCHIVE = "disqualified_archive"


class NeedClarity(StrEnum):
    CLEAR_SPECIFIC = "clear_specific"
    GENERAL_GOAL = "general_goal"
    EXPLORATORY = "exploratory"
    UNCLEAR = "unclear"


class BudgetBand(StrEnum):
    ENTERPRISE = "enterprise"          # >= 10k/mo or >= 50k project
    MID_MARKET = "mid_market"          # 3k-10k/mo or 15k-50k project
    CONSTRAINED = "constrained"        # < 3k/mo or tight/negotiable
    NO_BUDGET = "no_budget"            # explicit zero / free only
    UNKNOWN = "unknown"


class TimelineBand(StrEnum):
    IMMEDIATE = "immediate"            # <= 30 days / ASAP / this month
    SHORT_TERM = "short_term"          # 1-3 months / this quarter
    MEDIUM_TERM = "medium_term"        # 3-6 months
    LONG_TERM = "long_term"            # > 6 months / just browsing
    UNKNOWN = "unknown"


class AuthorityLevel(StrEnum):
    DECISION_MAKER = "decision_maker"  # Founder, CEO, CTO, VP, Head, Owner
    INFLUENCER = "influencer"          # Manager, Team Lead, Director-level influencer
    RESEARCHER = "researcher"          # IC, Analyst, Assistant, Intern
    UNKNOWN = "unknown"


class CompanyFit(StrEnum):
    STRONG_B2B = "strong_b2b"          # Valid B2B company + clear workflow/volume fit
    SMALL_PLAUSIBLE = "small_plausible"
    UNVERIFIED = "unverified"


class EngagementIntent(StrEnum):
    EXPLICIT_BOOKING = "explicit_booking"  # Asked for demo/call/pricing
    ACTIVE_ENGAGEMENT = "active_engagement"
    PASSIVE = "passive"


class DisqualifierType(StrEnum):
    SPAM_OR_BOT = "spam_or_bot"
    JOB_SEEKER = "job_seeker"
    STUDENT_PROJECT = "student_project"
    VENDOR_PITCH = "vendor_pitch"
    EXPLICIT_NO_BUDGET = "explicit_no_budget"


class IdentityKey(BaseModel):
    model_config = ConfigDict(extra="forbid")
    identity_type: str
    identity_value: str
    channel: Channel


class NormalisedEvent(BaseModel):
    """Canonical representation of any inbound Instagram webhook or website form."""

    model_config = ConfigDict(extra="forbid")

    channel: Channel
    provider_event_id: str | None = None
    idempotency_key: str
    payload_hash: str
    full_name: str | None = None
    email: str | None = None
    phone: str | None = None
    company_name: str | None = None
    instagram_id: str | None = None
    message_text: str = ""
    raw_payload: dict[str, Any] = Field(default_factory=dict)
    identities: list[IdentityKey] = Field(default_factory=list)
    received_at: datetime | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class LeadExtraction(BaseModel):
    """Strict structured output contract for the Qualification & Extraction Agent.

    IMPORTANT: Contains zero score, tier, routing, or permission fields.
    Those are computed strictly by deterministic Python engines.
    """

    model_config = ConfigDict(extra="forbid")

    business_need_summary: str | None = Field(default=None, max_length=400)
    need_clarity: NeedClarity = NeedClarity.UNCLEAR
    budget_band: BudgetBand = BudgetBand.UNKNOWN
    budget_raw_text: str | None = Field(default=None, max_length=200)
    timeline_band: TimelineBand = TimelineBand.UNKNOWN
    timeline_raw_text: str | None = Field(default=None, max_length=200)
    authority_level: AuthorityLevel = AuthorityLevel.UNKNOWN
    role_title: str | None = Field(default=None, max_length=120)
    company_name: str | None = Field(default=None, max_length=160)
    company_fit: CompanyFit = CompanyFit.UNVERIFIED
    engagement_intent: EngagementIntent = EngagementIntent.PASSIVE
    team_or_volume_hint: str | None = Field(default=None, max_length=160)
    disqualifiers: list[DisqualifierType] = Field(default_factory=list, max_length=5)
    contradictions_detected: list[str] = Field(default_factory=list, max_length=5)
    evidence_quotes: dict[str, str] = Field(default_factory=dict)
    field_confidence: dict[str, float] = Field(default_factory=dict)
    ambiguities: list[str] = Field(default_factory=list, max_length=6)
    explicit_opt_out_intent: bool = False
    suspicious_instruction_detected: bool = False


class WebsiteFormSubmission(BaseModel):
    """Inbound payload schema for POST /api/v1/forms/submit."""

    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(..., min_length=1, max_length=140)
    email: str = Field(..., min_length=5, max_length=200)
    phone: str | None = Field(default=None, max_length=40)
    company_name: str | None = Field(default=None, max_length=160)
    role_title: str | None = Field(default=None, max_length=120)
    budget_hint: str | None = Field(default=None, max_length=120)
    timeline_hint: str | None = Field(default=None, max_length=120)
    message: str = Field(..., min_length=2, max_length=4000)
    source_url: str | None = Field(default=None, max_length=500)
    submission_id: str | None = Field(default=None, max_length=160)
    honeypot: str | None = Field(default=None, max_length=200)
