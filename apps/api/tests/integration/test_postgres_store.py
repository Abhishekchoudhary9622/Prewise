"""PostgreSQL / Supabase integration tests (run when TEST_DATABASE_URL is configured)."""

from __future__ import annotations

import os

import pytest

from leados.db.postgres_store import PostgresLeadOSStore
from leados.normalisation.normaliser import normalise_website_form
from leados.normalisation.schemas import WebsiteFormSubmission

TEST_DSN = os.getenv("TEST_DATABASE_URL", "")
pytestmark = pytest.mark.skipif(not TEST_DSN, reason="TEST_DATABASE_URL not set; skipping live Postgres tests")


@pytest.mark.integration
def test_postgres_dedup_and_append_only_audit_trigger() -> None:
    store = PostgresLeadOSStore(TEST_DSN)
    assert store.check_health() is True

    ev = normalise_website_form(
        WebsiteFormSubmission(
            submission_id="pg_it_001",
            full_name="PG Test Lead",
            email="pgtest@example.com",
            message="Automating 300 IG DMs/week",
        )
    )
    e1, dup1 = store.record_inbound_event(ev, signature_valid=True, correlation_id="pg-it-1")
    e2, dup2 = store.record_inbound_event(ev, signature_valid=True, correlation_id="pg-it-2")
    assert dup1 is False
    assert dup2 is True
    assert e1["id"] == e2["id"]

    lead, _ = store.resolve_or_create_lead(ev, is_synthetic=True)
    audit = store.append_audit_log(
        lead_id=lead["id"],
        actor_type="system",
        actor_id="integration_test",
        action="test.created",
        entity_type="lead",
        entity_id=lead["id"],
        correlation_id="pg-it-1",
    )
    # Verify PostgreSQL BEFORE UPDATE/DELETE trigger blocks mutation
    with store._conn() as conn, conn.cursor() as cur:
        with pytest.raises(Exception, match="append-only"):
            cur.execute("DELETE FROM audit_logs WHERE id = %s", (audit["id"],))
