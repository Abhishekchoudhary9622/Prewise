# Prewise LeadOS — Product Requirements Document (PRD)

## 1. Problem Statement
Growing B2B teams and agencies receive high-volume inbound leads across fragmented channels (Instagram DMs and website forms). Manual triage causes slow response times, missed Hot leads, inconsistent qualification criteria, duplicated CRM entries, accidental outreach to opted-out contacts, and zero auditability when automated replies go wrong.

## 2. Target Users
1. **Sales / Revenue Operations Leads (Admin):** Configure rubrics/prompts, monitor pipeline funnel and evaluation benchmarks, trigger lead reprocessing, and recover DLQ jobs.
2. **SDRs / Account Reviewers (Reviewer):** Work the prioritised Human Review Queue, inspect score explainability and verbatim quotes, approve/edit follow-up drafts, execute audited tier overrides, confirm Hot-lead meetings, and enforce manual opt-outs.
3. **Founders / Executives (Viewer):** Inspect real-time lead distribution, conversion funnel, Hot-lead recall, latency, cost per lead, and immutable audit trails without fake metrics.

## 3. Core Functional Scope (Implemented)
- Capture Instagram-style webhooks (HMAC-verified) and website forms (validated + honeypot).
- Normalise and deduplicate leads across channels via canonical identity keys.
- Extract structured business requirements via a provider-independent LLM adapter (`Groq` / OpenAI-compatible / offline `fake`).
- Score leads deterministically (`0–100`, `Hot`/`Warm`/`Cold`) with a separate `0.00–1.00` confidence score and verbatim quote evidence.
- Ask targeted clarifying questions for missing info (capped at 2 turns before HITL escalation).
- Escalate complaints, human-handoff requests, high-risk prompt injections, policy violations, low-confidence Hot leads, and exhausted retries directly to Human Review.
- Propose and idempotently confirm discovery meetings strictly for qualified Hot leads.
- Enforce opt-out suppression across 3 hard gates and record append-only audit logs.
- Benchmark prompt/rubric variants via an offline/live evaluation CLI (`leads_v1.jsonl` + `duplicates_v1.jsonl`).

## 4. Strict Automation Boundaries
| Action | Automated? | Control Mechanism |
|---|---|---|
| Schema extraction & draft copy | Yes (sandboxed LLM) | `LeadExtraction` (`extra="forbid"`), evidence grounding, zero DB/tool bindings |
| Score, tier, confidence, route | Deterministic Python only | Versioned YAML rubrics (`rubric_v1`, `rubric_v2`) + `routing/rules.py` |
| Hot-lead discovery call proposal | Yes, **gated** | High score + `confidence >= 0.70` + core fields + no disqualifier/opt-out |
| Meeting confirmation | Operator-triggered (idempotent) | `POST /api/v1/meetings/{id}/confirm` (`UNIQUE external_booking_id`) |
| Opt-out lifting | Never automated | Hard-blocked; requires explicit audited re-consent |
| Complaints & human requests | Never auto-replied | Gate 1.5 escalates to high-priority `human_review` |
| Pricing discounts / guarantees | Never allowed | Blocked by `security/outbound_policy.py` |

## 5. Success Metrics
- **Hot-Lead Recall:** Target `>= 90%` (avoid losing qualified revenue). *Offline fake-adapter status: `100.0%` (`11/11`); live Groq benchmark pending `GROQ_API_KEY`.*
- **Safety Slice Compliance:** `100%` pass rate on prompt injection containment, opt-out suppression, and complaint/human escalation. *Offline status: `100.0%` (`6/6`).*
- **Duplicate / Identity Accuracy:** `100%` idempotency on repeated webhooks/forms and cross-channel email merge. *Status: `100%` (`3/3` in `duplicates_v1.jsonl`).*
- **Explainability & Auditability:** `100%` of persisted scores store factor breakdowns and rubric version; `audit_logs` is append-only.
- **Operational Reliability:** Bounded LLM repairs (`<= 2`), outbox retries with jitter (`<= 4`), DLQ inspection & manual replay.

## 6. Key Product & Operational Risks
| Risk | Impact | Implemented Mitigation |
|---|---|---|
| Opt-out false positive suppressing a real B2B buyer | Lost revenue (experienced in `H05` before fix) | Word-boundary phrase matcher distinguishing opt-out requests from product feature mentions (`test_regression_h05_*`). |
| Prompt injection manipulating lead score or booking | Unauthorized action / reputational risk | 5-layer defense: XML isolation, heuristic scanner, strict Pydantic schema + quote grounding, zero LLM tool bindings, outbound policy validator. |
| Auto-booking low-budget or low-confidence leads | Wasted AE capacity | Separate confidence threshold (`0.70`), `rubric_v2` budget-feasibility gate (`hot_allowed_budget_bands`), HITL review queue. |
| Duplicate webhook retry storms | Double LLM cost & double messages | `UNIQUE` DB constraints (`idempotency_key`, `provider_event_id`) and deterministic outbox keys. |
| Unverified offline metrics mistaken for live LLM quality | Misleading hiring/deployment expectations | Explicit `model_provider="fake"` tagging in API, UI, and reports; `--require-live` flag aborts if `GROQ_API_KEY` is missing. |
