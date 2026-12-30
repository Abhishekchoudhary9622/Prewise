-- =============================================================================
-- Prewise LeadOS — Migration 0001: Initial Relational Schema
-- Target: PostgreSQL 15+ / Supabase
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- 1. Canonical Leads
CREATE TABLE IF NOT EXISTS leads (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    full_name           TEXT,
    primary_email       TEXT,
    primary_phone       TEXT,
    company_name        TEXT,
    status              TEXT NOT NULL DEFAULT 'new',
    current_tier        TEXT NOT NULL DEFAULT 'unscored',
    current_score       INTEGER,
    current_confidence  NUMERIC(4, 3),
    opt_out             BOOLEAN NOT NULL DEFAULT FALSE,
    opt_out_at          TIMESTAMPTZ,
    opt_out_reason      TEXT,
    source_channel      TEXT NOT NULL,
    clarification_turns INTEGER NOT NULL DEFAULT 0,
    is_synthetic        BOOLEAN NOT NULL DEFAULT FALSE,
    version             INTEGER NOT NULL DEFAULT 1,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. Identity Resolution Keys
CREATE TABLE IF NOT EXISTS lead_identities (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    lead_id         UUID NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
    identity_type   TEXT NOT NULL,
    identity_value  TEXT NOT NULL,
    channel         TEXT NOT NULL,
    verified_at     TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 3. Raw Inbound Events (Webhook & Web Form Idempotency Gate)
CREATE TABLE IF NOT EXISTS inbound_events (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    lead_id             UUID REFERENCES leads(id) ON DELETE SET NULL,
    channel             TEXT NOT NULL,
    provider_event_id   TEXT,
    idempotency_key     TEXT NOT NULL,
    payload_hash        TEXT NOT NULL,
    raw_payload         JSONB NOT NULL,
    signature_valid     BOOLEAN NOT NULL DEFAULT FALSE,
    processing_status   TEXT NOT NULL DEFAULT 'received',
    attempt_count       INTEGER NOT NULL DEFAULT 0,
    last_error          TEXT,
    correlation_id      TEXT NOT NULL,
    received_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    processed_at        TIMESTAMPTZ
);

-- 4. Conversation Thread Messages
CREATE TABLE IF NOT EXISTS messages (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    lead_id             UUID NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
    inbound_event_id    UUID REFERENCES inbound_events(id) ON DELETE SET NULL,
    channel             TEXT NOT NULL,
    direction           TEXT NOT NULL,
    sender_type         TEXT NOT NULL,
    body                TEXT NOT NULL,
    metadata            JSONB NOT NULL DEFAULT '{}'::JSONB,
    prompt_version      TEXT,
    delivery_status     TEXT NOT NULL DEFAULT 'received',
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 5. Qualification Runs (Immutable per LangGraph execution)
CREATE TABLE IF NOT EXISTS qualification_runs (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    lead_id                 UUID NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
    trigger_event_id        UUID REFERENCES inbound_events(id) ON DELETE SET NULL,
    status                  TEXT NOT NULL DEFAULT 'running',
    thread_id               TEXT NOT NULL,
    prompt_version          TEXT NOT NULL,
    prompt_hash             TEXT NOT NULL,
    model_provider          TEXT NOT NULL,
    model_name              TEXT NOT NULL,
    schema_version          TEXT NOT NULL DEFAULT 'extraction_v1',
    extracted_fields        JSONB NOT NULL DEFAULT '{}'::JSONB,
    missing_fields          JSONB NOT NULL DEFAULT '[]'::JSONB,
    evidence_quotes         JSONB NOT NULL DEFAULT '{}'::JSONB,
    evidence_grounding_ratio NUMERIC(4, 3),
    injection_risk_score    NUMERIC(4, 3) NOT NULL DEFAULT 0.0,
    injection_flags         JSONB NOT NULL DEFAULT '[]'::JSONB,
    latency_ms              INTEGER NOT NULL DEFAULT 0,
    input_tokens            INTEGER NOT NULL DEFAULT 0,
    output_tokens           INTEGER NOT NULL DEFAULT 0,
    estimated_cost_usd      NUMERIC(12, 6) NOT NULL DEFAULT 0.0,
    error_message           TEXT,
    started_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at            TIMESTAMPTZ
);

-- 6. Deterministic Lead Scores (Immutable history)
CREATE TABLE IF NOT EXISTS lead_scores (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    lead_id                 UUID NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
    qualification_run_id    UUID REFERENCES qualification_runs(id) ON DELETE SET NULL,
    rubric_version          TEXT NOT NULL,
    total_score             INTEGER NOT NULL,
    tier                    TEXT NOT NULL,
    confidence              NUMERIC(4, 3) NOT NULL,
    factor_breakdown        JSONB NOT NULL DEFAULT '[]'::JSONB,
    confidence_breakdown    JSONB NOT NULL DEFAULT '{}'::JSONB,
    disqualifiers           JSONB NOT NULL DEFAULT '[]'::JSONB,
    explanation             TEXT NOT NULL,
    overridden_by           TEXT,
    override_reason         TEXT,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 7. Deterministic Routing Decisions (Immutable history)
CREATE TABLE IF NOT EXISTS routing_decisions (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    lead_id                 UUID NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
    lead_score_id           UUID REFERENCES lead_scores(id) ON DELETE SET NULL,
    rule_version            TEXT NOT NULL,
    route                   TEXT NOT NULL,
    reasons                 JSONB NOT NULL DEFAULT '[]'::JSONB,
    allowed_actions         JSONB NOT NULL DEFAULT '[]'::JSONB,
    requires_human_review   BOOLEAN NOT NULL DEFAULT FALSE,
    blocked_by_opt_out      BOOLEAN NOT NULL DEFAULT FALSE,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 8. Human-in-the-Loop Review Tasks
CREATE TABLE IF NOT EXISTS review_tasks (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    lead_id                 UUID NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
    qualification_run_id    UUID REFERENCES qualification_runs(id) ON DELETE SET NULL,
    task_type               TEXT NOT NULL,
    status                  TEXT NOT NULL DEFAULT 'open',
    priority                TEXT NOT NULL DEFAULT 'normal',
    proposed_payload        JSONB NOT NULL DEFAULT '{}'::JSONB,
    reviewer_id             TEXT,
    reviewer_notes          TEXT,
    sla_due_at              TIMESTAMPTZ,
    resolved_at             TIMESTAMPTZ,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 9. Transactional Outbox for Follow-ups & Clarifying Questions
CREATE TABLE IF NOT EXISTS follow_up_jobs (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    lead_id                 UUID NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
    routing_decision_id     UUID REFERENCES routing_decisions(id) ON DELETE SET NULL,
    message_id              UUID REFERENCES messages(id) ON DELETE SET NULL,
    idempotency_key         TEXT NOT NULL,
    channel                 TEXT NOT NULL,
    job_type                TEXT NOT NULL,
    payload                 JSONB NOT NULL DEFAULT '{}'::JSONB,
    status                  TEXT NOT NULL DEFAULT 'queued',
    attempts                INTEGER NOT NULL DEFAULT 0,
    max_attempts            INTEGER NOT NULL DEFAULT 4,
    scheduled_for           TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    next_retry_at           TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    locked_by               TEXT,
    locked_at               TIMESTAMPTZ,
    last_error              TEXT,
    sent_at                 TIMESTAMPTZ,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 10. Meetings (Hot Lead Booking Workflow)
CREATE TABLE IF NOT EXISTS meetings (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    lead_id                 UUID NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
    qualification_run_id    UUID REFERENCES qualification_runs(id) ON DELETE SET NULL,
    status                  TEXT NOT NULL DEFAULT 'proposed',
    proposed_slots          JSONB NOT NULL DEFAULT '[]'::JSONB,
    scheduled_start         TIMESTAMPTZ,
    scheduled_end           TIMESTAMPTZ,
    timezone                TEXT NOT NULL DEFAULT 'UTC',
    calendar_provider       TEXT NOT NULL DEFAULT 'mock',
    external_booking_id     TEXT,
    booking_url             TEXT,
    handoff_brief           TEXT,
    confirmation_sent_at    TIMESTAMPTZ,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 11. Opt-Out Suppression Ledger (Append-Only)
CREATE TABLE IF NOT EXISTS opt_out_events (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    lead_id         UUID NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
    channel         TEXT NOT NULL DEFAULT 'all',
    source          TEXT NOT NULL,
    evidence_text   TEXT,
    is_re_opt_in    BOOLEAN NOT NULL DEFAULT FALSE,
    actor_id        TEXT NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 12. Audit Logs (Append-Only)
CREATE TABLE IF NOT EXISTS audit_logs (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    lead_id         UUID REFERENCES leads(id) ON DELETE SET NULL,
    actor_type      TEXT NOT NULL,
    actor_id        TEXT NOT NULL,
    action          TEXT NOT NULL,
    entity_type     TEXT NOT NULL,
    entity_id       UUID,
    before_state    JSONB,
    after_state     JSONB,
    correlation_id  TEXT NOT NULL,
    metadata        JSONB NOT NULL DEFAULT '{}'::JSONB,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 13. Evaluation Runs & Per-Case Results (Real Benchmark Storage)
CREATE TABLE IF NOT EXISTS eval_runs (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name                TEXT NOT NULL,
    dataset_version     TEXT NOT NULL,
    total_cases         INTEGER NOT NULL,
    prompt_version      TEXT NOT NULL,
    prompt_hash         TEXT NOT NULL,
    model_provider      TEXT NOT NULL,
    model_name          TEXT NOT NULL,
    rubric_version      TEXT NOT NULL,
    summary_metrics     JSONB NOT NULL,
    confusion_matrix    JSONB NOT NULL,
    avg_latency_ms      NUMERIC(10, 2) NOT NULL DEFAULT 0.0,
    p95_latency_ms      NUMERIC(10, 2) NOT NULL DEFAULT 0.0,
    avg_cost_usd        NUMERIC(12, 6) NOT NULL DEFAULT 0.0,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS eval_case_results (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    eval_run_id             UUID NOT NULL REFERENCES eval_runs(id) ON DELETE CASCADE,
    case_id                 TEXT NOT NULL,
    expected_tier           TEXT NOT NULL,
    predicted_tier          TEXT NOT NULL,
    expected_route          TEXT NOT NULL,
    predicted_route         TEXT NOT NULL,
    predicted_score         INTEGER,
    predicted_confidence    NUMERIC(4, 3),
    extraction_checks       JSONB NOT NULL DEFAULT '{}'::JSONB,
    tier_correct            BOOLEAN NOT NULL,
    route_correct           BOOLEAN NOT NULL,
    latency_ms              INTEGER NOT NULL DEFAULT 0,
    cost_usd                NUMERIC(12, 6) NOT NULL DEFAULT 0.0,
    error_message           TEXT
);
