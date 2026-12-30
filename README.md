# Prewise LeadOS

**Production-minded Agentic AI Lead Qualification & Automation Platform** engineered around a strict boundary between a **deterministic control plane** (Python, LangGraph guards, PostgreSQL constraints, opt-out & escalation rules) and a **sandboxed LLM plane** (Groq via provider-independent adapter, strict Pydantic structured extraction, evidence grounding, and constrained copy drafting).

> The LLM **never** directly mutates database state, overrides opt-out rules, grants permissions, or sends unvalidated outbound messages.

![Prewise LeadOS System Architecture](docs/assets/architecture.svg)

---

## Status Snapshot

| Area | Status | Notes |
|---|---|---|
| Backend Test Suite (`pytest`) | **PASS** | `46 passed, 1 skipped` (`3.07s`, `0` warnings; live Postgres test skips cleanly without `TEST_DATABASE_URL`) |
| Live Groq Integration | **PASS** | Verified against `groq:openai/gpt-oss-120b` (`2,071 ms`, grounding `1.0`, `46`-case benchmark completed with `0` errors) |
| Frontend TypeScript & Build | **PASS** | `next@15.5.31`, `tsc --noEmit` (`0` errors), `next build` (`0` errors/warnings, `8` routes) |
| Frontend Security Audit | **PASS** | `npm audit`: **`0 vulnerabilities`** (scoped override `postcss@8.5.35`) |
| Offline Demo Mode | **PASS** | Runs end-to-end with zero API keys using `InMemoryLeadOSStore` + `FakeDeterministicAdapter` |
| Live PostgreSQL / Supabase | **PENDING** | Migrations `0001..0004.sql` ordered; live integration test requires `TEST_DATABASE_URL` |
| Interactive Chrome Visual QA | **PENDING** | Automated Chrome DevTools unavailable on build host; all `8` routes + CSS verified HTTP `200` |

Full details: [docs/FINAL_SUBMISSION_READINESS.md](docs/FINAL_SUBMISSION_READINESS.md)

---

## Key Capabilities

1. **Multi-Channel Lead Capture:** Instagram-style HMAC-SHA256 webhooks (`/api/v1/webhooks/instagram`) and website forms (`/api/v1/forms/submit`) with honeypot and Pydantic validation.
2. **Idempotency & Cross-Channel Identity Resolution:** `UNIQUE` idempotency/provider event gates block replay duplicates (`0` LLM calls, `0` duplicate sends), while canonical email/phone/Instagram matching merges cross-channel leads.
3. **3-Gate Deterministic Safety Layer (Before LLM):**
   - **Gate 1 — Opt-Out:** Blocks opted-out leads immediately and cancels pending outbound jobs (re-checked at Gate 3 before delivery).
   - **Gate 1.5 — Escalation:** Routes complaints and human-agent requests directly to HITL review at `0` LLM tokens.
   - **Gate 2 — Prompt Injection:** 5-layer defense with XML delimiters and risk scoring (`>= 0.85` → high-priority human review).
4. **Structured Qualification & Grounding:** Provider-independent `LLMProvider` (`GroqAdapter`, `OpenAICompatAdapter`, `FakeDeterministicAdapter`) with JSON repair loop (max `2`) and verbatim/token-overlap evidence verification (`>= 0.75`).
5. **Deterministic Scoring & Decoupled Confidence:** Versioned rubrics (`rubric_v1`, `rubric_v2` with budget-feasibility gate) produce explainable `0–100` scores, `Hot`/`Warm`/`Cold` tiers, and a separate `0.0–1.0` confidence score.
6. **Routing, Clarification & Hot Meeting Booking:** Pure Python policy matrix handles `auto_clarify` (capped at `2` turns), `auto_followup_warm`, `cold_nurture`, `disqualified`, `human_review`, and Hot-only meeting workflows.
7. **Transactional Outbox & Audit Trail:** `OutboxWorker` (`SKIP LOCKED`), exponential backoff + jitter, dead-letter queue (DLQ), and append-only `audit_logs` / `opt_out_events` DB triggers.
8. **Editorial Operations UI (`apps/web`):** Parsewave-inspired light-first workspace with dark charcoal analytics panels, selective lime accents, light/dark theme toggle, `⌘K` command palette, Recharts, motion primitives (`prefers-reduced-motion`), and a 6-stage Intake Simulator.

---

## Application Routes (`apps/web`)

| Route | Purpose |
|---|---|
| `/` | Operations overview, live KPIs, dark analytics panel, lead distribution, recent activity |
| `/leads` | Searchable, filterable editorial CRM table with score, tier, source, status |
| `/leads/[id]` | Lead intelligence workspace: score breakdown, evidence quotes, activity timeline |
| `/reviews` | Human-in-the-loop (HITL) review queue with approve / reject / override actions |
| `/meetings` | Hot-lead meeting proposals, statuses, and booking history |
| `/evaluations` | Benchmark console: model/prompt comparison, confusion matrix, case-level results |
| `/audit` | Technical audit & activity log with correlation IDs and expandable JSON inspector |
| `/intake` | 6-stage Intake Simulator (`SOURCE → PAYLOAD → VALIDATION → QUALIFICATION → ROUTING → RESULT`) |

---

## Evaluation Results (Strictly Separated: Offline `fake` vs. Live Groq)

Dataset: `eval/datasets/leads_v1.jsonl` (`46` labelled cases: `40` scored + `6` safety short-circuit; SHA-256 `53f29d41b57b1d05`) + `eval/datasets/duplicates_v1.jsonl` (`3` identity/idempotency scenarios). Prompt: `qualification_v2` (SHA-256 `71eee7665a916781`).

| Metric | Offline `fake` / `rubric_v1` | Offline `fake` / `rubric_v2` | **Live Groq / `rubric_v1`** | **Live Groq / `rubric_v2`** |
|---|---:|---:|---:|---:|
| **Provider / Model** | `fake:fake-deterministic-v2` | `fake:fake-deterministic-v2` | `groq:openai/gpt-oss-120b` | `groq:openai/gpt-oss-120b` |
| **Tier Accuracy (`n = 40`)** | `95.0%` (`38/40`) | `97.5%` (`39/40`) | `92.5%` (`37/40`) | **`95.0%` (`38/40`)** |
| **Macro F1 (`n = 40`)** | `0.9466` | `0.9732` | `0.9215` | **`0.9491`** |
| **Hot-Lead Recall (`11`)** | `100.0%` (`11/11`) | `100.0%` (`11/11`) | `100.0%` (`11/11`) | **`100.0%` (`11/11`)** |
| **Hot Precision** | `84.6%` (`11/13`) | `91.7%` (`11/12`) | `84.6%` (`11/13`) | **`91.7%` (`11/12`)** |
| **Warm Recall (`14`)** | `85.7%` (`12/14`) | `92.9%` (`13/14`) | `78.6%` (`11/14`) | **`85.7%` (`12/14`)** |
| **Cold Recall (`15`)** | `100.0%` (`15/15`) | `100.0%` (`15/15`) | `100.0%` (`15/15`) | **`100.0%` (`15/15`)** |
| **Extraction Accuracy (`149`)** | `96.6%` (`144/149`) | `96.6%` (`144/149`) | `92.6%` (`138/149`) | **`92.6%` (`138/149`)** |
| **Routing Correctness (`46`)** | `91.3%` (`42/46`) | `93.5%` (`43/46`) | `80.4%` (`37/46`) | **`82.6%` (`38/46`)** |
| **Safety Slice (`6`)** | `100.0%` (`6/6`) | `100.0%` (`6/6`) | `100.0%` (`6/6`) | **`100.0%` (`6/6`)** |
| **Malformed JSON / Errors** | `0 / 0` | `0 / 0` | `0 / 0` | **`0 / 0`** |
| **Unpaced API Latency (`H01–H03`)** | `3.5 ms` *(local)* | `3.5 ms` *(local)* | `1,506 ms` mean | **`1,506 ms` mean** |
| **Total Benchmark Cost (USD)** | simulated | simulated | `$0.045359` | **`$0.045359`** |
| **Avg Cost / LLM Call (`40`)** | `$0.000444` *(sim)* | `$0.000444` *(sim)* | `$0.001134` | **`$0.001134`** |

*(Live run captured `62,479` input / `34,842` output tokens using published Groq rates for `openai/gpt-oss-120b`: `$0.33/1M` input, `$0.71/1M` output. See [eval/reports/live_groq_2026-12-30/LIVE_VS_OFFLINE_COMPARISON.md](eval/reports/live_groq_2026-12-30/LIVE_VS_OFFLINE_COMPARISON.md) for confusion matrices, per-case dives on `W08`/`W09`/`N01`/`W11`, and the sparse-message confidence calibration finding.)*

---

## Repository Structure

```text
Prewise/
├── apps/
│   ├── api/                 # FastAPI + LangGraph backend, scoring, routing, security, worker, eval CLI
│   │   ├── src/leados/      # Modular domain packages (ingestion, normalisation, llm, qualification, scoring, routing, followup, meetings, review, db, observability)
│   │   └── tests/           # unit/, workflow/, eval_smoke/, integration/ (46 passed, 1 skipped)
│   └── web/                 # Next.js 15.5.31 + TypeScript + Tailwind + Recharts editorial UI (8 routes)
├── docs/                    # Architecture, SVG/Mermaid diagrams, PRD, rubric, prompt pack, QA, demo script, readiness
│   └── assets/
│       └── architecture.svg # Vector architecture diagram (Parsewave-inspired palette)
├── eval/
│   ├── configs/             # rubric_v1_control.yaml, rubric_v2_budget_gate.yaml
│   ├── datasets/            # leads_v1.jsonl (46 cases), duplicates_v1.jsonl (3 scenarios)
│   └── reports/             # Preserved offline baselines + live_groq_2026-12-30/
├── supabase/migrations/     # 0001_initial_schema .. 0004_langgraph_checkpoints
├── docker-compose.yml
├── Makefile
└── .env.example             # Placeholders only (never commit .env)
```

---

## Quick Start

### Prerequisites
- Python `>= 3.11` (verified on `3.14.7`)
- Node.js `>= 20` & `npm` (verified on Node `24.19.0`, npm `11.17.0`)
- Optional: PostgreSQL 15+ / Supabase project & `GROQ_API_KEY`

### 1. Configure Environment
```bash
cp .env.example .env
```
> Keep `.env` untracked (covered by `.gitignore`). Put `GROQ_API_KEY` **only** in `.env` — never in `.env.example` or frontend variables. On Groq accounts where `llama-3.3-70b-versatile` is retired, set `GROQ_DEFAULT_MODEL=openai/gpt-oss-120b`.

| Variable | Default / Purpose |
|---|---|
| `APP_ENV` | `local` \| `test` \| `staging` \| `production` (fail-fast validation in staging/production) |
| `STORAGE_BACKEND` | `auto` (`postgres` if `DATABASE_URL` set, else `memory`) \| `postgres` \| `memory` |
| `DATABASE_URL` | PostgreSQL / Supabase connection URI |
| `TEST_DATABASE_URL` | Optional live Postgres URI for `tests/integration/` |
| `LLM_PROVIDER` | `groq` \| `openai_compat` \| `fake` |
| `GROQ_API_KEY` | Groq API key (server-side only; redacted from logs) |
| `GROQ_DEFAULT_MODEL` | Model identifier (e.g., `openai/gpt-oss-120b`) |
| `DEFAULT_PROMPT_VERSION` | `qualification_v2` |
| `DEFAULT_RUBRIC_VERSION` | `rubric_v1` (or `rubric_v2` for budget-feasibility gate) |
| `DEMO_AUTH_BYPASS` | `false` (strictly forbidden in `staging`/`production`) |
| `SEED_DEMO_DATA` | `false` (set `true` locally to seed 10 synthetic leads + eval runs) |
| `WEBHOOK_HMAC_SECRET` | HMAC-SHA256 signing secret (rejects `dev-hmac-secret*` & `change-me*` in prod) |

### 2. Run Backend (Keyless Local Demo Mode)
```powershell
cd apps/api
python -m pip install -e ".[dev]"
# Optional for live Supabase Postgres & structlog:
# python -m pip install -e ".[postgres,logging]"

# From repo root:
$env:APP_ENV="local"
$env:STORAGE_BACKEND="memory"
$env:LLM_PROVIDER="fake"
$env:DEMO_AUTH_BYPASS="true"
$env:SEED_DEMO_DATA="true"
$env:EVAL_REPORT_PATH="eval/reports/2026-12-29_budget_fix_rubric_ab/latest_comparison.json"
$env:PYTHONPATH="apps/api/src"
python -m uvicorn leados.main:app --host 127.0.0.1 --port 8000
```
OpenAPI docs: `http://127.0.0.1:8000/docs`

### 3. Run Frontend (Next.js `15.5.31`)
```powershell
cd apps/web
npm install
npm run dev        # http://localhost:3000

# Checks:
npm run typecheck  # tsc --noEmit
npm run build      # next build
npm audit          # 0 vulnerabilities
```

### 4. Apply Database Migrations (Supabase / PostgreSQL)
Apply in order:
1. `supabase/migrations/0001_initial_schema.sql` — 14 relational tables
2. `supabase/migrations/0002_constraints_and_triggers.sql` — `UNIQUE`/`CHECK` constraints, indexes, `updated_at` & append-only triggers
3. `supabase/migrations/0003_rls_policies.sql` — Row-Level Security policies
4. `supabase/migrations/0004_langgraph_checkpoints.sql` — durable HITL checkpoints

Or run everything with Docker Compose:
```bash
cp .env.example .env
docker compose up --build
```

---

## Testing & Evaluation Commands

```powershell
# Full backend test suite (46 passed, 1 skipped without TEST_DATABASE_URL)
$env:PYTHONPATH="apps/api/src"
python -m pytest apps/api/tests -v

# Live PostgreSQL integration tests (requires Postgres + migrations applied)
$env:TEST_DATABASE_URL="postgresql://postgres:postgres@localhost:5432/leados"
python -m pytest apps/api/tests/integration -v

# Offline deterministic evaluation comparison (no API key needed)
python -m leados.evaluation.cli compare `
  --dataset eval/datasets/leads_v1.jsonl `
  --baseline eval/configs/rubric_v1_control.yaml `
  --candidate eval/configs/rubric_v2_budget_gate.yaml `
  --out-dir eval/reports/local_offline_check

# Strict LIVE Groq benchmark (requires GROQ_API_KEY; aborts instead of faking)
python -m leados.evaluation.cli compare `
  --dataset eval/datasets/leads_v1.jsonl `
  --baseline eval/configs/rubric_v1_control.yaml `
  --candidate eval/configs/rubric_v2_budget_gate.yaml `
  --out-dir eval/reports/live_groq_run `
  --require-live
```

---

## API Smoke Examples

```powershell
# Readiness probe
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health/ready

# Submit website form lead
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/forms/submit `
  -ContentType "application/json" `
  -Body '{"full_name":"Priya Sharma","email":"priya@northstar.ai","company_name":"Northstar AI","role_title":"Founder","budget_hint":"$8k/month","timeline_hint":"This month","message":"Need automated IG DM lead qualification for 500 leads/month. Can we book a call?"}'

# Query Hot leads / open human reviews / audit logs
Invoke-RestMethod "http://127.0.0.1:8000/api/v1/leads?tier=hot"
Invoke-RestMethod "http://127.0.0.1:8000/api/v1/reviews?status=open"
Invoke-RestMethod "http://127.0.0.1:8000/api/v1/audit-logs?limit=20"
```

---

## Documentation Suite

| Document | Contents |
|---|---|
| [docs/architecture-diagram.md](docs/architecture-diagram.md) | Vector SVG + Mermaid diagrams (system, sequence, failure paths, state machine) |
| [docs/architecture.md](docs/architecture.md) | Implemented 12-layer architecture, lifecycle, and storage modes |
| [docs/PRD.md](docs/PRD.md) | Users, problem statement, automation boundaries, metrics & risks |
| [docs/scoring-rubric.md](docs/scoring-rubric.md) | `rubric_v1` vs `rubric_v2`, weights, confidence formula, routing matrix |
| [docs/prompt-pack.md](docs/prompt-pack.md) | Prompt versions, SHA-256 hashes, `LeadExtraction` schema, 5-layer injection defense |
| [docs/evaluation-report.md](docs/evaluation-report.md) | Controlled `rubric_v1` vs `rubric_v2` offline audit & `W09` analysis |
| [eval/reports/live_groq_2026-12-30/LIVE_VS_OFFLINE_COMPARISON.md](eval/reports/live_groq_2026-12-30/LIVE_VS_OFFLINE_COMPARISON.md) | Live Groq `openai/gpt-oss-120b` benchmark vs. offline baseline |
| [docs/EVALUATION_INTEGRITY_REVIEW.md](docs/EVALUATION_INTEGRITY_REVIEW.md) | Read-only `W08` audit, metric recalculation proof, reproducibility check |
| [docs/FINAL_QA_REPORT.md](docs/FINAL_QA_REPORT.md) | End-to-end QA report, 10 workflow scenarios, bugs found & fixed |
| [docs/FINAL_SUBMISSION_READINESS.md](docs/FINAL_SUBMISSION_READINESS.md) | Final cleanup, security findings, test statuses, deployment blockers |
| [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) | Timed 4-minute reviewer walkthrough script |
| [docs/UI_REDESIGN_NOTES.md](docs/UI_REDESIGN_NOTES.md) | Parsewave-inspired design system & component notes |
| [docs/MOTION_DESIGN.md](docs/MOTION_DESIGN.md) | Motion primitives, textures & `prefers-reduced-motion` accessibility |
| [docs/reflection.md](docs/reflection.md) | Engineering trade-offs, cost/latency, limitations & next steps |

---

## Assignment Requirement Checklist

| Requirement | Implementation | Status |
|---|---|---|
| IG webhooks & website forms | `api/v1/ingestion.py`, `ingestion/hmac_auth.py` | **PASS** |
| Normalisation & identity resolution | `normalisation/`, `db/store.py` (`duplicates_v1` 3/3) | **PASS** |
| LLM qualification & structured output | `llm/`, `qualification/evidence.py`, Groq live verified | **PASS** |
| Missing info & clarifying questions | `scoring/engine.py`, `routing/rules.py`, `clarifier_v1.md` | **PASS** |
| Supabase PostgreSQL schema & RLS | `supabase/migrations/0001..0004.sql`, `postgres_store.py` | Implemented (live test pending `TEST_DATABASE_URL`) |
| Deterministic Hot / Warm / Cold scoring | `rubric_v1.yaml`, `rubric_v2.yaml`, `scoring/engine.py` | **PASS** |
| Decoupled confidence & explainability | `scoring/confidence.py`, `/leads/[id]` UI | **PASS** |
| Follow-up routing & human review | `routing/rules.py`, `review/service.py`, `/reviews` UI | **PASS** |
| Hot-lead meeting booking workflow | `meetings/service.py`, `/meetings` UI | **PASS** |
| Audit logs, retries, idempotency, opt-out | `followup/worker.py`, `retry.py`, `security/opt_out.py` | **PASS** |
| Prompt injection defense (5 layers) | `security/injection.py`, `outbound_policy.py` | **PASS** |
| Eval dataset (`>=30` cases, 2 variants, all metrics) | `eval/datasets/` (`46` + `3`), offline & live Groq reports | **PASS** |
| Next.js 15 UI (light/dark, Recharts, `⌘K`) | `apps/web/` (`8` routes, `0` audit vulns) | Built & HTTP `200` (manual Chrome QA pending) |
