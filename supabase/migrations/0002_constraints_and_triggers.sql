-- =============================================================================
-- Prewise LeadOS — Migration 0002: Constraints, Indexes & Immutable Triggers
-- =============================================================================

-- Domain CHECK constraints
ALTER TABLE leads
    ADD CONSTRAINT chk_leads_status CHECK (status IN (
        'new', 'qualifying', 'awaiting_clarification', 'awaiting_review',
        'qualified_hot', 'qualified_warm', 'cold_nurture',
        'meeting_proposed', 'meeting_confirmed', 'disqualified', 'opted_out', 'archived'
    )),
    ADD CONSTRAINT chk_leads_tier CHECK (current_tier IN ('hot', 'warm', 'cold', 'unscored')),
    ADD CONSTRAINT chk_leads_score CHECK (current_score IS NULL OR (current_score BETWEEN 0 AND 100)),
    ADD CONSTRAINT chk_leads_conf CHECK (current_confidence IS NULL OR (current_confidence BETWEEN 0 AND 1)),
    ADD CONSTRAINT chk_leads_channel CHECK (source_channel IN ('instagram', 'web_form'));

ALTER TABLE lead_identities
    ADD CONSTRAINT chk_identity_type CHECK (identity_type IN ('email', 'phone', 'instagram_id', 'external_id')),
    ADD CONSTRAINT uq_identity_type_value UNIQUE (identity_type, identity_value);

ALTER TABLE inbound_events
    ADD CONSTRAINT chk_event_channel CHECK (channel IN ('instagram', 'web_form')),
    ADD CONSTRAINT chk_event_status CHECK (processing_status IN ('received', 'processing', 'completed', 'failed', 'dlq', 'duplicate')),
    ADD CONSTRAINT uq_inbound_idempotency_key UNIQUE (idempotency_key);

CREATE UNIQUE INDEX IF NOT EXISTS uq_inbound_provider_event_id
    ON inbound_events (provider_event_id)
    WHERE provider_event_id IS NOT NULL;

ALTER TABLE messages
    ADD CONSTRAINT chk_msg_channel CHECK (channel IN ('instagram', 'web_form', 'email')),
    ADD CONSTRAINT chk_msg_direction CHECK (direction IN ('inbound', 'outbound')),
    ADD CONSTRAINT chk_msg_sender CHECK (sender_type IN ('lead', 'system', 'human')),
    ADD CONSTRAINT chk_msg_delivery CHECK (delivery_status IN ('received', 'queued', 'sent', 'delivered', 'failed', 'blocked'));

ALTER TABLE qualification_runs
    ADD CONSTRAINT chk_run_status CHECK (status IN ('running', 'awaiting_review', 'completed', 'failed')),
    ADD CONSTRAINT chk_run_inj_score CHECK (injection_risk_score BETWEEN 0 AND 1);

ALTER TABLE lead_scores
    ADD CONSTRAINT chk_score_range CHECK (total_score BETWEEN 0 AND 100),
    ADD CONSTRAINT chk_score_tier CHECK (tier IN ('hot', 'warm', 'cold')),
    ADD CONSTRAINT chk_score_conf CHECK (confidence BETWEEN 0 AND 1);

ALTER TABLE routing_decisions
    ADD CONSTRAINT chk_route_value CHECK (route IN (
        'auto_clarify', 'auto_followup_warm', 'hot_meeting_workflow',
        'cold_nurture', 'human_review', 'opt_out_blocked', 'disqualified_archive'
    ));

ALTER TABLE review_tasks
    ADD CONSTRAINT chk_review_type CHECK (task_type IN (
        'low_confidence', 'injection_alert', 'hot_approval',
        'retry_exhausted', 'clarification_limit', 'policy_violation',
        'manual_override', 'complaint', 'human_requested'
    )),
    ADD CONSTRAINT chk_review_status CHECK (status IN ('open', 'in_progress', 'approved', 'rejected', 'overridden', 'expired')),
    ADD CONSTRAINT chk_review_priority CHECK (priority IN ('high', 'normal', 'low'));

ALTER TABLE follow_up_jobs
    ADD CONSTRAINT chk_followup_channel CHECK (channel IN ('email', 'instagram')),
    ADD CONSTRAINT chk_followup_type CHECK (job_type IN (
        'clarifying_question', 'warm_followup', 'hot_booking_link', 'meeting_confirmation'
    )),
    ADD CONSTRAINT chk_followup_status CHECK (status IN (
        'queued', 'locked', 'sent', 'blocked_opt_out', 'retry_scheduled', 'dlq', 'cancelled'
    )),
    ADD CONSTRAINT uq_followup_idempotency_key UNIQUE (idempotency_key);

ALTER TABLE meetings
    ADD CONSTRAINT chk_meeting_status CHECK (status IN ('proposed', 'confirmed', 'rescheduled', 'cancelled', 'completed'));

CREATE UNIQUE INDEX IF NOT EXISTS uq_meeting_external_booking_id
    ON meetings (external_booking_id)
    WHERE external_booking_id IS NOT NULL;

ALTER TABLE opt_out_events
    ADD CONSTRAINT chk_opt_out_channel CHECK (channel IN ('all', 'email', 'instagram')),
    ADD CONSTRAINT chk_opt_out_source CHECK (source IN ('inbound_keyword', 'api', 'operator', 'complaint'));

ALTER TABLE audit_logs
    ADD CONSTRAINT chk_audit_actor_type CHECK (actor_type IN ('system', 'agent', 'operator', 'webhook', 'worker'));

-- Performance & Hot-Path Indexes
CREATE INDEX IF NOT EXISTS idx_leads_tier_score_updated
    ON leads (current_tier, current_score DESC NULLS LAST, updated_at DESC);

CREATE INDEX IF NOT EXISTS idx_leads_email_lower
    ON leads (LOWER(primary_email))
    WHERE primary_email IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_messages_lead_created
    ON messages (lead_id, created_at ASC);

CREATE INDEX IF NOT EXISTS idx_qual_runs_lead_started
    ON qualification_runs (lead_id, started_at DESC);

CREATE INDEX IF NOT EXISTS idx_lead_scores_lead_created
    ON lead_scores (lead_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_review_tasks_open_queue
    ON review_tasks (priority, sla_due_at ASC NULLS LAST, created_at ASC)
    WHERE status = 'open';

CREATE INDEX IF NOT EXISTS idx_followup_outbox_poll
    ON follow_up_jobs (next_retry_at ASC)
    WHERE status IN ('queued', 'retry_scheduled');

CREATE INDEX IF NOT EXISTS idx_meetings_lead_status
    ON meetings (lead_id, status);

CREATE INDEX IF NOT EXISTS idx_audit_logs_lead_created
    ON audit_logs (lead_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_audit_logs_correlation
    ON audit_logs (correlation_id);

CREATE INDEX IF NOT EXISTS idx_eval_case_run
    ON eval_case_results (eval_run_id);

-- Automatic updated_at maintenance
CREATE OR REPLACE FUNCTION set_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_leads_updated_at
    BEFORE UPDATE ON leads
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TRIGGER trg_meetings_updated_at
    BEFORE UPDATE ON meetings
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

-- Immutable Append-Only Protection for audit_logs & opt_out_events
CREATE OR REPLACE FUNCTION prevent_mutation_append_only()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'Table % is append-only; % operations are forbidden', TG_TABLE_NAME, TG_OP;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_audit_logs_immutable
    BEFORE UPDATE OR DELETE ON audit_logs
    FOR EACH ROW EXECUTE FUNCTION prevent_mutation_append_only();

CREATE TRIGGER trg_opt_out_events_immutable
    BEFORE UPDATE OR DELETE ON opt_out_events
    FOR EACH ROW EXECUTE FUNCTION prevent_mutation_append_only();
