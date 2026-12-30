-- =============================================================================
-- Prewise LeadOS — Migration 0003: Row-Level Security Policies
-- Default-deny for anon; FastAPI uses server-side DB role/service credentials.
-- =============================================================================

ALTER TABLE leads ENABLE ROW LEVEL SECURITY;
ALTER TABLE lead_identities ENABLE ROW LEVEL SECURITY;
ALTER TABLE inbound_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE qualification_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE lead_scores ENABLE ROW LEVEL SECURITY;
ALTER TABLE routing_decisions ENABLE ROW LEVEL SECURITY;
ALTER TABLE review_tasks ENABLE ROW LEVEL SECURITY;
ALTER TABLE follow_up_jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE meetings ENABLE ROW LEVEL SECURITY;
ALTER TABLE opt_out_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE eval_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE eval_case_results ENABLE ROW LEVEL SECURITY;

-- Note: When connecting via Supabase PostgREST with service_role or direct
-- PostgreSQL owner credentials inside FastAPI, RLS is bypassed strictly on the
-- trusted server side. Browser anon keys have zero direct table access.
-- Authenticated operators (if querying Supabase directly) receive read-only
-- access via explicit policies below when `auth.role()` exists.

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
        CREATE POLICY leads_auth_read ON leads FOR SELECT TO authenticated USING (TRUE);
        CREATE POLICY messages_auth_read ON messages FOR SELECT TO authenticated USING (TRUE);
        CREATE POLICY qual_runs_auth_read ON qualification_runs FOR SELECT TO authenticated USING (TRUE);
        CREATE POLICY lead_scores_auth_read ON lead_scores FOR SELECT TO authenticated USING (TRUE);
        CREATE POLICY routing_auth_read ON routing_decisions FOR SELECT TO authenticated USING (TRUE);
        CREATE POLICY reviews_auth_read ON review_tasks FOR SELECT TO authenticated USING (TRUE);
        CREATE POLICY followups_auth_read ON follow_up_jobs FOR SELECT TO authenticated USING (TRUE);
        CREATE POLICY meetings_auth_read ON meetings FOR SELECT TO authenticated USING (TRUE);
        CREATE POLICY audit_auth_read ON audit_logs FOR SELECT TO authenticated USING (TRUE);
        CREATE POLICY eval_runs_auth_read ON eval_runs FOR SELECT TO authenticated USING (TRUE);
        CREATE POLICY eval_cases_auth_read ON eval_case_results FOR SELECT TO authenticated USING (TRUE);
    END IF;
END $$;
