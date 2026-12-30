# Prewise LeadOS — Engineering Reflection, Trade-offs & Next Steps

## 1. Key Architectural Trade-offs

| Decision | Benefit | Trade-off |
|---|---|---|
| **Deterministic Python control plane vs. autonomous tool-calling agent** | Auditable scores, zero prompt-injection privilege escalation, 100% deterministic opt-out enforcement, reproducible rubric A/B tests. | Less flexible on unusual conversational flows — mitigated by clean `human_review` escalation. |
| **PostgreSQL transactional outbox (`FOR UPDATE SKIP LOCKED`) instead of Redis/Celery** | Zero dual-write inconsistency, minimal infra for reviewers/small teams, durable across restarts. | Lower peak throughput than dedicated brokers at very high fan-out (millions of jobs/day). |
| **Dual `LeadOSStore` (`PostgresLeadOSStore` + `InMemoryLeadOSStore`)** | Fast, zero-dependency local dev and CI tests (`44 passed` in `~2.3s`) without requiring Docker. | Real Postgres triggers, locking concurrency, and RLS must still be verified against `TEST_DATABASE_URL`. |
| **Decoupled `rubric_v1` and `rubric_v2` YAML configs** | Controlled single-variable experiments without mutating historical baselines. | Operators must understand which rubric version is active per run (surfaced in `lead_scores.rubric_version` and UI). |
| **Mock messaging & calendar adapters by default** | Safe, repeatable demos with zero unintended emails or calendar bookings. | Real Resend / Cal.com webhook delivery and bounce handling are left as pluggable adapters. |

## 2. What QA & Evaluation Audits Caught (Real Lessons)
1. **Naive opt-out regex false positive (P0):** `\bopt[\s-]+out\b` suppressed a genuine `\$8k/mo` B2B buyer asking to build `"opt-out handling"` (`H05`). Lesson: compliance regexes need regression tests for *domain-vocabulary collisions*.
2. **Missing complaint/human-request escalation (P1):** Formal billing complaints fell into `cold_nurture` before adding deterministic Gate 1.5 (`escalation.py`).
3. **Hidden upstream bug masked by lenient rubric:** `rubric_v1` masked `fake_adapter`'s substring bug (`"total"` inside `"totally"` on `N01`, bare `"build"` on `W08`). Adding `rubric_v2`'s budget-feasibility gate exposed it immediately — demonstrating why strict commercial gates and field-level extraction accuracy metrics both matter.
4. **Borderline Hot label (`W08`):** Exact boundary score `70/100` was partly pushed over by weak proxies (`len(body) > 90` for `active_engagement`, bare `"SaaS"` for `strong_b2b`).

## 3. Cost & Latency Considerations
- **Offline `fake` adapter measurements** (for pipeline sanity only, **not real Groq numbers**): `~3.5 ms` avg / `4.0 ms` p95 latency; simulated token pricing ledger (`observability/pricing.py`) estimates `~\$0.00023–\$0.00044` per lead at `llama-3.3-70b-versatile` rates (`\$0.59/1M` in, `\$0.79/1M` out).
- **Expected live Groq profile (to be measured, NOT claimed):** Typically hundreds of ms to ~1.5s per extraction call on Groq, plus ~1x retry cost on occasional malformed JSON. Using `llama-3.1-8b-instant` (`\$0.05/\$0.08` per 1M) for low-risk drafts or pre-filtering can cut cost sharply once benchmarked against `70b` Hot-lead recall.
- **Cost guards already implemented:** Gate 1 (opt-out), Gate 1.5 (complaint/human), and Gate 2 (high-risk injection) all short-circuit **before** calling the LLM; malformed-JSON repair is capped at `2` attempts; duplicate webhooks return `200` with `0` LLM calls.

## 4. Honest Current Limitations
1. **Live Groq benchmark is pending `GROQ_API_KEY`.** All evaluation numbers currently reflect `FakeDeterministicAdapter` (`provider="fake"`).
2. **Live PostgreSQL integration test is pending `TEST_DATABASE_URL`.** `test_postgres_dedup_and_append_only_audit_trigger` is skipped cleanly locally (no Docker on host).
3. **Interactive Chrome visual QA is pending** (Chrome remote debugging was disabled on this host, so automated DOM/theme/chart interaction checks could not run). All 8 routes and compiled CSS returned `HTTP 200` cleanly.
4. **Single-process outbox worker:** `drain_outbox=True` runs inline on local intake for fast demo responsiveness; production deployments should run a dedicated background worker process polling `follow_up_jobs`.
5. **No persistent user management UI:** JWT/RBAC verification (`admin`/`reviewer`/`viewer`) is implemented on the backend, while Supabase Auth login screens are out of scope for this build.

## 5. Prioritised Next Steps
1. **Run live Groq benchmark** (`make eval` with `--require-live` and `GROQ_API_KEY`) comparing `qualification_v1` vs `qualification_v2` and `70b` vs `8b`, inspecting `W08`, `W09`, `N01`, `M02`, and `M04`.
2. **Apply migrations & run Postgres integration tests** against a live Supabase project (`supabase/migrations/0001..0004.sql` + `TEST_DATABASE_URL`).
3. **Complete interactive browser QA** (mobile drawer, dark/light toggle, `⌘K` palette, Recharts tooltips, Review override flow).
4. **Draft & evaluate `rubric_v3`** requiring `immediate`/`short_term` urgency or `explicit_booking` intent alongside feasible budget for auto-`Hot`, removing character-length engagement heuristics.
5. **Wire production adapters** (Resend email with bounce webhooks, Meta Graph API IG send, Cal.com booking API) behind the existing `ChannelAdapter` and `CalendarAdapter` protocols.
