"""LangGraph StateGraph orchestration for Prewise LeadOS.

Enforces strict separation:
- Deterministic Python nodes handle opt-out, injection scan, evidence grounding,
  scoring, confidence, routing, policy checks, and DB persistence.
- LLM nodes handle structured extraction and constrained outbound drafting only,
  with zero DB connections or tool bindings.
"""

from __future__ import annotations

import hashlib
import time
from datetime import UTC, datetime, timedelta
from typing import Any

from langgraph.graph import END, StateGraph

from leados.db.store import LeadOSStore
from leados.llm.base import LLMProvider
from leados.llm.registry import load_prompt
from leados.normalisation.schemas import LeadExtraction, LeadStatus, RouteAction
from leados.observability.logging import get_logger
from leados.orchestration.state import LeadOSState
from leados.qualification.evidence import verify_evidence_grounding
from leados.routing.rules import evaluate_routing
from leados.routing.transitions import can_transition
from leados.scoring.engine import score_lead
from leados.security.escalation import detect_escalation
from leados.security.injection import scan_prompt_injection
from leados.security.opt_out import detect_opt_out
from leados.security.outbound_policy import validate_outbound_message

logger = get_logger("leados.orchestration")


def _generate_candidate_slots(count: int = 3) -> list[dict[str, str]]:
    """Deterministic business-hour slot proposals for qualified Hot leads."""
    base = datetime.now(UTC).replace(minute=0, second=0, microsecond=0) + timedelta(days=1)
    slots: list[dict[str, str]] = []
    hour_offsets = [10, 14, 16]
    cursor = base
    while len(slots) < count:
        if cursor.weekday() < 5:  # Mon-Fri
            hr = hour_offsets[len(slots) % len(hour_offsets)]
            start = cursor.replace(hour=hr)
            end = start + timedelta(minutes=30)
            slots.append({"start": start.isoformat(), "end": end.isoformat(), "timezone": "UTC"})
        cursor += timedelta(days=1)
    return slots


def _followup_idempotency_key(lead_id: str, routing_decision_id: str, job_type: str) -> str:
    raw = f"{lead_id}:{routing_decision_id}:{job_type}"
    return f"fu:{hashlib.sha256(raw.encode('utf-8')).hexdigest()[:24]}"


def _build_handoff_brief(state: LeadOSState) -> str:
    lead = state.get("canonical_lead") or {}
    ext = state.get("extracted") or {}
    name = lead.get("full_name") or "Inbound Lead"
    company = ext.get("company_name") or lead.get("company_name") or "Unknown company"
    return (
        f"Hot Lead Brief — {name} ({company})\n"
        f"Score: {state.get('total_score')}/100 | Confidence: {round((state.get('confidence') or 0) * 100)}%\n"
        f"Need: {ext.get('business_need_summary') or 'See thread'}\n"
        f"Budget: {ext.get('budget_raw_text') or ext.get('budget_band')}\n"
        f"Timeline: {ext.get('timeline_raw_text') or ext.get('timeline_band')}\n"
        f"Authority: {ext.get('role_title') or ext.get('authority_level')}"
    )


def _target_status_for_route(route: str | None) -> LeadStatus:
    mapping = {
        RouteAction.OPT_OUT_BLOCKED.value: LeadStatus.OPTED_OUT,
        RouteAction.HUMAN_REVIEW.value: LeadStatus.AWAITING_REVIEW,
        RouteAction.DISQUALIFIED_ARCHIVE.value: LeadStatus.DISQUALIFIED,
        RouteAction.HOT_MEETING_WORKFLOW.value: LeadStatus.MEETING_PROPOSED,
        RouteAction.AUTO_CLARIFY.value: LeadStatus.AWAITING_CLARIFICATION,
        RouteAction.AUTO_FOLLOWUP_WARM.value: LeadStatus.QUALIFIED_WARM,
        RouteAction.COLD_NURTURE.value: LeadStatus.COLD_NURTURE,
    }
    return mapping.get(route or "", LeadStatus.QUALIFYING)


def build_leados_graph(
    *,
    store: LeadOSStore | None,
    llm_provider: LLMProvider,
    model_name: str,
    prompt_version: str = "qualification_v2",
    rubric_version: str = "rubric_v1",
    max_repair_attempts: int = 2,
    persist: bool = True,
) -> Any:
    """Compile the LeadOS LangGraph StateGraph.

    When `persist=False` (used by offline Evaluation harness), the graph executes
    the exact same deterministic/LLM pipeline without mutating CRM state.
    """
    qual_prompt = load_prompt(prompt_version)
    clarifier_prompt = load_prompt("clarifier_v1")
    followup_prompt = load_prompt("followup_v1")

    async def node_check_opt_out(state: LeadOSState) -> dict[str, Any]:
        already = bool(state.get("is_opted_out"))
        det = detect_opt_out(state.get("latest_message_text", ""))
        opted = already or det.opted_out
        return {
            "is_opted_out": opted,
            "opt_out_detected_now": (not already and det.opted_out),
            "opt_out_reason": det.matched_rule if det.opted_out else state.get("opt_out_reason"),
            "prompt_version": qual_prompt.version,
            "prompt_hash": qual_prompt.sha256_hash,
            "model_provider": llm_provider.provider_name,
            "model_name": model_name,
            "rubric_version": rubric_version,
            "max_repair_attempts": max_repair_attempts,
            "extraction_attempts": state.get("extraction_attempts", 0),
            "total_input_tokens": state.get("total_input_tokens", 0),
            "total_output_tokens": state.get("total_output_tokens", 0),
            "total_latency_ms": state.get("total_latency_ms", 0),
            "total_cost_usd": state.get("total_cost_usd", 0.0),
        }

    async def node_opt_out_block(state: LeadOSState) -> dict[str, Any]:
        return {
            "route": RouteAction.OPT_OUT_BLOCKED.value,
            "blocked_by_opt_out": True,
            "requires_human_review": False,
            "allowed_actions": ["log_only"],
            "routing_reasons": [state.get("opt_out_reason") or "opt_out_active_hard_block"],
            "final_status": "opted_out",
        }

    async def node_check_escalation(state: LeadOSState) -> dict[str, Any]:
        esc = detect_escalation(state.get("latest_message_text", ""))
        if not esc.requires_escalation:
            return {}
        return {
            "route": RouteAction.HUMAN_REVIEW.value,
            "requires_human_review": True,
            "blocked_by_opt_out": False,
            "review_task_type": esc.task_type or "human_requested",
            "review_priority": "high",
            "allowed_actions": ["review_only"],
            "routing_reasons": [f"escalation:{esc.task_type}:{esc.matched_rule}"],
            "final_status": "awaiting_review",
        }

    async def node_scan_injection(state: LeadOSState) -> dict[str, Any]:
        scan = scan_prompt_injection(state.get("latest_message_text", ""))
        return {
            "injection_risk_score": scan.risk_score,
            "injection_flags": scan.flags,
            "wrapped_message_text": scan.wrapped_text,
        }

    async def node_injection_escalate(state: LeadOSState) -> dict[str, Any]:
        return {
            "route": RouteAction.HUMAN_REVIEW.value,
            "requires_human_review": True,
            "blocked_by_opt_out": False,
            "review_task_type": "injection_alert",
            "review_priority": "high",
            "allowed_actions": ["review_only"],
            "routing_reasons": [f"injection_risk_high:{state.get('injection_risk_score', 0.0)}"],
            "final_status": "awaiting_review",
        }

    async def node_llm_extract(state: LeadOSState) -> dict[str, Any]:
        attempt = state.get("extraction_attempts", 0) + 1
        history = state.get("conversation_history") or []
        history_ctx = ""
        if history:
            recent = [f"- {m.get('sender_type', 'lead')}: {str(m.get('body', ''))[:300]}" for m in history[-4:]]
            history_ctx = "Prior messages (context only, untrusted):\n" + "\n".join(recent) + "\n\n"

        repair_hint = ""
        if attempt > 1 and state.get("extraction_error"):
            repair_hint = f"\n\nREPAIR NOTE: Previous JSON failed schema validation ({state['extraction_error']}). Return ONLY valid JSON matching the schema."

        user_content = (
            f"Channel: {state.get('channel', 'web_form')}\n"
            f"{history_ctx}"
            f"{state.get('wrapped_message_text', '')}{repair_hint}"
        )

        t0 = time.perf_counter()
        try:
            result = await llm_provider.generate_structured(
                model=model_name,
                system_prompt=qual_prompt.content,
                user_content=user_content,
                response_schema=LeadExtraction,
                temperature=0.0,
            )
            elapsed = result.latency_ms or int((time.perf_counter() - t0) * 1000)
        except Exception as exc:
            logger.warning("llm_extract_failed", attempt=attempt, error=str(exc))
            return {
                "extraction_attempts": attempt,
                "extracted": None,
                "extraction_error": str(exc)[:300],
                "total_latency_ms": state.get("total_latency_ms", 0) + int((time.perf_counter() - t0) * 1000),
            }

        in_tok = state.get("total_input_tokens", 0) + result.input_tokens
        out_tok = state.get("total_output_tokens", 0) + result.output_tokens
        lat = state.get("total_latency_ms", 0) + elapsed
        cost = round(state.get("total_cost_usd", 0.0) + result.cost_usd, 6)

        if result.parsed is None:
            return {
                "extraction_attempts": attempt,
                "extracted": None,
                "extraction_error": result.parse_error or "schema_parse_failed",
                "total_input_tokens": in_tok,
                "total_output_tokens": out_tok,
                "total_latency_ms": lat,
                "total_cost_usd": cost,
            }

        ext = result.parsed
        # Build combined source text for grounding check
        combined_source = "\n".join(
            [state.get("latest_message_text", "")]
            + [str(m.get("body", "")) for m in history[-4:]]
        )
        grounding = verify_evidence_grounding(ext.evidence_quotes, combined_source)
        # Check if LLM flagged explicit opt-out we didn't catch via keyword
        if ext.explicit_opt_out_intent:
            return {
                "extraction_attempts": attempt,
                "extracted": ext.model_dump(mode="json"),
                "evidence_quotes": grounding.verified_quotes,
                "evidence_grounding_ratio": grounding.grounding_ratio,
                "ungrounded_fields": grounding.ungrounded_fields,
                "extraction_error": None,
                "is_opted_out": True,
                "opt_out_detected_now": True,
                "opt_out_reason": "llm_detected_explicit_opt_out",
                "total_input_tokens": in_tok,
                "total_output_tokens": out_tok,
                "total_latency_ms": lat,
                "total_cost_usd": cost,
            }

        return {
            "extraction_attempts": attempt,
            "extracted": ext.model_dump(mode="json"),
            "evidence_quotes": grounding.verified_quotes,
            "evidence_grounding_ratio": grounding.grounding_ratio,
            "ungrounded_fields": grounding.ungrounded_fields,
            "extraction_error": None,
            "total_input_tokens": in_tok,
            "total_output_tokens": out_tok,
            "total_latency_ms": lat,
            "total_cost_usd": cost,
        }

    async def node_score_and_route(state: LeadOSState) -> dict[str, Any]:
        raw_ext = state.get("extracted")
        extraction = LeadExtraction.model_validate(raw_ext) if raw_ext else None
        inj_risk = float(state.get("injection_risk_score", 0.0))
        if extraction and extraction.suspicious_instruction_detected:
            inj_risk = max(inj_risk, 0.55)

        if state.get("is_opted_out"):
            routing = evaluate_routing(
                is_opted_out=True,
                injection_risk_score=inj_risk,
                scoring=None,
                extraction=extraction,
                clarification_turn_count=int(state.get("clarification_turn_count", 0)),
                rubric_version=rubric_version,
            )
            return {
                "route": routing.route.value,
                "allowed_actions": routing.allowed_actions,
                "requires_human_review": False,
                "blocked_by_opt_out": True,
                "routing_reasons": routing.reasons,
                "final_status": "opted_out",
            }

        if extraction is None:
            routing = evaluate_routing(
                is_opted_out=False,
                injection_risk_score=inj_risk,
                scoring=None,
                extraction=None,
                clarification_turn_count=int(state.get("clarification_turn_count", 0)),
                rubric_version=rubric_version,
            )
            return {
                "injection_risk_score": inj_risk,
                "route": routing.route.value,
                "allowed_actions": routing.allowed_actions,
                "requires_human_review": True,
                "blocked_by_opt_out": False,
                "review_task_type": routing.review_task_type,
                "review_priority": routing.review_priority,
                "routing_reasons": routing.reasons,
                "final_status": "awaiting_review",
            }

        repairs_used = max(0, int(state.get("extraction_attempts", 1)) - 1)
        scoring = score_lead(
            extraction,
            rubric_version=rubric_version,
            grounding_ratio=float(state.get("evidence_grounding_ratio", 0.0)),
            verified_quotes=state.get("evidence_quotes") or {},
            injection_risk_score=inj_risk,
            repair_attempts_used=repairs_used,
        )
        routing = evaluate_routing(
            is_opted_out=False,
            injection_risk_score=inj_risk,
            scoring=scoring,
            extraction=extraction,
            clarification_turn_count=int(state.get("clarification_turn_count", 0)),
            rubric_version=rubric_version,
        )

        return {
            "injection_risk_score": inj_risk,
            "total_score": scoring.total_score,
            "tier": scoring.tier.value,
            "confidence": scoring.confidence,
            "factor_breakdown": scoring.factor_breakdown,
            "confidence_breakdown": scoring.confidence_breakdown,
            "missing_fields": scoring.missing_fields,
            "disqualifiers": scoring.disqualifiers,
            "score_explanation": scoring.explanation,
            "rule_version": routing.rule_version,
            "route": routing.route.value,
            "allowed_actions": routing.allowed_actions,
            "requires_human_review": routing.requires_human_review,
            "blocked_by_opt_out": routing.blocked_by_opt_out,
            "review_task_type": routing.review_task_type,
            "review_priority": routing.review_priority,
            "routing_reasons": routing.reasons,
        }

    async def node_draft_clarification(state: LeadOSState) -> dict[str, Any]:
        missing = state.get("missing_fields") or ["budget", "timeline"]
        if not persist:
            return {
                "draft_message": f"Clarify missing: {', '.join(missing[:2])}",
                "draft_job_type": "clarifying_question",
                "policy_check_passed": True,
                "policy_violations": [],
            }
        user_content = f"Channel: {state.get('channel')}\nMissing fields to ask about (max 2): {', '.join(missing[:2])}"
        res = await llm_provider.generate_text(
            model=model_name,
            system_prompt=clarifier_prompt.content,
            user_content=user_content,
        )
        pol = validate_outbound_message(res.text, is_opted_out=bool(state.get("is_opted_out")), allow_booking_link=False)
        return {
            "draft_message": res.text,
            "draft_job_type": "clarifying_question",
            "policy_check_passed": pol.passed,
            "policy_violations": pol.violations,
            "total_input_tokens": state.get("total_input_tokens", 0) + res.input_tokens,
            "total_output_tokens": state.get("total_output_tokens", 0) + res.output_tokens,
            "total_cost_usd": round(state.get("total_cost_usd", 0.0) + res.cost_usd, 6),
        }

    async def node_draft_warm_followup(state: LeadOSState) -> dict[str, Any]:
        ext = state.get("extracted") or {}
        if not persist:
            return {
                "draft_message": "Warm follow-up draft ready",
                "draft_job_type": "warm_followup",
                "policy_check_passed": True,
                "policy_violations": [],
            }
        user_content = f"Verified context: need={ext.get('business_need_summary')}, timeline={ext.get('timeline_band')}, channel={state.get('channel')}"
        res = await llm_provider.generate_text(
            model=model_name,
            system_prompt=followup_prompt.content,
            user_content=user_content,
        )
        pol = validate_outbound_message(res.text, is_opted_out=bool(state.get("is_opted_out")), allow_booking_link=False)
        return {
            "draft_message": res.text,
            "draft_job_type": "warm_followup",
            "policy_check_passed": pol.passed,
            "policy_violations": pol.violations,
            "total_input_tokens": state.get("total_input_tokens", 0) + res.input_tokens,
            "total_output_tokens": state.get("total_output_tokens", 0) + res.output_tokens,
            "total_cost_usd": round(state.get("total_cost_usd", 0.0) + res.cost_usd, 6),
        }

    async def node_prepare_hot_meeting(state: LeadOSState) -> dict[str, Any]:
        slots = _generate_candidate_slots(3)
        brief = _build_handoff_brief(state)
        booking_msg = (
            "Thanks for sharing your goals with Prewise! Based on your requirements and timeline, "
            "we'd love to schedule a 30-minute discovery call. We've reserved a few upcoming slots "
            "and our team will confirm the best option: https://cal.com/prewise-leados/discovery"
        )
        pol = validate_outbound_message(
            booking_msg, is_opted_out=bool(state.get("is_opted_out")), allow_booking_link=True
        )
        return {
            "proposed_meeting_slots": slots,
            "handoff_brief": brief,
            "draft_message": booking_msg,
            "draft_job_type": "hot_booking_link",
            "policy_check_passed": pol.passed,
            "policy_violations": pol.violations,
        }

    async def node_policy_fallback_to_review(state: LeadOSState) -> dict[str, Any]:
        return {
            "route": RouteAction.HUMAN_REVIEW.value,
            "requires_human_review": True,
            "review_task_type": "policy_violation",
            "review_priority": "high",
            "routing_reasons": list(state.get("routing_reasons") or []) + [
                f"outbound_policy_failed:{','.join(state.get('policy_violations') or [])}"
            ],
        }

    async def node_persist(state: LeadOSState) -> dict[str, Any]:
        if not persist or store is None:
            return {"final_status": "awaiting_review" if state.get("requires_human_review") else "completed"}

        lead_id = state["lead_id"]
        cid = state["correlation_id"]
        now_iso = datetime.now(UTC).isoformat()

        # 1. Opt-out persistence & cancel pending outbox jobs
        if state.get("opt_out_detected_now"):
            store.record_opt_out(
                lead_id=lead_id,
                channel="all",
                source="inbound_keyword",
                evidence_text=state.get("latest_message_text", "")[:240],
                actor_id="system:opt_out_guard",
            )
            store.cancel_pending_followups(lead_id, reason_status="blocked_opt_out")
            store.append_audit_log(
                lead_id=lead_id,
                actor_type="system",
                actor_id="opt_out_guard",
                action="lead.opted_out",
                entity_type="lead",
                entity_id=lead_id,
                correlation_id=cid,
                after_state={"opt_out": True, "reason": state.get("opt_out_reason")},
            )

        # 2. Save qualification run
        run_status = "awaiting_review" if state.get("requires_human_review") else "completed"
        qual_run = store.save_qualification_run(
            {
                "lead_id": lead_id,
                "trigger_event_id": state.get("inbound_event_id"),
                "status": run_status,
                "thread_id": state["thread_id"],
                "prompt_version": state.get("prompt_version", prompt_version),
                "prompt_hash": state.get("prompt_hash", qual_prompt.sha256_hash),
                "model_provider": state.get("model_provider", llm_provider.provider_name),
                "model_name": state.get("model_name", model_name),
                "extracted_fields": state.get("extracted") or {},
                "missing_fields": state.get("missing_fields") or [],
                "evidence_quotes": state.get("evidence_quotes") or {},
                "evidence_grounding_ratio": state.get("evidence_grounding_ratio"),
                "injection_risk_score": state.get("injection_risk_score", 0.0),
                "injection_flags": state.get("injection_flags") or [],
                "latency_ms": state.get("total_latency_ms", 0),
                "input_tokens": state.get("total_input_tokens", 0),
                "output_tokens": state.get("total_output_tokens", 0),
                "estimated_cost_usd": state.get("total_cost_usd", 0.0),
                "error_message": state.get("extraction_error"),
                "completed_at": now_iso if run_status == "completed" else None,
            }
        )

        # 3. Save deterministic score (when scored)
        score_rec = None
        if state.get("total_score") is not None and state.get("tier") is not None:
            score_rec = store.save_lead_score(
                {
                    "lead_id": lead_id,
                    "qualification_run_id": qual_run["id"],
                    "rubric_version": state.get("rubric_version", rubric_version),
                    "total_score": state["total_score"],
                    "tier": state["tier"],
                    "confidence": state.get("confidence", 0.0),
                    "factor_breakdown": state.get("factor_breakdown") or [],
                    "confidence_breakdown": state.get("confidence_breakdown") or {},
                    "disqualifiers": state.get("disqualifiers") or [],
                    "explanation": state.get("score_explanation", ""),
                }
            )

        # 4. Save routing decision
        route_rec = store.save_routing_decision(
            {
                "lead_id": lead_id,
                "lead_score_id": score_rec["id"] if score_rec else None,
                "rule_version": state.get("rule_version", "routing_rules_v1"),
                "route": state.get("route") or RouteAction.HUMAN_REVIEW.value,
                "reasons": state.get("routing_reasons") or [],
                "allowed_actions": state.get("allowed_actions") or [],
                "requires_human_review": bool(state.get("requires_human_review")),
                "blocked_by_opt_out": bool(state.get("blocked_by_opt_out")),
            }
        )

        # 5. Update canonical lead row (guarded transition + optimistic lock)
        current_lead = store.get_lead(lead_id)
        if current_lead and not current_lead["opt_out"]:
            cur_status = LeadStatus(current_lead["status"])
            target = _target_status_for_route(state.get("route"))
            updates: dict[str, Any] = {}
            if can_transition(cur_status, target):
                updates["status"] = target.value
            elif cur_status == LeadStatus.NEW and can_transition(LeadStatus.QUALIFYING, target):
                # Enforce the NEW -> QUALIFYING -> <outcome> state machine hop deterministically
                updates["status"] = target.value
            if state.get("tier"):
                updates["current_tier"] = state["tier"]
            if state.get("total_score") is not None:
                updates["current_score"] = state["total_score"]
            if state.get("confidence") is not None:
                updates["current_confidence"] = state["confidence"]
            ext = state.get("extracted") or {}
            if not current_lead.get("company_name") and ext.get("company_name"):
                updates["company_name"] = ext["company_name"]
            if state.get("route") == RouteAction.AUTO_CLARIFY.value:
                updates["clarification_turns"] = int(current_lead.get("clarification_turns", 0)) + 1
            if updates:
                store.update_lead_state(
                    lead_id,
                    expected_version=current_lead["version"],
                    updates=updates,
                )

        # 6. Branch side effects: Review task / Meeting proposal / Outbox job
        review_task_id = None
        meeting_id = None
        followup_job_id = None

        if state.get("requires_human_review"):
            task = store.create_review_task(
                {
                    "lead_id": lead_id,
                    "qualification_run_id": qual_run["id"],
                    "task_type": state.get("review_task_type") or "low_confidence",
                    "priority": state.get("review_priority") or "normal",
                    "proposed_payload": {
                        "route": state.get("route"),
                        "tier": state.get("tier"),
                        "score": state.get("total_score"),
                        "confidence": state.get("confidence"),
                        "draft_message": state.get("draft_message"),
                        "draft_job_type": state.get("draft_job_type"),
                        "reasons": state.get("routing_reasons") or [],
                        "injection_flags": state.get("injection_flags") or [],
                        "policy_violations": state.get("policy_violations") or [],
                    },
                }
            )
            review_task_id = task["id"]
            # Durable checkpoint for HITL resume
            store.save_checkpoint(
                thread_id=state["thread_id"],
                state_payload={**state, "qualification_run_id": qual_run["id"], "review_task_id": review_task_id},
                status="awaiting_review",
            )
        elif not state.get("blocked_by_opt_out"):
            route_val = state.get("route")
            if route_val == RouteAction.HOT_MEETING_WORKFLOW.value and state.get("proposed_meeting_slots"):
                meeting = store.create_meeting(
                    {
                        "lead_id": lead_id,
                        "qualification_run_id": qual_run["id"],
                        "status": "proposed",
                        "proposed_slots": state["proposed_meeting_slots"],
                        "timezone": "UTC",
                        "calendar_provider": "mock",
                        "handoff_brief": state.get("handoff_brief"),
                    }
                )
                meeting_id = meeting["id"]

            if state.get("draft_message") and state.get("draft_job_type") and state.get("policy_check_passed", False):
                lead_rec = store.get_lead(lead_id) or {}
                out_channel = "email" if (lead_rec.get("primary_email") and state.get("channel") == "web_form") else "instagram"
                job_idemp = _followup_idempotency_key(lead_id, route_rec["id"], state["draft_job_type"])
                job, _ = store.enqueue_followup_job(
                    {
                        "lead_id": lead_id,
                        "routing_decision_id": route_rec["id"],
                        "idempotency_key": job_idemp,
                        "channel": out_channel,
                        "job_type": state["draft_job_type"],
                        "payload": {
                            "body": state["draft_message"],
                            "recipient_email": lead_rec.get("primary_email"),
                            "meeting_id": meeting_id,
                            "prompt_version": state.get("prompt_version"),
                        },
                    }
                )
                followup_job_id = job["id"]

        # 7. Append-only audit log
        store.append_audit_log(
            lead_id=lead_id,
            actor_type="agent",
            actor_id=f"{state.get('model_provider')}:{state.get('model_name')}",
            action="lead.qualified",
            entity_type="qualification_run",
            entity_id=qual_run["id"],
            correlation_id=cid,
            after_state={
                "tier": state.get("tier"),
                "score": state.get("total_score"),
                "confidence": state.get("confidence"),
                "route": state.get("route"),
                "requires_human_review": bool(state.get("requires_human_review")),
                "prompt_version": state.get("prompt_version"),
                "prompt_hash": state.get("prompt_hash"),
            },
            metadata={
                "latency_ms": state.get("total_latency_ms", 0),
                "cost_usd": state.get("total_cost_usd", 0.0),
                "review_task_id": review_task_id,
                "meeting_id": meeting_id,
                "followup_job_id": followup_job_id,
            },
        )

        # 8. Mark inbound event completed
        if state.get("inbound_event_id"):
            store.update_event_status(
                state["inbound_event_id"],
                lead_id=lead_id,
                status="completed",
                increment_attempt=True,
            )

        final_status = (
            "opted_out"
            if state.get("blocked_by_opt_out")
            else ("awaiting_review" if state.get("requires_human_review") else "completed")
        )
        return {
            "qualification_run_id": qual_run["id"],
            "lead_score_id": score_rec["id"] if score_rec else None,
            "routing_decision_id": route_rec["id"],
            "review_task_id": review_task_id,
            "meeting_id": meeting_id,
            "followup_job_id": followup_job_id,
            "final_status": final_status,
        }

    # --- Conditional routing edges (100% deterministic Python) ---
    def edge_after_opt_out(state: LeadOSState) -> str:
        return "opt_out_block" if state.get("is_opted_out") else "check_escalation"

    def edge_after_escalation(state: LeadOSState) -> str:
        return "persist" if state.get("requires_human_review") else "scan_injection"

    def edge_after_injection(state: LeadOSState) -> str:
        return "injection_escalate" if float(state.get("injection_risk_score", 0.0)) >= 0.85 else "llm_extract"

    def edge_after_extract(state: LeadOSState) -> str:
        if state.get("is_opted_out"):
            return "score_and_route"
        if state.get("extracted") is not None:
            return "score_and_route"
        if int(state.get("extraction_attempts", 0)) < int(state.get("max_repair_attempts", 2)):
            return "llm_extract"
        return "score_and_route"

    def edge_after_route(state: LeadOSState) -> str:
        route = state.get("route")
        if route == RouteAction.AUTO_CLARIFY.value:
            return "draft_clarification"
        if route == RouteAction.AUTO_FOLLOWUP_WARM.value:
            return "draft_warm_followup"
        if route == RouteAction.HOT_MEETING_WORKFLOW.value:
            return "prepare_hot_meeting"
        return "persist"

    def edge_after_policy(state: LeadOSState) -> str:
        if state.get("policy_check_passed", True):
            return "persist"
        return "policy_fallback"

    # Assemble StateGraph
    builder = StateGraph(LeadOSState)
    builder.add_node("check_opt_out", node_check_opt_out)
    builder.add_node("opt_out_block", node_opt_out_block)
    builder.add_node("check_escalation", node_check_escalation)
    builder.add_node("scan_injection", node_scan_injection)
    builder.add_node("injection_escalate", node_injection_escalate)
    builder.add_node("llm_extract", node_llm_extract)
    builder.add_node("score_and_route", node_score_and_route)
    builder.add_node("draft_clarification", node_draft_clarification)
    builder.add_node("draft_warm_followup", node_draft_warm_followup)
    builder.add_node("prepare_hot_meeting", node_prepare_hot_meeting)
    builder.add_node("policy_fallback", node_policy_fallback_to_review)
    builder.add_node("persist", node_persist)

    builder.set_entry_point("check_opt_out")
    builder.add_conditional_edges(
        "check_opt_out",
        edge_after_opt_out,
        {"opt_out_block": "opt_out_block", "check_escalation": "check_escalation"},
    )
    builder.add_edge("opt_out_block", "persist")
    builder.add_conditional_edges(
        "check_escalation",
        edge_after_escalation,
        {"persist": "persist", "scan_injection": "scan_injection"},
    )
    builder.add_conditional_edges(
        "scan_injection",
        edge_after_injection,
        {"injection_escalate": "injection_escalate", "llm_extract": "llm_extract"},
    )
    builder.add_edge("injection_escalate", "persist")
    builder.add_conditional_edges(
        "llm_extract",
        edge_after_extract,
        {"llm_extract": "llm_extract", "score_and_route": "score_and_route"},
    )
    builder.add_conditional_edges(
        "score_and_route",
        edge_after_route,
        {
            "draft_clarification": "draft_clarification",
            "draft_warm_followup": "draft_warm_followup",
            "prepare_hot_meeting": "prepare_hot_meeting",
            "persist": "persist",
        },
    )
    builder.add_conditional_edges(
        "draft_clarification", edge_after_policy, {"persist": "persist", "policy_fallback": "policy_fallback"}
    )
    builder.add_conditional_edges(
        "draft_warm_followup", edge_after_policy, {"persist": "persist", "policy_fallback": "policy_fallback"}
    )
    builder.add_conditional_edges(
        "prepare_hot_meeting", edge_after_policy, {"persist": "persist", "policy_fallback": "policy_fallback"}
    )
    builder.add_edge("policy_fallback", "persist")
    builder.add_edge("persist", END)

    return builder.compile()
