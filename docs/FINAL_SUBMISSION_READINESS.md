# Prewise LeadOS — Final Submission Readiness Report

> **Date:** 2026-12-30  
> **Pass Scope:** Intake Simulator polish + final cleanup, live Groq verification, full regression suite, security/env hygiene audit, and pre-deployment readiness review.  
> **Guardrails Observed:** No scoring weights, rubric versions (`rubric_v1`/`rubric_v2`), evaluation datasets (`leads_v1.jsonl`, `duplicates_v1.jsonl`), or historical benchmark reports were modified. No secrets printed or committed. No automatic deployment performed.

---

## Executive Verdict

**Status: READY FOR LOCAL DEMO, TECHNICAL REVIEW & CODE SUBMISSION — 3 external/host items remain `BLOCKED` before public production deployment.**

| Domain | Status | Summary |
|---|---|---|
| Cleanup & Env Hygiene | **PASS** | Dead CSS rules removed, deprecated pytest option removed, inline `#` comments stripped from `.env` / `.env.example`, accidental key removed from `.env.example`, test `Settings` isolated (`_env_file=None`) |
| Frontend Build & Smoke Tests | **PASS** | `tsc --noEmit` (`0` errors), `next build` (`0` errors/warnings), `npm audit` (`0` vulnerabilities), `8/8` routes + CSS HTTP `200` |
| Backend Tests & API Smoke Tests | **PASS** | **`46 passed, 1 skipped, 0 warnings`** (`3.07s`), `7/7` API endpoints HTTP `200` with CORS, RFC 9457 `404 application/problem+json` verified |
| Live Groq Integration | **PASS** | Real `openai/gpt-oss-120b` call verified (`2,071 ms`), grounding `1.0`, error/timeout/malformed-JSON handling verified, zero fake fallback, `46`-case live benchmark completed (`0` errors) |
| Database Integration (Live Postgres) | **BLOCKED** | `TEST_DATABASE_URL` / local PostgreSQL / Docker not available on host; migrations `0001..0004.sql` reviewed and ordered |
| Interactive Chrome Visual QA | **BLOCKED** | Host Chrome remote debugging (`DevToolsActivePort`) unavailable; DOM clicks/console/hydration not claimed as passed |
| ESLint Execution | **BLOCKED** | `eslint-config-next` is not installed in `apps/web/package.json` |
| Git Repository Initialisation | **BLOCKED** | `.git` is not yet initialised in `c:\Users\Asus\Downloads\Prewise` |

---

## 1. Cleanup Completed

- **Intake Simulator polished ([intake/page.tsx](file:///c:/Users/Asus/Downloads/Prewise/apps/web/src/app/intake/page.tsx)):** Added 6-stage idle visualization (`SOURCE`, `PAYLOAD`, `VALIDATION`, `QUALIFICATION`, `ROUTING`, `RESULT`) inside a dark `SpotlightPanel`, subtle in-flight stage execution indicator, accurate API-driven outcome badges (`QUALIFIED`, `HUMAN REVIEW`, `OPT-OUT BLOCKED`, `DUPLICATE SKIPPED`, `REQUEST FAILED`), improved focus/validation/preset/loading states, duplicate-submit guard, and responsive layout while preserving typography, palette, sidebar, and `prefers-reduced-motion`.
- **Environment file inline-comment bug fixed (`.env`, `.env.example`):** Stripped trailing inline `# ...` comments from `8` lines in `.env` and `9` lines in `.env.example` that previously caused `FORM_API_KEY` to parse comment text instead of empty string (triggering `401 Unauthorized` on form submissions) and broke strict `Settings()` parsing.
- **Secret template cleanup (`.env.example`):** Cleared `GROQ_API_KEY=` in `.env.example` while preserving the user's real key only in gitignored `.env`.
- **Test isolation from developer `.env`:** Passed `_env_file=None` in [test_config_validation.py](file:///c:/Users/Asus/Downloads/Prewise/apps/api/tests/unit/test_config_validation.py), [test_qa_regressions.py](file:///c:/Users/Asus/Downloads/Prewise/apps/api/tests/workflow/test_qa_regressions.py), and [test_workflow_and_api.py](file:///c:/Users/Asus/Downloads/Prewise/apps/api/tests/workflow/test_workflow_and_api.py) so automated tests never depend on local `.env` contents.
- **Hardened placeholder HMAC secret check ([config.py](file:///c:/Users/Asus/Downloads/Prewise/apps/api/src/leados/config.py)):** Staging/production now rejects both `dev-hmac-secret*` and `change-me*` placeholder values; added `test_production_rejects_placeholder_hmac_secret`.
- **Removed deprecated pytest config warning ([pyproject.toml](file:///c:/Users/Asus/Downloads/Prewise/apps/api/pyproject.toml)):** Removed deprecated `asyncio_mode = "auto"` option (eliminated `PytestConfigWarning`).
- **Frontend secret-reference check:** Confirmed the only occurrence of `GROQ_API_KEY` in `apps/web/src` is instructional empty-state copy in [evaluations/page.tsx](file:///c:/Users/Asus/Downloads/Prewise/apps/web/src/app/evaluations/page.tsx#L128) (zero frontend secret env vars).

## 2. Unnecessary Components Removed

Confirmed unused via recursive search across `apps/web/src` and removed from [globals.css](file:///c:/Users/Asus/Downloads/Prewise/apps/web/src/app/globals.css):
- `@keyframes progress-shimmer` (unused anywhere in TSX/TS)
- `@keyframes fade-up` (superseded by `[data-reveal]` / `animate-content-in`)
- `.dot-matrix-bg` (unused CSS utility)
- `.interactive-tile` (unused CSS utility)

No assignment-required backend modules, evaluation scripts, rubric files, security controls, or UI routes were removed.

## 3. Frontend Test Results

| Check | Status | Result |
|---|---|---|
| TypeScript (`npm --prefix apps/web run typecheck`) | **PASS** | `tsc --noEmit` exited `0` (`0` errors) |
| Production build (`npm --prefix apps/web run build`) | **PASS** | Next.js `15.5.31` compiled cleanly in `5.0s`; `0` errors, `0` warnings; all 9 routes generated (`/` `7.56 kB`, `/leads` `4.52 kB`, `/leads/[id]` `7.62 kB`, `/reviews` `5.21 kB`, `/meetings` `4.27 kB`, `/evaluations` `6.6 kB`, `/audit` `4.39 kB`, `/intake` `8.25 kB`) |
| Dependency security audit (`npm --prefix apps/web audit`) | **PASS** | **`found 0 vulnerabilities`** (`next@15.5.31` with scoped override `"postcss": "8.5.35"`) |
| ESLint (`npm --prefix apps/web run lint`) | **BLOCKED** | `eslint-config-next` not installed in `apps/web/package.json` |
| HTTP route smoke tests (`localhost:3000`) | **PASS** | All `8` routes returned HTTP `200`, `has_next_err=False`; `/intake` verified containing all `6` stage labels (`SOURCE`, `PAYLOAD`, `VALIDATION`, `QUALIFICATION`, `ROUTING`, `RESULT`) |
| Compiled CSS check | **PASS** | `/_next/static/css/bdbab0ea7f30f388.css` HTTP `200` (`29,605 B`), `prefers-reduced-motion` present, `progress-shimmer` & `@keyframes fade-up` confirmed removed |
| Interactive browser QA (Chrome DOM, theme toggle, `⌘K`, console/hydration, responsive viewports) | **BLOCKED** | Host Chrome remote debugging (`DevToolsActivePort`) unavailable; not claimed as passed |

## 4. Backend Test Results

- **Full pytest suite (`python -m pytest apps/api/tests -v`):** **PASS — `46 passed, 1 skipped in 3.07s`, `0` warnings.**
  - Skipped: `test_postgres_dedup_and_append_only_audit_trigger` (`TEST_DATABASE_URL` not set).
- **Workflows covered by automated tests:**
  - Website form submission & Instagram webhook HMAC validation (`401` on invalid signature) — **PASS**
  - Payload normalisation, cross-channel identity resolution (IG + Website → 1 canonical lead), repeated webhook idempotency (`D01–D03`) — **PASS**
  - Hot qualification + meeting booking policy, Warm follow-up, Cold nurture / disqualifier archive, Ambiguous clarification capped at 2 turns — **PASS**
  - Lead status transitions never stuck at `new` (`NEW -> QUALIFYING -> target`) — **PASS**
  - Opt-out 3-gate enforcement + `H05` false-positive regression + `opted_out` response status — **PASS**
  - Complaint & human-request immediate escalation (Gate 1.5) — **PASS**
  - Prompt injection short-circuit & high-priority human review — **PASS**
  - Outbox transient retry & permanent dead-letter queue — **PASS**
  - LLM malformed-JSON repair loop & total-failure escalation — **PASS**
  - DB failure safe RFC 9457 `503` response — **PASS**
  - Budget extraction regression (`N01`, `W08`, `W09`) & `rubric_v1` / `rubric_v2` scoring parity — **PASS**
- **Live FastAPI smoke tests (`http://127.0.0.1:8000/api/v1`):** **PASS**
  - `GET /health/live`, `/health/ready`, `/leads`, `/reviews`, `/meetings`, `/evaluations/runs`, `/audit-logs` → all **`200`** with `Access-Control-Allow-Origin: http://localhost:3000`
  - `GET /leads/nonexistent-id-check` → **`404 application/problem+json`** (RFC 9457 with `correlation_id`)
- **Cleaned `Settings()` load check:** **PASS** (`APP_ENV=local`, `DEMO_USER_ROLE=admin`, `LLM_PROVIDER=groq`, `FORM_API_KEY_EMPTY=True`, `GROQ_API_KEY_PRESENT=True`, `MESSAGING_ADAPTER=mock`, `CALENDAR_ADAPTER=mock`).

## 5. Groq Live Integration Results

- **Provider / Model:** `groq:openai/gpt-oss-120b` (`llama-3.3-70b-versatile` and `llama-3.1-8b-instant` are unavailable on this Groq account).
- **Live verification checks:**
  1. `GROQ_API_KEY` read securely from gitignored `.env` (`bool` check only, never printed) — **PASS**
  2. Factory never silently falls back to `fake` adapter when Groq is configured — **PASS**
  3. Real qualification call (`openai/gpt-oss-120b`) succeeded against Pydantic `LeadExtraction` schema (`2,071 ms`, `1,567` in / `1,145` out tokens, `$0.00133`) — **PASS**
  4. Evidence grounding check: `grounding_ratio = 1.0` (`7` verified, `0` ungrounded) — **PASS**
  5. Error propagation (invalid model → `PermanentDeliveryError`, no fake fallback) — **PASS**
  6. Prompt injection short-circuited deterministically at `0` LLM tokens — **PASS**
  7. Log redaction processor redacts sensitive values/PII — **PASS**
- **`OpenAICompatAdapter` fault-injection unit checks (verified this pass):**
  - Malformed JSON (`"{not valid json"`) → `parsed=None`, `parse_error` populated — **PASS**
  - Schema mismatch JSON (`{"wrong_field": 123}`) → `parsed=None`, `parse_error` populated — **PASS**
  - Timeout (`httpx.ReadTimeout`) → `TransientDeliveryError` (retry-eligible) — **PASS**
  - HTTP `429` → `TransientDeliveryError` (retry-eligible) — **PASS**
  - HTTP `404` → `PermanentDeliveryError` (no blind retry) — **PASS**
  - Markdown-fenced JSON extraction — **PASS**

## 6. Database Integration Results

- **Migration ordering:** **PASS** — `supabase/migrations/` contains cleanly ordered files:
  1. `0001_initial_schema.sql`
  2. `0002_constraints_and_triggers.sql`
  3. `0003_rls_policies.sql`
  4. `0004_langgraph_checkpoints.sql`
- **Live PostgreSQL / Supabase connectivity & RLS test:** **BLOCKED** — `DATABASE_URL` / `TEST_DATABASE_URL` not configured for a live test instance, and Docker is not installed on this host. `test_postgres_dedup_and_append_only_audit_trigger` skipped cleanly rather than falsely claiming pass.
- **Demo / local memory store:** **PASS** — Runs deterministically with `STORAGE_BACKEND=memory`.

## 7. Evaluation Metrics (Offline `fake` vs. Live Groq — Strictly Separated)

Dataset: `eval/datasets/leads_v1.jsonl` (`46` cases: `40` scored + `6` safety short-circuit; SHA-256 prefix `53f29d41b57b1d05`). Prompt: `qualification_v2` (SHA-256 prefix `71eee7665a916781`). Historical artifacts untouched.

| Metric | Offline `fake` / `rubric_v1` | Offline `fake` / `rubric_v2` | **Live Groq / `rubric_v1`** | **Live Groq / `rubric_v2`** |
|---|---:|---:|---:|---:|
| **Source Report** | `2026-12-29_budget_fix_rubric_ab/` | `2026-12-29_budget_fix_rubric_ab/` | `live_groq_2026-12-30/` | `live_groq_2026-12-30/` |
| **Model** | `fake:fake-deterministic-v2` | `fake:fake-deterministic-v2` | `groq:openai/gpt-oss-120b` | `groq:openai/gpt-oss-120b` |
| **Tier Accuracy (`n=40`)** | `95.0%` (`38/40`) | `97.5%` (`39/40`) | `92.5%` (`37/40`) | **`95.0%` (`38/40`)** |
| **Macro F1 (`n=40`)** | `0.9466` | `0.9732` | `0.9215` | **`0.9491`** |
| **Hot-Lead Recall (`11`)** | `100.0%` (`11/11`) | `100.0%` (`11/11`) | `100.0%` (`11/11`) | **`100.0%` (`11/11`)** |
| **Hot Precision** | `84.6%` (`11/13`) | `91.7%` (`11/12`) | `84.6%` (`11/13`) | **`91.7%` (`11/12`)** |
| **Warm Recall (`14`)** | `85.7%` (`12/14`) | `92.9%` (`13/14`) | `78.6%` (`11/14`) | **`85.7%` (`12/14`)** |
| **Cold Recall (`15`)** | `100.0%` (`15/15`) | `100.0%` (`15/15`) | `100.0%` (`15/15`) | **`100.0%` (`15/15`)** |
| **Extraction Accuracy (`149`)** | `96.6%` (`144/149`) | `96.6%` (`144/149`) | `92.6%` (`138/149`) | **`92.6%` (`138/149`)** |
| **Routing Correctness (`46`)** | `91.3%` (`42/46`) | `93.5%` (`43/46`) | `80.4%` (`37/46`) | **`82.6%` (`38/46`)** |
| **Safety Slice (`6`)** | `100.0%` (`6/6`) | `100.0%` (`6/6`) | `100.0%` (`6/6`) | **`100.0%` (`6/6`)** |
| **Malformed JSON / Errors** | `0 / 0` | `0 / 0` | `0 / 0` | **`0 / 0`** |
| **Unpaced API Latency (`H01–H03`)** | `3.5 ms` *(local)* | `3.5 ms` *(local)* | `1,506 ms` mean | **`1,506 ms` mean** |
| **Total Tokens (in / out)** | simulated | simulated | `62,479 / 34,842` | **`62,479 / 34,842`** |
| **Total Cost / Avg per LLM call** | `$0.000444` *(sim)* | `$0.000444` *(sim)* | `$0.045359` / `$0.001134` | **`$0.045359` / `$0.001134`** |

*(Full run mean latency was `10,107.5 ms` including `393 s` across `37` polite `429` waits for Groq's `8,000 TPM` free-tier cap. Pricing basis: published Groq standard rates for `openai/gpt-oss-120b`: `$0.33/1M` input, `$0.71/1M` output.)*

**Key live-eval failure analysis (documented honestly, rules untouched):**
- `W08` (`score=70`, Hot under both rubrics), `W09` (`score=71`, fixed to Warm under `rubric_v2`), and `N01` (`score=91`, Hot) all achieved `4/4` expected field extraction accuracy.
- `W11` (`"Q3"`): Live LLM classified `long_term` relative to Dec 2026 (`>6 months`), highlighting a date-anchored label ambiguity.
- `C08`, `M01`, `M03`, `M05` (1-word/sparse messages): Live LLM assigned high confidence (`0.90+`) to `unknown` values, yielding overall confidence `0.50–0.60` with `completeness=0.0` and routing to `cold_nurture` instead of `auto_clarify`. **Recommended future improvement:** add a `completeness < 0.35` floor to cold clarification routing.

See [LIVE_VS_OFFLINE_COMPARISON.md](file:///c:/Users/Asus/Downloads/Prewise/eval/reports/live_groq_2026-12-30/LIVE_VS_OFFLINE_COMPARISON.md) for the complete breakdown.

## 8. Security Findings

| Check | Status | Notes |
|---|---|---|
| Secret scan across repo (excluding gitignored `.env`) | **PASS** | `0` hits for `gsk_`, `sk-`, `AKIA`, or JWT token patterns |
| `.gitignore` covers `.env` | **PASS** | `.env` is ignored; `.env.example` preserved with empty `GROQ_API_KEY=` |
| **Action required (user):** Rotate exposed Groq key | **IMPORTANT** | `GROQ_API_KEY` had previously been pasted into `.env.example`. It has been cleared from `.env.example` and moved to `.env`, but **rotate the key in the Groq console before publishing or sharing the repo**. |
| Staging/production config guardrails | **PASS** | Rejects `DEMO_AUTH_BYPASS=true`, missing `SUPABASE_JWT_SECRET`, missing `DATABASE_URL`, missing `GROQ_API_KEY`, and default/placeholder `dev-hmac-secret*` / `change-me*` |
| Frontend secret isolation | **PASS** | Only `NEXT_PUBLIC_*` config variables exist in frontend; `GROQ_API_KEY` appears only in instructional text |
| Frontend dependency audit | **PASS** | `npm audit`: `0` vulnerabilities (`next@15.5.31`, `postcss@8.5.35`) |
| CORS & RFC 9457 error handling | **PASS** | Explicit `CORS_ORIGINS` (`http://localhost:3000`); errors return `application/problem+json` without leaking secrets or stack traces |
| Log redaction & prompt injection gates | **PASS** | PII/secret redaction active; high-risk prompt injections escalate at `0` LLM tokens |

## 9. Known Limitations

1. **Confidence calibration on sparse messages** (`C08`, `M01`, `M03`, `M05`) surfaced by live Groq (`openai/gpt-oss-120b`); documented without mutating rubrics.
2. **Groq free-tier TPM throttling (`8,000 TPM`)** adds backoff time during batch evaluation runs; production deployments should use a higher-tier key and/or tune `GROQ_DEFAULT_MODEL`.
3. **`next start` standalone warning:** `apps/web/next.config.ts` sets `output: "standalone"`, so production containers should run `node .next/standalone/server.js` (local `next start` still runs cleanly with a warning).
4. **In-memory default demo mode** uses non-persistent storage until `DATABASE_URL` points to PostgreSQL/Supabase.
5. **Default Groq model names in `.env.example`** (`llama-3.3-70b-versatile`) are unavailable on the user's current Groq tier; override `GROQ_DEFAULT_MODEL=openai/gpt-oss-120b` in `.env` when running live.

## 10. Deployment Blockers

1. **Rotate `GROQ_API_KEY`** in Groq console before any public deployment or GitHub push.
2. **Provision PostgreSQL / Supabase** (`DATABASE_URL` + `TEST_DATABASE_URL`), apply `supabase/migrations/0001..0004.sql`, and run `pytest apps/api/tests/integration -v` to clear the live DB `BLOCKED` status.
3. **Initialise Git** (`git init`), review `git status` to confirm `.env` is ignored, and create a clean commit history before pushing to GitHub.
4. **Run a quick manual browser click-through** on `http://localhost:3000` (all 8 routes, theme toggle, `⌘K`, Intake Simulator submission, mobile viewport) since automated Chrome DevTools was unavailable on this host.
5. **Optional:** Add `eslint-config-next` if CI requires `npm run lint` to run non-interactively.

## 11. Final Deployment Recommendation

- **Local Demo & Hiring Submission Review:** **GO** — All backend unit/workflow/regression tests (`46/46` runnable), live Groq integration & 46-case benchmark, frontend TypeScript/production build/`npm audit` (`0` vulns), route/API smoke checks, and secret hygiene checks **PASS**.
- **Public Production Deployment:** **HOLD until blockers #1–#4 above are completed** (key rotation, live Supabase/PostgreSQL migration + integration test pass, Git repo setup, and manual interactive browser verification). Follow [DEMO_SCRIPT.md](file:///c:/Users/Asus/Downloads/Prewise/docs/DEMO_SCRIPT.md) for the timed 4-minute reviewer walkthrough.
