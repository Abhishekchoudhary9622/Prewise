"""End-to-end QA regression tests covering all 10 Phase 2 scenarios & Phase 3 duplicate slice."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from fastapi.testclient import TestClient

from leados.config import Settings
from leados.db.store import InMemoryLeadOSStore
from leados.evaluation.runner import load_dataset
from leados.followup.channels import MockChannelAdapter
from leados.ingestion.hmac_auth import compute_hmac_signature
from leados.llm.adapters.fake_adapter import FakeDeterministicAdapter
from leados.llm.base import StructuredLLMResult, TextLLMResult
from leados.main import build_container, create_app
from leados.normalisation.normaliser import normalise_instagram_webhook, normalise_website_form
from leados.normalisation.schemas import WebsiteFormSubmission
from leados.security.opt_out import detect_opt_out


def _cfg() -> Settings:
    return Settings(
        _env_file=None,
        app_env="test",
        storage_backend="memory",
        llm_provider="fake",
        demo_auth_bypass=True,
        demo_user_role="admin",
        webhook_verify_token="qa-verify",
        webhook_hmac_secret="qa-hmac-secret-must-be-at-least-32-characters",
    )


def _client(llm_override=None, store_override=None):
    cfg = _cfg()
    store = store_override or InMemoryLeadOSStore()
    channel = MockChannelAdapter()
    container = build_container(
        cfg,
        store_override=store,
        llm_override=llm_override or (FakeDeterministicAdapter(), "fake-deterministic-v2"),
        channel_override=channel,
    )
    app = create_app(cfg, container_override=container)
    return TestClient(app, raise_server_exceptions=False), store, channel, container


def test_regression_h05_opt_out_feature_mention_not_false_positive() -> None:
    """BUG-001 regression: B2B buyer requesting 'opt-out handling' MUST NOT be opted out."""
    msg = (
        "Co-founder at PulseFit D2C brand getting 900 Instagram DMs/week. "
        "We need automated qualification, opt-out handling, and CRM follow-ups. "
        "Budget is $8k/month, launching next week. Please schedule a discovery call."
    )
    assert detect_opt_out(msg).opted_out is False

    client, _, channel, _ = _client()
    r = client.post(
        "/api/v1/forms/submit",
        json={"full_name": "Dev Kapoor", "email": "dev@pulsefit.io", "message": msg, "submission_id": "reg_h05"},
    )
    assert r.status_code == 202
    data = r.json()
    assert data["tier"] == "hot"
    assert data["route"] == "hot_meeting_workflow"
    assert data["meeting_id"] is not None
    assert len(channel.sent_log) == 1


def test_regression_complaint_and_human_request_escalate_immediately() -> None:
    """BUG-002 regression: Complaints and human-handoff requests trigger high-priority review with zero auto-send."""
    client, store, channel, _ = _client()

    r1 = client.post(
        "/api/v1/forms/submit",
        json={
            "full_name": "Karen Angry",
            "email": "karen@client.co",
            "message": "I am very unhappy with the delays. I want to speak to a human manager right now to file a formal complaint about my billing.",
            "submission_id": "reg_complaint",
        },
    )
    assert r1.status_code == 202
    d1 = r1.json()
    assert d1["route"] == "human_review"
    assert d1["requires_human_review"] is True
    assert d1["status"] == "awaiting_review"
    t1 = store.get_review_task(d1["review_task_id"])
    assert t1 is not None and t1["task_type"] == "complaint" and t1["priority"] == "high"

    r2 = client.post(
        "/api/v1/forms/submit",
        json={
            "full_name": "Marcus Human",
            "email": "marcus@ops.io",
            "message": "Please connect me to a real person, I want to talk to a human agent.",
            "submission_id": "reg_human",
        },
    )
    assert r2.status_code == 202
    d2 = r2.json()
    assert d2["route"] == "human_review"
    assert d2["requires_human_review"] is True
    t2 = store.get_review_task(d2["review_task_id"])
    assert t2 is not None and t2["task_type"] == "human_requested" and t2["priority"] == "high"
    assert len(channel.sent_log) == 0


def test_regression_opt_out_returns_opted_out_status() -> None:
    """BUG-004 regression: Opt-out response preserves status='opted_out' instead of 'completed'."""
    client, _, channel, _ = _client()
    r = client.post(
        "/api/v1/forms/submit",
        json={
            "full_name": "Victor Stop",
            "email": "victor@optout.io",
            "message": "Please unsubscribe me and do not contact me again.",
            "submission_id": "reg_optout_status",
        },
    )
    assert r.status_code == 202
    data = r.json()
    assert data["route"] == "opt_out_blocked"
    assert data["status"] == "opted_out"
    assert data["followup_job_id"] is None
    assert len(channel.sent_log) == 0


def test_regression_llm_total_failure_escalates_gracefully() -> None:
    """Scenario #10a: Persistent LLM outage exhausts retries and creates review task (zero crash/send)."""

    class _AlwaysFailLLM:
        provider_name = "broken_llm"

        async def generate_structured(self, **kwargs) -> StructuredLLMResult:
            raise TimeoutError("upstream Groq timeout")

        async def generate_text(self, **kwargs) -> TextLLMResult:
            raise TimeoutError("upstream Groq timeout")

    client, store, channel, _ = _client(llm_override=(_AlwaysFailLLM(), "broken-model"))
    r = client.post(
        "/api/v1/forms/submit",
        json={
            "full_name": "Retry User",
            "email": "retry@acme.io",
            "message": "Founder at Acme SaaS, need IG DM automation, $10k/mo, this month.",
            "submission_id": "reg_llm_down",
        },
    )
    assert r.status_code == 202
    d = r.json()
    assert d["route"] == "human_review"
    assert d["requires_human_review"] is True
    task = store.get_review_task(d["review_task_id"])
    assert task is not None and task["task_type"] == "retry_exhausted"
    assert len(channel.sent_log) == 0


def test_regression_db_failure_returns_rfc9457_503() -> None:
    """BUG-003 regression: Database failure returns safe RFC 9457 503 JSON with correlation_id and no secret leak."""

    class _DownStore(InMemoryLeadOSStore):
        def list_leads(self, **kwargs):
            raise ConnectionError("psycopg2: connection refused to postgres://secret:pass@db/leados")

    client, _, _, _ = _client(store_override=_DownStore())
    r = client.get("/api/v1/leads")
    assert r.status_code == 503
    assert "application/problem+json" in r.headers.get("content-type", "")
    body = r.json()
    assert "correlation_id" in body
    assert "secret:pass" not in json.dumps(body)


def test_eval_duplicates_dataset_verifies_identity_and_idempotency() -> None:
    """Phase 3: Verify all 3 duplicate/repeat scenarios in eval/datasets/duplicates_v1.jsonl."""
    root = Path(__file__).resolve().parents[4]
    scenarios = load_dataset(root / "eval" / "datasets" / "duplicates_v1.jsonl")
    assert len(scenarios) == 3

    for sc in scenarios:
        _, store, channel, container = _client()
        results = []
        for idx, raw in enumerate(sc["events"]):
            if raw["channel"] == "instagram":
                ev = normalise_instagram_webhook(raw)[0]
            else:
                ev = normalise_website_form(WebsiteFormSubmission(**{k: v for k, v in raw.items() if k != "channel"}))
            res = asyncio.run(
                container.workflow_service.ingest_and_process(
                    ev, signature_valid=True, correlation_id=f"{sc['scenario_id']}-{idx}", drain_outbox=True
                )
            )
            results.append(res)

        assert len(store.leads) == sc["expected_lead_count"], f"{sc['scenario_id']} lead count mismatch"
        assert len(store.qualification_runs) == sc["expected_run_count"], f"{sc['scenario_id']} run count mismatch"
        assert results[1]["duplicate"] is sc["expected_second_duplicate"], f"{sc['scenario_id']} duplicate flag mismatch"
        if "expected_inbound_message_count" in sc:
            lead_id = results[0]["lead_id"]
            inbound = [m for m in store.get_messages(lead_id) if m["direction"] == "inbound"]
            assert len(inbound) == sc["expected_inbound_message_count"]
        if "expected_outbound_job_count" in sc:
            assert len(store.follow_up_jobs) == sc["expected_outbound_job_count"]
            assert len(channel.sent_log) == sc["expected_outbound_job_count"]


def test_regression_webhook_replay_and_warm_cold_paths() -> None:
    """Phase 2 scenarios #2, #3, #4, #6 sanity verification end-to-end."""
    client, store, _, _ = _client()

    # Warm complete -> auto_followup_warm (score: 25+8+7+9+10+3 = 62)
    w = client.post(
        "/api/v1/forms/submit",
        json={
            "full_name": "Daniel Park",
            "email": "daniel@northbay.io",
            "message": "Team lead at Northbay SaaS. We want to build a webhook-driven lead qualification pipeline for our sales team. Budget is roughly $2.5k/month, looking at 3-6 months timeline.",
            "submission_id": "qa_warm_1",
        },
    ).json()
    assert w["tier"] == "warm"
    assert w["route"] == "auto_followup_warm"

    # Cold low urgency -> cold_nurture
    c = client.post(
        "/api/v1/forms/submit",
        json={
            "full_name": "Bob Casual",
            "email": "bob@hobby.org",
            "message": "Just browsing today, curious what you do and maybe next year we might think about automation. No rush.",
            "submission_id": "qa_cold_1",
        },
    ).json()
    assert c["tier"] == "cold"
    assert c["route"] == "cold_nurture"

    # Ambiguous 2-word -> auto_clarify
    a = client.post(
        "/api/v1/forms/submit",
        json={"full_name": "Riya", "email": "riya@ig.co", "message": "Pricing?", "submission_id": "qa_amb_1"},
    ).json()
    assert a["route"] == "auto_clarify"

    # Verify duplicate webhook rejected cleanly
    ig_payload = {
        "event_id": "qa_mid_dup",
        "sender_id": "ig_qa",
        "text": "Founder at Acme SaaS. Need 400 IG DMs/week automated. Budget $10k/mo, this month. Book a call.",
    }
    raw = json.dumps(ig_payload).encode("utf-8")
    sig = compute_hmac_signature(raw, _cfg().webhook_hmac_secret)
    r1 = client.post("/api/v1/webhooks/instagram", content=raw, headers={"X-Hub-Signature-256": sig, "Content-Type": "application/json"})
    r2 = client.post("/api/v1/webhooks/instagram", content=raw, headers={"X-Hub-Signature-256": sig, "Content-Type": "application/json"})
    assert r1.status_code == 202
    assert r2.status_code == 200 and r2.json()["status"] == "duplicate"
    assert len(store.inbound_events) == 4


def test_regression_lead_status_transitions_never_stuck_at_new() -> None:
    """Final readiness defect fix: NEW leads transition cleanly via QUALIFYING to target status."""
    client, store, _, _ = _client()
    hot = client.post(
        "/api/v1/forms/submit",
        json={
            "full_name": "Aarav Test",
            "email": "aarav.status@kinetix.io",
            "company_name": "Kinetix SaaS",
            "role_title": "Founder",
            "budget_hint": "$12k/month",
            "timeline_hint": "This month",
            "message": "We need to automate 600+ Instagram DMs/week and qualify leads into our CRM pipeline. Can we book a call?",
            "submission_id": "status_hot_1",
        },
    ).json()
    lead = store.get_lead(hot["lead_id"])
    assert lead is not None and lead["status"] == "meeting_proposed"

    clar = client.post(
        "/api/v1/forms/submit",
        json={
            "full_name": "Riya Test",
            "email": "riya.status@ig.co",
            "message": "Pricing?",
            "submission_id": "status_clar_1",
        },
    ).json()
    lead_c = store.get_lead(clar["lead_id"])
    assert lead_c is not None and lead_c["status"] == "awaiting_clarification"
