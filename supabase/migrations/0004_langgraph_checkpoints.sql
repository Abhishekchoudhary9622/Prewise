-- =============================================================================
-- Prewise LeadOS — Migration 0004: Durable Workflow Checkpoints
-- Compatible with LangGraph PostgresSaver checkpoint semantics & custom store.
-- =============================================================================

CREATE TABLE IF NOT EXISTS workflow_checkpoints (
    thread_id               TEXT NOT NULL,
    checkpoint_ns           TEXT NOT NULL DEFAULT '',
    checkpoint_id           TEXT NOT NULL,
    parent_checkpoint_id    TEXT,
    status                  TEXT NOT NULL DEFAULT 'active',
    state_payload           JSONB NOT NULL,
    metadata                JSONB NOT NULL DEFAULT '{}'::JSONB,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (thread_id, checkpoint_ns, checkpoint_id)
);

CREATE INDEX IF NOT EXISTS idx_workflow_checkpoints_thread_latest
    ON workflow_checkpoints (thread_id, checkpoint_ns, created_at DESC);

ALTER TABLE workflow_checkpoints ENABLE ROW LEVEL SECURITY;
