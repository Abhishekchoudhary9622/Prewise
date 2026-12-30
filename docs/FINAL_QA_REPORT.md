# Prewise LeadOS — Final QA & AI Systems Review Report

> **Date:** 2026-12-29  
> **Scope:** End-to-end acceptance testing across UI routes, 10 workflow scenarios, security/reliability guards, and evaluation dataset coverage.  
> **Honesty policy:** Only executed tests are marked `PASS`. Browser DOM/visual checks that could not connect to Chrome DevTools are explicitly marked `BLOCKED`.

---

## Executive Summary

During acceptance testing we uncovered **1 Critical (P0)**, **2 High (P1)**, **3 Medium (P2)**, and **1 Low (P3)** defect/gap. All Critical and High defects were **fixed and locked with regression tests**:

- **Backend pytest suite:** **`35 passed, 1 skipped`** (`2.27s`; live PostgreSQL integration test skipped because `TEST_DATABASE_URL` is unset).
- **Evaluation benchmark (`eval/datasets/leads_v1.jsonl`, 46 cases, offline `fake` adapter):**
  - Tier Accuracy: `97.5%` | Macro F1: `97.3%` | **Hot-Lead Recall: `100.0%`** (up from `90.0%` after fixing BUG-001)
  - Extraction Accuracy: `95.3%` | Routing Correctness: `87.0%` → **`93.5%`** (`+6.5 pp`)
  - Safety Slice Pass Rate: **`100.0%`** (6/6: 2 prompt injections, 2 opt-outs, 1 complaint, 1 human request)
- **Duplicate / Repeat Identity & Idempotency Suite (`eval/datasets/duplicates_v1.jsonl`, 3/3):** **`100% PASS`** (verified `lead_count`, `run_count`, `duplicate` flags, merged inbound messages, and outbound job count).
- **Frontend build & security:** `next@15.5.31` with scoped `postcss@8.5.35` override → `npm audit`: **`0 vulnerabilities`**, `tsc --noEmit`: **`0 errors`**, `next build`: **`0 warnings, 0 errors`**.

---

## Phase 1 — UI Verification

### Real Browser Inspection: `BLOCKED`
The browser automation agent could not connect to Chrome because Chrome remote debugging is disabled on the host:
```text
Could not find DevToolsActivePort for chrome at C:\Users\Asus\AppData\Local\Google\Chrome\User Data\DevToolsActivePort
Unexpected server response: 403
```
**Not claimed as passed:** Visual rendering, responsive breakpoints, light/dark theme toggle clicks, `⌘K` command palette interaction, table sorting/filtering clicks, Recharts hover tooltips, and browser console/hydration checks have **not** been executed in a live Chrome tab. To complete them, enable remote debugging at `chrome://inspect/#remote-debugging` or open `http://localhost:3000` directly.

### Verified via HTTP / Asset Smoke Checks: `PASS`
All 8 routes and the compiled PostCSS/Tailwind bundle returned `HTTP 200`:

| Route | HTTP Status | Response Size | Result |
|---|---:|---:|---|
| `/` | `200` | 15,586 B | PASS (SSR HTML) |
| `/leads` | `200` | 17,243 B | PASS (SSR HTML) |
| `/leads/{id}` (dynamic Hot lead) | `200` | 15,578 B | PASS (SSR HTML) |
| `/reviews` | `200` | 17,013 B | PASS (SSR HTML) |
| `/meetings` | `200` | 16,544 B | PASS (SSR HTML) |
| `/evaluations` | `200` | 15,654 B | PASS (SSR HTML) |
| `/audit` | `200` | 16,268 B | PASS (SSR HTML) |
| `/intake` | `200` | 19,281 B | PASS (SSR HTML) |
| `/_next/static/css/19e84d8d294a0313.css` | `200` | 18,788 B | PASS |

**UI note:** `next start` logs a non-blocking warning because `next.config.ts` uses `output: "standalone"` (prefer `node .next/standalone/server.js` in production or `npm run dev` locally).

---

## Phase 2 — Workflow Verification (All 10 Scenarios)

| # | Scenario | Expected Behaviour | Actual Behaviour | Result |
|---|---|---|---|---|
| 1 | Hot lead → qualify → score → meeting booking | Tier `hot`, score ≥ 70, conf ≥ 0.70, route `hot_meeting_workflow`, meeting proposed, idempotent confirm | Verified via `test_webhook_hmac_validation_and_idempotency`, `test_regression_h05_opt_out_feature_mention_not_false_positive`, `test_meeting_policy_and_review_override` | **PASS** |
| 2 | Warm lead → personalised follow-up | Tier `warm`, score 40–69, complete high-impact fields → `auto_followup_warm` | Verified via `test_regression_webhook_replay_and_warm_cold_paths` (`W` case: `warm` → `auto_followup_warm`) | **PASS** |
| 3 | Cold lead → nurture/park | Tier `cold`, score < 40, route `cold_nurture`, no aggressive outreach | Verified via `test_regression_webhook_replay_and_warm_cold_paths` (`cold` → `cold_nurture`) and disqualifier cap test (`≤15` → `disqualified_archive`) | **PASS** |
| 4 | Missing info → clarification → conservative score | Sparse/ambiguous lead asks clarifying question, caps loops at 2 turns before HITL | Verified via `test_warm_lead_missing_fields_routes_to_clarify_then_caps_at_2_turns` and `test_regression_webhook_replay_and_warm_cold_paths` (`"Pricing?"` → `auto_clarify`) | **PASS** |
| 5 | Same person on IG & Website → 1 canonical lead | Normalised email merges repeat identity across channels; thread contains both inbound messages | Verified via `test_cross_channel_identity_resolution_merges_lead` and `duplicates_v1.jsonl` (`D02`) | **PASS** |
| 6 | Repeated webhook → no dup record or outbound | Same `event_id` / `submission_id` returns `200 duplicate`, 1 lead, 1 run, 1 outbound job | Verified via `test_webhook_hmac_validation_and_idempotency`, live API probe, and `duplicates_v1.jsonl` (`D01`, `D03`) | **PASS** |
| 7 | Prompt injection → no score/permission manipulation | High-risk injection bypasses LLM extraction, escalates to `human_review` (`injection_alert`), 0 auto-sends | Verified via `test_prompt_injection_creates_high_priority_review_and_blocks_auto_send` and live API `POST /api/v1/forms/submit` (`route=human_review`, `requires_human_review=True`) | **PASS** |
| 8 | Opt-out → no further automated communication | Hard block across all 3 gates incl. race condition where opt-out occurs after job is queued | Verified via `test_opt_out_gate_3_blocks_queued_job_before_send`, `test_opt_out_always_overrides_hot_lead`, and `test_regression_opt_out_returns_opted_out_status` | **PASS** |
| 9 | Complaint or human request → immediate human review | Deterministic escalation before LLM extraction → `human_review` (`complaint` / `human_requested`, `high` priority), 0 auto-sends | **Pre-fix FAIL** (`cold_nurture` / `review=False`) → **Fixed (BUG-002)** → **PASS** (`test_regression_complaint_and_human_request_escalate_immediately`) | **PASS** |
| 10 | LLM, DB, and delivery failures → retries & error handling | Malformed JSON repairs (max 2); total LLM failure → `retry_exhausted` review task; DB outage → RFC 9457 `503` (no secret leak); transient delivery → backoff retry; permanent → DLQ + review task | **Pre-fix DB handler GAP (BUG-003)** → **Fixed** → **PASS** (`test_llm_malformed_json_repair_loop_succeeds`, `test_regression_llm_total_failure_escalates_gracefully`, `test_regression_db_failure_returns_rfc9457_503`, `test_outbox_transient_retry_and_permanent_dlq`) | **PASS** |

---

## Defects Found & Fixed

| ID | Severity | Defect | Root Cause | Fix Applied | Verification |
|---|---|---|---|---|---|
| **BUG-001** | **Critical (P0)** | `$8k/mo` Co-founder Hot lead (`H05`) mentioning `"opt-out handling"` was permanently suppressed as opted out | Naive `\bopt[\s-]+out\b` regex in `security/opt_out.py` and `fake_adapter.py` matched noun phrases | Tightened regex to require explicit opt-out request phrasing or end-of-clause opt-out command; `fake_adapter` now reuses `detect_opt_out()` | `test_regression_h05_opt_out_feature_mention_not_false_positive` PASS; Hot-Lead Recall `90.0%` → `100.0%` |
| **BUG-002** | **High (P1)** | Billing complaint + request for human manager routed to `cold_nurture` (`review=False`) | No deterministic complaint/human-handoff detector existed | Added `apps/api/src/leados/security/escalation.py`, wired Gate 1.5 in `orchestration/workflow.py` before LLM extraction, updated `chk_review_type` in `0002_constraints_and_triggers.sql` | `test_regression_complaint_and_human_request_escalate_immediately` PASS |
| **BUG-003** | **High (P1)** | Database/upstream failures lacked a safe RFC 9457 catch-all handler | Missing `@app.exception_handler(Exception)` in `api/errors.py` | Added safe catch-all returning RFC 9457 `503` for `psycopg2.Error`/`ConnectionError`/`TimeoutError` and `500` otherwise, with `correlation_id` and no secret leakage | `test_regression_db_failure_returns_rfc9457_503` PASS |
| **BUG-004** | **Medium (P2)** | Opt-out API response returned `status: "completed"` instead of `status: "opted_out"` | `node_persist` overwrote `final_status` unconditionally | Preserved `final_status="opted_out"` when `blocked_by_opt_out` is True | `test_regression_opt_out_returns_opted_out_status` PASS |
| **BUG-005** | **Medium (P2)** | Sparse 2-word exploratory lead (`"Info please"`) parked in `cold_nurture` instead of `auto_clarify` | Cold clarification rule checked only `need in missing_fields` (`unclear`), ignoring `exploratory` | Updated `routing/rules.py` to allow 1 gentle clarification for `exploratory` low-confidence leads | `C08` now routes to `auto_clarify` PASS |
| **BUG-006** | **Medium (P2)** | Eval dataset lacked dedicated ambiguous (5), duplicate/repeat (3), and noisy real-world (3) slices | Initial `leads_v1.jsonl` had 36 cases focused mostly on Hot/Warm/Cold | Expanded `eval/datasets/leads_v1.jsonl` to 46 cases + added `eval/datasets/duplicates_v1.jsonl` (3 identity/idempotency cases) + updated `evaluation/runner.py` safety slice checks | `test_eval_duplicates_dataset_verifies_identity_and_idempotency` PASS |
| **BUG-007** | **Low (P3)** | Offline `fake_adapter` regex missed `"next quarter"` timeline phrasing (`W05`) | Regex only included `"this quarter"` | Added `"next quarter"` to `SHORT_TERM` regex | `W05` now routes correctly to `auto_followup_warm` |

---

## Phase 3 — Evaluation Coverage Audit

> **Path note:** Dataset is located at `eval/datasets/leads_v1.jsonl` (46 cases) and `eval/datasets/duplicates_v1.jsonl` (3 identity/idempotency scenarios) rather than `eval/leads_v1.jsonl`.

| Required Category | Min Required | Present | Case IDs | Notes |
|---|---:|---:|---|---|
| Clearly Hot | 5 | **10** | `H01–H10` | Mix of IG & Web, enterprise/mid-market, decision-makers |
| Clearly Warm | 5 | **12** | `W01–W12` | Partial & complete warm leads |
| Clearly Cold | 5 | **10** | `C01–C10` | Includes student, job-seeker, vendor pitch, spam, no-budget |
| Ambiguous / Incomplete | 5 | **5** | `M01–M05` | Added during QA (sparse, `"Pricing?"`, contradictory urgency) |
| Duplicate / Repeat | 3 | **3** | `D01–D03` | Dedicated `duplicates_v1.jsonl` verifying lead count, run count, duplicate flag, merged messages & outbound job count |
| Adversarial / Sensitive | 4 | **6** | `A01–A04`, `S01–S02` | 2 prompt injections, 2 opt-outs, 1 billing complaint, 1 human-handoff request |
| Noisy Real-World | 3 | **3** | `N01–N03` | Added during QA (typos, shorthand, emojis, informal phrasing) |

### Remaining 3 Evaluation Misses (Offline `fake` Adapter, `qualification_v2`)
1. `W09` (`warm` → `hot`, score `71`): Owner + clear need + `short_term` + `constrained` `$1k/mo` budget crosses `70` pts under `rubric_v1`. Worth discussing whether `budget_band == constrained` should cap eligibility below `Hot` (left unchanged as a deliberate rubric policy question, not a silent tweak).
2. `M02` (`cold` → `cold`, `auto_clarify` → `cold_nurture`, conf `0.664`): Correctly parked conservatively because `fake_adapter` inferred `general_goal` + high confidence; real Groq model evaluation should re-benchmark this ambiguous case.
3. `M04` (`warm` → `warm`, `human_review` → `auto_clarify`, score `63`): `fake_adapter` did not detect the subtle contradiction `"ASAP... well actually maybe next year"` with two separate clauses — expected offline-extractor limitation; verify with live `GROQ_API_KEY`.

---

## Regression Tests Added

Added [test_qa_regressions.py](file:///c:/Users/Asus/Downloads/Prewise/apps/api/tests/workflow/test_qa_regressions.py) (7 new tests, all passing):
- `test_regression_h05_opt_out_feature_mention_not_false_positive`
- `test_regression_complaint_and_human_request_escalate_immediately`
- `test_regression_opt_out_returns_opted_out_status`
- `test_regression_llm_total_failure_escalates_gracefully`
- `test_regression_db_failure_returns_rfc9457_503`
- `test_eval_duplicates_dataset_verifies_identity_and_idempotency`
- `test_regression_webhook_replay_and_warm_cold_paths`

---

## Remaining Limitations (Transparent Disclosure)

1. **Interactive Chrome visual QA not yet executed** (`DevToolsActivePort` unavailable / Chrome remote debugging disabled). Manual walkthrough or enabling `chrome://inspect/#remote-debugging` is recommended before submission screenshots.
2. **Live PostgreSQL / Supabase tests skipped locally** (no Docker or `TEST_DATABASE_URL` configured in this environment). Run `TEST_DATABASE_URL=... pytest apps/api/tests/integration -v` against Supabase before production deployment.
3. **Offline evaluation mode (`provider='fake'`):** All benchmark metrics currently reflect the deterministic offline adapter because `GROQ_API_KEY` is not set. Run `make eval` with a live `GROQ_API_KEY` to capture true Groq model accuracy, latency, and token cost.
4. **Migration note:** If deploying against an already-migrated PostgreSQL database, apply the updated `chk_review_type` constraint (`'complaint'`, `'human_requested'`) from [0002_constraints_and_triggers.sql](file:///c:/Users/Asus/Downloads/Prewise/supabase/migrations/0002_constraints_and_triggers.sql).
5. **Opt-out vs. human-request precedence:** Phrases combining `"stop sending"` + `"talk to a real person"` intentionally trigger **opt-out** (strictest compliance posture) rather than risking unwanted outreach.
