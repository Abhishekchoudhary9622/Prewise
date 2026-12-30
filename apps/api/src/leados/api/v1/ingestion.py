"""Ingestion endpoints: Instagram-style webhooks and website form submissions."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Header, HTTPException, Query, Request
from fastapi.responses import JSONResponse, PlainTextResponse

from leados.api.deps import get_container
from leados.ingestion.hmac_auth import verify_hmac_signature
from leados.normalisation.normaliser import normalise_instagram_webhook, normalise_website_form
from leados.normalisation.schemas import WebsiteFormSubmission
from leados.observability.logging import get_correlation_id

router = APIRouter(tags=["ingestion"])


@router.get("/webhooks/instagram")
async def verify_instagram_webhook(
    request: Request,
    hub_mode: str | None = Query(default=None, alias="hub.mode"),
    hub_verify_token: str | None = Query(default=None, alias="hub.verify_token"),
    hub_challenge: str | None = Query(default=None, alias="hub.challenge"),
) -> PlainTextResponse:
    settings = get_container(request).settings
    if hub_mode == "subscribe" and hub_verify_token == settings.webhook_verify_token and hub_challenge:
        return PlainTextResponse(content=hub_challenge, status_code=200)
    raise HTTPException(status_code=403, detail="Webhook verification token mismatch.")


@router.post("/webhooks/instagram")
async def receive_instagram_webhook(
    request: Request,
    x_hub_signature_256: str | None = Header(default=None, alias="X-Hub-Signature-256"),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> JSONResponse:
    container = get_container(request)
    raw_body = await request.body()

    if not verify_hmac_signature(raw_body, x_hub_signature_256, container.settings.webhook_hmac_secret):
        raise HTTPException(status_code=401, detail="Invalid X-Hub-Signature-256 HMAC signature.")

    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid JSON webhook body.") from exc

    events = normalise_instagram_webhook(payload, header_idempotency_key=idempotency_key)
    if not events:
        return JSONResponse(status_code=200, content={"status": "ignored", "processed": 0, "results": []})

    cid = get_correlation_id()
    results: list[dict[str, Any]] = []
    all_dup = True
    for ev in events:
        res = await container.workflow_service.ingest_and_process(
            ev,
            signature_valid=True,
            correlation_id=cid,
            drain_outbox=True,
        )
        if not res["duplicate"]:
            all_dup = False
        results.append(res)

    return JSONResponse(
        status_code=200 if all_dup else 202,
        content={"status": "duplicate" if all_dup else "accepted", "processed": len(results), "results": results},
    )


@router.post("/forms/submit")
async def submit_website_form(
    request: Request,
    submission: WebsiteFormSubmission,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    x_form_api_key: str | None = Header(default=None, alias="X-Form-API-Key"),
) -> JSONResponse:
    container = get_container(request)
    settings = container.settings

    if settings.form_api_key and x_form_api_key != settings.form_api_key:
        raise HTTPException(status_code=401, detail="Invalid X-Form-API-Key.")

    # Silent honeypot trap for basic bot submissions
    if submission.honeypot:
        return JSONResponse(status_code=202, content={"status": "accepted", "honeypot": True})

    event = normalise_website_form(submission, header_idempotency_key=idempotency_key)
    res = await container.workflow_service.ingest_and_process(
        event,
        signature_valid=True,
        correlation_id=get_correlation_id(),
        drain_outbox=True,
    )
    return JSONResponse(status_code=200 if res["duplicate"] else 202, content=res)
