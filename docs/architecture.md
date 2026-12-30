# Prewise LeadOS — Architecture & Implementation Overview

> **Document status:** Reflects the **actual implemented codebase** (`apps/api`, `apps/web`, `supabase/migrations`, `eval`), not planned-only features.

---

## 1. Core Architectural Principle

Prewise LeadOS separates **probabilistic inference** from **deterministic control**:

- **Probabilistic LLM plane (`apps/api/src/leados/llm/`, `qualification/`):** Reads untrusted inbound messages wrapped in `<untrusted_lead_message>` delimiters, extracts typed requirements (`LeadExtraction`, `extra="forbid"`), and drafts constrained copy (clarifying questions / warm follow-ups). The LLM has **zero bound tools** for database writes, HTTP calls, messaging, or calendar booking.
- **Deterministic control plane (`security/`, `normalisation/`, `scoring/`, `routing/`, `orchestration/`, `followup/`, `meetings/`, `review/`, `db/`):** Governs HMAC verification, idempotency, identity resolution, opt-out enforcement (3 gates), complaint/human escalation, prompt-injection scanning, evidence grounding, 0–100 scoring, 0.00–1.00 confidence calculation, routing permissions, state transitions, transactional outbox retries/DLQ, and append-only audit logging.

---

## 2. Implemented Layers

| Layer | Implemented Module(s) | Responsibility |
|---|---|---|
| **1. API & Ingestion** | `api/v1/ingestion.py`, `api/v1/crm.py`, `api/v1/ops.py`, `api/deps.py`, `api/errors.py`, `ingestion/hmac_auth.py` | FastAPI `/api/v1` surface; Meta-style hub verify + constant-time `X-Hub-Signature-256` HMAC check; website form Pydantic validation + honeypot trap; Supabase JWT/RBAC (`admin`, `reviewer`, `viewer`) with `DEMO_AUTH_BYPASS` restricted to `local`/`test`; RFC 9457 Problem Details incl. safe `503`/`500` catch-all. |
| **2. Normalisation & Identity** | `normalisation/schemas.py`, `normalisation/normaliser.py` | Parses Meta `entry[].messaging[]`, simplified IG payloads, and website forms into `NormalisedEvent`; lowercases/validates email, normalises phone, extracts `IdentityKey`s (`email`, `phone`, `instagram_id`). |
| **3. Security Guardrails** | `security/opt_out.py`, `security/escalation.py`, `security/injection.py`, `security/outbound_policy.py` | Word-boundary-aware opt-out matcher (avoids B2B false positives like `"opt-out handling"`); deterministic complaint/human-request detector; regex/pattern prompt-injection scanner + XML delimiter isolation; outbound message validator blocking prompt leaks, unapproved URLs, discounts, and secret patterns. |
| **4. Orchestration (LangGraph)** | `orchestration/state.py`, `orchestration/workflow.py`, `orchestration/runner.py` | Compiled `StateGraph` (`LeadOSState`) executing: `check_opt_out` → `opt_out_block` \| `check_escalation` → `scan_injection` → `injection_escalate` \| `llm_extract` (bounded repair loop, `max=2`) → `score_and_route` → `draft_clarification` / `draft_warm_followup` / `prepare_hot_meeting` → `policy_fallback` \| `persist`. |
| **5. LLM Abstraction** | `llm/base.py`, `llm/registry.py`, `llm/factory.py`, `llm/adapters/` | `LLMProvider` Protocol implemented by `GroqAdapter` (OpenAI-compatible `/chat/completions`), `OpenAICompatAdapter`, and `FakeDeterministicAdapter` (honestly tagged `provider="fake"` when `GROQ_API_KEY` is absent). SHA-256 hashed prompt files under `llm/prompts/`. |
| **6. Evidence Grounding** | `qualification/evidence.py` | Checks extracted `evidence_quotes` against raw inbound + recent history text (normalised substring or token-overlap `>= 0.75`); produces `grounding_ratio` and `ungrounded_fields`. |
| **7. Scoring & Confidence** | `scoring/engine.py`, `scoring/confidence.py`, `scoring/rubrics/rubric_v1.yaml`, `rubric_v2.yaml` | Pure Python 0–100 rubric scoring, disqualifier caps (`spam_or_bot`/`job_seeker`/`student_project`/`vendor_pitch` → cap `15`; `explicit_no_budget` → cap `35`), optional budget feasibility gate (`rubric_v2`), decoupled 0–1 confidence score, and structured factor breakdown. |
| **8. Business Rules & Routing** | `routing/rules.py`, `routing/transitions.py` | Pure Python policy matrix mapping opt-out, injection, extraction failure, disqualifiers, tier, confidence, and clarification turn count (`max=2`) to one of 7 `RouteAction` values; enforced lead state transition graph. |
| **9. CRM & Database Layer** | `db/store.py`, `db/postgres_store.py`, `supabase/migrations/0001..0004.sql` | Dual `LeadOSStore` implementations: `PostgresLeadOSStore` (live PostgreSQL / Supabase via `psycopg2-binary`, `ON CONFLICT DO NOTHING`, `FOR UPDATE SKIP LOCKED`, `FOR SHARE` opt-out gate, optimistic `version` check) and `InMemoryLeadOSStore` (enforcing the same invariants for keyless local dev & tests). |
| **10. Follow-up & Meetings** | `followup/worker.py`, `followup/retry.py`, `followup/channels.py`, `meetings/service.py` | Transactional outbox worker with atomic Gate-3 opt-out check, policy re-check, transient vs. permanent error taxonomy, bounded exponential backoff + jitter, stale-lock recovery, DLQ + review task creation; Hot-only policy-gated meeting proposals and idempotent confirmation. Both adapters default to structured `MockChannelAdapter` / `MockCalendarAdapter`. |
| **11. Human Review** | `review/service.py` | Open SLA-prioritised queue supporting approve (with optional edited message re-validated by policy), reject, and audited tier override (mandatory `override_reason`, never bypasses opt-out). |
| **12. Observability & Eval** | `observability/logging.py`, `observability/pricing.py`, `evaluation/metrics.py`, `evaluation/runner.py`, `evaluation/cli.py` | Correlation IDs, PII-redacted JSON logging (`structlog` when installed, stdlib JSON fallback otherwise), per-model pricing table, offline/live eval harness with `--require-live` guard, `dataset_sha256`, `timestamp_utc`, per-case tokens/retries, and markdown/JSON report generation. |

---

## 3. End-to-End Request Lifecycle

1. **Ingress:** Client submits `POST /api/v1/webhooks/instagram` (verified via raw-body HMAC-SHA256) or `POST /api/v1/forms/submit` (Pydantic-validated + honeypot).
2. **Idempotency gate:** `record_inbound_event` inserts with `UNIQUE(idempotency_key)` and partial `UNIQUE(provider_event_id)`. Duplicates immediately return `200 OK` (`status: "duplicate"`) with zero LLM calls and zero outbound messages.
3. **Identity resolution:** `resolve_or_create_lead` matches normalised `(identity_type, identity_value)` (`email`, `phone`, `instagram_id`) to merge cross-channel leads into one canonical CRM record, then appends the inbound message and `lead.created` / `lead.inbound_received` audit event.
4. **LangGraph execution:** Runs with **no database transaction held open during LLM calls**.
   - **Gate 1 (`opt_out`):** Hard-blocks contact and cancels queued jobs (`final_status="opted_out"`).
   - **Gate 1.5 (`escalation`):** Complaints or human-agent requests immediately create a high-priority `review_task` (`complaint` / `human_requested`) and skip automated outreach.
   - **Gate 2 (`injection`):** `injection_risk_score >= 0.85` immediately escalates to `review_task` (`injection_alert`).
   - **Extraction:** Calls `LLMProvider.generate_structured` with `LeadExtraction` schema (`temperature=0.0`); malformed JSON or exceptions retry up to `max_repair_attempts` (`2`). Exhaustion escalates to `retry_exhausted` review task.
   - **Deterministic scoring & routing:** Computes score, tier, decoupled confidence, explanation, and `RouteAction`.
   - **Draft & policy check:** Clarifier / warm follow-up / Hot meeting booking message passes `validate_outbound_message`; any violation falls back to `human_review` (`policy_violation`).
5. **Atomic persistence:** Writes `qualification_runs`, `lead_scores`, `routing_decisions`, optimistic-locked `leads` update, optional `review_tasks` + `workflow_checkpoints` or `meetings` + `follow_up_jobs` outbox row, append-only `audit_logs`, and marks `inbound_events` `completed`.
6. **Outbox dispatch:** `OutboxWorker` claims due/stale-locked jobs, re-checks `opt_out` (Gate 3), validates outbound policy, dispatches via `ChannelAdapter`, logs outbound message + audit event, or schedules bounded retry / moves permanent failures to `dlq` + creates a `retry_exhausted` review task.

---

## 4. Storage Modes & Current Verification Scope

- **`InMemoryLeadOSStore` (default when `DATABASE_URL` is unset or `STORAGE_BACKEND=memory`):** Verified by `44` passing unit, workflow, and API tests plus local server smoke checks.
- **`PostgresLeadOSStore` (`DATABASE_URL` set):** Code and SQL migrations (`0001`–`0004`) are implemented; **live PostgreSQL integration testing is pending** a configured `TEST_DATABASE_URL` (test is skipped cleanly locally).
- **Frontend (`apps/web/`):** Next.js `15.5.31` (with scoped `postcss@8.5.35` override), TypeScript, Tailwind CSS, Recharts, Lucide. Calls FastAPI exclusively; never holds DB service keys. `npm audit`: `0 vulnerabilities`, `tsc --noEmit`: `0 errors`, `next build`: `0 errors / 0 warnings`, HTTP smoke checks: `200 OK` on all 8 routes. Live Chrome interactive verification is pending Chrome remote debugging access.
