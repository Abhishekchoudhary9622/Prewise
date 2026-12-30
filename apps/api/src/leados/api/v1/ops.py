"""Operations, Outbox/DLQ, Analytics, Audit Logs, Evaluations, and Health routes."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from leados.api.deps import Principal, get_container, require_role
from leados.observability.logging import get_correlation_id

router = APIRouter(tags=["ops"])


# --- Health ---
@router.get("/health/live")
def health_live() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/health/ready")
def health_ready(request: Request) -> dict[str, Any]:
    container = get_container(request)
    db_ok = container.store.check_health()
    if not db_ok:
        raise HTTPException(status_code=503, detail="Database readiness check failed.")
    return {
        "status": "ready",
        "storage_backend": container.store.backend_name,
        "model_provider": container.model_provider,
        "model_name": container.model_name,
        "demo_auth_bypass": container.settings.demo_auth_bypass,
    }


# --- Follow-ups & DLQ ---
@router.get("/follow-ups")
def list_follow_ups(
    request: Request,
    status: str | None = Query(default=None),
    lead_id: str | None = Query(default=None),
    _: Principal = Depends(require_role("viewer")),
) -> dict[str, Any]:
    items = get_container(request).store.list_followup_jobs(status=status, lead_id=lead_id)
    return {"data": items, "total": len(items)}


@router.post("/follow-ups/{job_id}/retry")
async def retry_followup_job(
    job_id: str,
    request: Request,
    principal: Principal = Depends(require_role("admin")),
) -> dict[str, Any]:
    container = get_container(request)
    job = container.store.get_followup_job(job_id)
    if not job:
        raise LookupError(f"Follow-up job not found: {job_id}")
    if job["status"] not in ("dlq", "retry_scheduled"):
        raise HTTPException(status_code=400, detail=f"Only dlq/retry_scheduled jobs can be retried (current: {job['status']}).")
    if container.store.is_lead_opted_out(job["lead_id"]):
        raise HTTPException(status_code=403, detail="Cannot retry job: lead is opted out.")

    now_iso = datetime.now(UTC).isoformat()
    container.store.update_followup_job(
        job_id,
        {"status": "queued", "next_retry_at": now_iso, "last_error": None},
    )
    container.store.append_audit_log(
        lead_id=job["lead_id"],
        actor_type="operator",
        actor_id=principal.user_id,
        action="followup.manual_retry",
        entity_type="follow_up_job",
        entity_id=job_id,
        correlation_id=get_correlation_id(),
    )
    result = await container.outbox_worker.process_one(correlation_id=get_correlation_id())
    return {"job": result or container.store.get_followup_job(job_id)}


@router.get("/jobs/dlq")
def get_dlq(
    request: Request,
    _: Principal = Depends(require_role("reviewer")),
) -> dict[str, Any]:
    return get_container(request).store.get_dlq_items()


# --- Analytics & Audit ---
@router.get("/analytics/overview")
def analytics_overview(
    request: Request,
    _: Principal = Depends(require_role("viewer")),
) -> dict[str, Any]:
    container = get_container(request)
    data = container.store.get_analytics_overview()
    data["model_provider"] = container.model_provider
    data["model_name"] = container.model_name
    return data


@router.get("/analytics/funnel")
def analytics_funnel(
    request: Request,
    _: Principal = Depends(require_role("viewer")),
) -> dict[str, Any]:
    return get_container(request).store.get_analytics_funnel()


@router.get("/audit-logs")
def list_audit_logs(
    request: Request,
    lead_id: str | None = Query(default=None),
    action: str | None = Query(default=None),
    actor_type: str | None = Query(default=None),
    correlation_id: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    _: Principal = Depends(require_role("viewer")),
) -> dict[str, Any]:
    items = get_container(request).store.list_audit_logs(
        lead_id=lead_id,
        action=action,
        actor_type=actor_type,
        correlation_id=correlation_id,
        limit=limit,
    )
    return {"data": items, "total": len(items)}


# --- Evaluations ---
@router.get("/evaluations/runs")
def list_eval_runs(
    request: Request,
    _: Principal = Depends(require_role("viewer")),
) -> dict[str, Any]:
    items = get_container(request).store.list_eval_runs()
    return {"data": items, "total": len(items)}


@router.get("/evaluations/compare")
def compare_eval_runs(
    request: Request,
    baseline: str = Query(...),
    candidate: str = Query(...),
    _: Principal = Depends(require_role("viewer")),
) -> dict[str, Any]:
    store = get_container(request).store
    b = store.get_eval_run(baseline)
    c = store.get_eval_run(candidate)
    if not b or not c:
        raise LookupError("One or both evaluation run IDs were not found.")
    bm = b["summary_metrics"]
    cm = c["summary_metrics"]
    deltas = {
        key: round(float(cm.get(key, 0)) - float(bm.get(key, 0)), 4)
        for key in (
            "accuracy",
            "macro_f1",
            "hot_recall",
            "extraction_accuracy",
            "routing_correctness",
            "safety_pass_rate",
        )
    }
    deltas["avg_latency_ms"] = round(float(c["avg_latency_ms"]) - float(b["avg_latency_ms"]), 2)
    deltas["avg_cost_usd"] = round(float(c["avg_cost_usd"]) - float(b["avg_cost_usd"]), 6)
    return {"baseline": b, "candidate": c, "deltas": deltas}


@router.get("/evaluations/runs/{run_id}")
def get_eval_run(
    run_id: str,
    request: Request,
    _: Principal = Depends(require_role("viewer")),
) -> dict[str, Any]:
    run = get_container(request).store.get_eval_run(run_id)
    if not run:
        raise LookupError(f"Evaluation run not found: {run_id}")
    return run
