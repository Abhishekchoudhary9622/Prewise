"""LangGraph state contract separating untrusted input, extraction, and deterministic control."""

from __future__ import annotations

from typing import Any, Literal, TypedDict


class LeadOSState(TypedDict, total=False):
    # Correlation & immutable context
    correlation_id: str
    inbound_event_id: str
    lead_id: str
    thread_id: str
    channel: Literal["instagram", "web_form"]
    canonical_lead: dict[str, Any]
    conversation_history: list[dict[str, Any]]
    latest_message_text: str
    lead_version: int

    # Deterministic guardrail signals
    is_opted_out: bool
    opt_out_detected_now: bool
    opt_out_reason: str | None
    injection_risk_score: float
    injection_flags: list[str]
    wrapped_message_text: str
    clarification_turn_count: int

    # Probabilistic extraction (LLM data plane — zero permissions)
    prompt_version: str
    prompt_hash: str
    model_provider: str
    model_name: str
    extraction_attempts: int
    max_repair_attempts: int
    extracted: dict[str, Any] | None
    evidence_quotes: dict[str, str]
    evidence_grounding_ratio: float
    ungrounded_fields: list[str]
    extraction_error: str | None

    # Deterministic scoring & routing outputs
    rubric_version: str
    total_score: int | None
    tier: str | None
    confidence: float | None
    factor_breakdown: list[dict[str, Any]]
    confidence_breakdown: dict[str, Any]
    missing_fields: list[str]
    disqualifiers: list[str]
    score_explanation: str
    rule_version: str
    route: str | None
    allowed_actions: list[str]
    requires_human_review: bool
    blocked_by_opt_out: bool
    review_task_type: str | None
    review_priority: str
    routing_reasons: list[str]

    # Outbound draft & policy check
    draft_message: str | None
    draft_job_type: str | None
    policy_check_passed: bool
    policy_violations: list[str]
    proposed_meeting_slots: list[dict[str, str]]
    handoff_brief: str | None

    # Terminal / persisted refs
    qualification_run_id: str | None
    lead_score_id: str | None
    routing_decision_id: str | None
    review_task_id: str | None
    meeting_id: str | None
    followup_job_id: str | None
    final_status: str

    # Telemetry ledger
    total_input_tokens: int
    total_output_tokens: int
    total_latency_ms: int
    total_cost_usd: float
