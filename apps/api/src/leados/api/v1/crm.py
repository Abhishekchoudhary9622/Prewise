"""CRM, Leads, Human Review, and Meetings API routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from leados.api.deps import Principal, get_container, require_role
from leados.observability.logging import get_correlation_id
from leados.security.outbound_policy import validate_outbound_message

router = APIRouter(tags=["crm"])


class ManualMessageBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    body: str = Field(..., min_length=1, max_length=1200)
    channel: str = Field(default="email", pattern="^(email|instagram)$")


class OptOutBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    channel: str = Field(default="all", pattern="^(all|email|instagram)$")
    reason: str = Field(default="operator_request", max_length=200)


class ReviewApproveBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reviewer_notes: str | None = Field(default=None, max_length=500)
    edited_message: str | None = Field(default=None, max_length=1200)


class ReviewRejectBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reviewer_notes: str | None = Field(default=None, max_length=500)


class ReviewOverrideBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    new_tier: str = Field(..., pattern="^(hot|warm|cold)$")
    override_reason: str = Field(..., min_length=5, max_length=500)


class MeetingProposeBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    allow_override: bool = False


class MeetingConfirmBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    slot_start: str
    slot_end: str


# --- Leads ---
@router.get("/leads")
def list_leads(
    request: Request,
    tier: str | None = Query(default=None),
    status: str | None = Query(default=None),
    channel: str | None = Query(default=None),
    opt_out: bool | None = Query(default=None),
    min_score: int | None = Query(default=None, ge=0, le=100),
    search: str | None = Query(default=None),
    is_synthetic: bool | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _: Principal = Depends(require_role("viewer")),
) -> dict[str, Any]:
    store = get_container(request).store
    items, total = store.list_leads(
        tier=tier,
        status=status,
        channel=channel,
        opt_out=opt_out,
        min_score=min_score,
        search=search,
        is_synthetic=is_synthetic,
        limit=limit,
        offset=offset,
    )
    return {"data": items, "total": total, "limit": limit, "offset": offset}


@router.get("/leads/{lead_id}")
def get_lead_detail(
    lead_id: str,
    request: Request,
    _: Principal = Depends(require_role("viewer")),
) -> dict[str, Any]:
    store = get_container(request).store
    lead = store.get_lead(lead_id)
    if not lead:
        raise LookupError(f"Lead not found: {lead_id}")
    open_tasks = [t for t in store.list_review_tasks(status="open") if t["lead_id"] == lead_id]
    return {
        "lead": lead,
        "latest_run": store.get_latest_qualification_run(lead_id),
        "latest_score": store.get_latest_score(lead_id),
        "latest_routing": store.get_latest_routing(lead_id),
        "messages": store.get_messages(lead_id, limit=50),
        "open_review_task": open_tasks[0] if open_tasks else None,
        "meetings": store.list_meetings(lead_id=lead_id),
        "follow_up_jobs": store.list_followup_jobs(lead_id=lead_id),
    }


@router.get("/leads/{lead_id}/timeline")
def get_lead_timeline(
    lead_id: str,
    request: Request,
    _: Principal = Depends(require_role("viewer")),
) -> dict[str, Any]:
    store = get_container(request).store
    if not store.get_lead(lead_id):
        raise LookupError(f"Lead not found: {lead_id}")
    return {"lead_id": lead_id, "events": store.get_timeline(lead_id)}


@router.post("/leads/{lead_id}/messages")
def send_manual_message(
    lead_id: str,
    body: ManualMessageBody,
    request: Request,
    principal: Principal = Depends(require_role("reviewer")),
) -> dict[str, Any]:
    store = get_container(request).store
    lead = store.get_lead(lead_id)
    if not lead:
        raise LookupError(f"Lead not found: {lead_id}")
    pol = validate_outbound_message(body.body, is_opted_out=bool(lead["opt_out"]), allow_booking_link=True)
    if not pol.passed:
        raise HTTPException(status_code=403, detail=f"Outbound blocked by policy: {pol.violations}")
    msg = store.append_message(
        lead_id=lead_id,
        channel=body.channel,
        direction="outbound",
        sender_type="human",
        body=body.body,
        delivery_status="sent",
        metadata={"sender_id": principal.user_id},
    )
    store.append_audit_log(
        lead_id=lead_id,
        actor_type="operator",
        actor_id=principal.user_id,
        action="message.manual_sent",
        entity_type="message",
        entity_id=msg["id"],
        correlation_id=get_correlation_id(),
        after_state={"channel": body.channel},
    )
    return msg


@router.post("/leads/{lead_id}/opt-out")
def opt_out_lead(
    lead_id: str,
    body: OptOutBody,
    request: Request,
    principal: Principal = Depends(require_role("reviewer")),
) -> dict[str, Any]:
    store = get_container(request).store
    if not store.get_lead(lead_id):
        raise LookupError(f"Lead not found: {lead_id}")
    ev = store.record_opt_out(
        lead_id=lead_id,
        channel=body.channel,
        source="operator",
        evidence_text=body.reason,
        actor_id=principal.user_id,
    )
    cancelled = store.cancel_pending_followups(lead_id, reason_status="blocked_opt_out")
    store.append_audit_log(
        lead_id=lead_id,
        actor_type="operator",
        actor_id=principal.user_id,
        action="lead.opted_out_manual",
        entity_type="lead",
        entity_id=lead_id,
        correlation_id=get_correlation_id(),
        after_state={"channel": body.channel, "cancelled_jobs": cancelled},
    )
    return {"opt_out_event": ev, "cancelled_jobs": cancelled}


@router.post("/leads/{lead_id}/reprocess")
async def reprocess_lead(
    lead_id: str,
    request: Request,
    principal: Principal = Depends(require_role("admin")),
) -> dict[str, Any]:
    return await get_container(request).workflow_service.reprocess_lead(
        lead_id, actor_id=principal.user_id, correlation_id=get_correlation_id()
    )


# --- Human Review ---
@router.get("/reviews")
def list_reviews(
    request: Request,
    status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    _: Principal = Depends(require_role("viewer")),
) -> dict[str, Any]:
    store = get_container(request).store
    tasks = store.list_review_tasks(status=status, limit=limit)
    enriched = []
    for t in tasks:
        lead = store.get_lead(t["lead_id"])
        enriched.append({**t, "lead": lead})
    return {"data": enriched, "total": len(enriched)}


@router.post("/reviews/{task_id}/approve")
def approve_review(
    task_id: str,
    body: ReviewApproveBody,
    request: Request,
    principal: Principal = Depends(require_role("reviewer")),
) -> dict[str, Any]:
    return get_container(request).review_service.approve(
        task_id=task_id,
        reviewer_id=principal.user_id,
        correlation_id=get_correlation_id(),
        reviewer_notes=body.reviewer_notes,
        edited_message=body.edited_message,
    )


@router.post("/reviews/{task_id}/reject")
def reject_review(
    task_id: str,
    body: ReviewRejectBody,
    request: Request,
    principal: Principal = Depends(require_role("reviewer")),
) -> dict[str, Any]:
    return get_container(request).review_service.reject(
        task_id=task_id,
        reviewer_id=principal.user_id,
        correlation_id=get_correlation_id(),
        reviewer_notes=body.reviewer_notes,
    )


@router.post("/reviews/{task_id}/override")
def override_review(
    task_id: str,
    body: ReviewOverrideBody,
    request: Request,
    principal: Principal = Depends(require_role("reviewer")),
) -> dict[str, Any]:
    return get_container(request).review_service.override_tier(
        task_id=task_id,
        reviewer_id=principal.user_id,
        correlation_id=get_correlation_id(),
        new_tier=body.new_tier,
        override_reason=body.override_reason,
    )


# --- Meetings ---
@router.get("/meetings")
def list_meetings(
    request: Request,
    status: str | None = Query(default=None),
    _: Principal = Depends(require_role("viewer")),
) -> dict[str, Any]:
    store = get_container(request).store
    items = store.list_meetings(status=status)
    enriched = [{**m, "lead": store.get_lead(m["lead_id"])} for m in items]
    return {"data": enriched, "total": len(enriched)}


@router.post("/leads/{lead_id}/meetings/propose")
def propose_meeting(
    lead_id: str,
    body: MeetingProposeBody,
    request: Request,
    principal: Principal = Depends(require_role("reviewer")),
) -> dict[str, Any]:
    return get_container(request).meeting_service.propose_meeting(
        lead_id=lead_id,
        actor_id=principal.user_id,
        correlation_id=get_correlation_id(),
        allow_override=body.allow_override and principal.role == "admin",
    )


@router.post("/meetings/{meeting_id}/confirm")
def confirm_meeting(
    meeting_id: str,
    body: MeetingConfirmBody,
    request: Request,
    principal: Principal = Depends(require_role("reviewer")),
) -> dict[str, Any]:
    return get_container(request).meeting_service.confirm_meeting(
        meeting_id=meeting_id,
        slot_start=body.slot_start,
        slot_end=body.slot_end,
        actor_id=principal.user_id,
        correlation_id=get_correlation_id(),
    )


@router.post("/meetings/{meeting_id}/cancel")
def cancel_meeting(
    meeting_id: str,
    request: Request,
    principal: Principal = Depends(require_role("reviewer")),
) -> dict[str, Any]:
    return get_container(request).meeting_service.cancel_meeting(
        meeting_id=meeting_id,
        actor_id=principal.user_id,
        correlation_id=get_correlation_id(),
    )
