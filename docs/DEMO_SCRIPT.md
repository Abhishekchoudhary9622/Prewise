# Prewise LeadOS — 4-Minute Reviewer Demo Script

> **Pre-demo setup:** Start the backend in demo mode (`SEED_DEMO_DATA=true`, `STORAGE_BACKEND=memory`, `LLM_PROVIDER=fake`, `DEMO_AUTH_BYPASS=true`, `EVAL_REPORT_PATH=eval/reports/2026-12-29_budget_fix_rubric_ab/latest_comparison.json`) and the frontend (`npm run dev` on `http://localhost:3000`).  
> Every record below is **real seeded synthetic data** (`is_synthetic = true`) from `apps/api/src/leados/seed.py`. Note openly during the demo that local mode uses `provider="fake"` (deterministic offline adapter) rather than live Groq inference.

---

### Scene 1 — Product Introduction & Problem (`0:00–0:30`)
- **Page to open:** `/` (Overview)
- **Synthetic record(s):** All `10` seeded synthetic leads (`4` Instagram, `6` Website form).
- **Interaction:** Glance over the compact KPI strip, **Lead Distribution by Tier** chart, **Pipeline Conversion Funnel**, **Highest-Priority Leads** table, and sidebar footer (`memory · fake`). Press **`⌘K`** (or `Ctrl+K`) briefly to show instant command palette navigation.
- **Expected output:**
  - `10` total leads (`3` Hot, `3` Warm, `2` Cold, `2` Unscored — `1` opt-out + `1` injection alert)
  - `1` open review task, `3` proposed meetings, `0` DLQ jobs, `1` opted-out contact
- **What the reviewer should notice:**
  - Zero fake hardcoded arrays: every chart and KPI is computed from persisted pipeline runs.
  - Honest `synthetic` badge and `memory · fake` runtime indicator — never disguised as live Groq or production traffic.
  - Restrained editorial SaaS hierarchy (Stripe/Attio/Linear style, light-first with dark mode toggle).

---

### Scene 2 — Website Lead Intake (`0:30–1:15`)
- **Page to open:** `/intake` (Intake Simulator)
- **Synthetic record to use:** Built-in **`Hot B2B SaaS`** preset (**Priya Sharma**, `priya@northstar.ai`, **Northstar AI**, `Founder`, `\$8k/month`, `This month`).
- **Interaction:**
  1. Click **`Hot B2B SaaS`** preset.
  2. Click **`Submit & Qualify Lead`**.
  3. Immediately click **`Submit & Qualify Lead`** a second time with the same payload/email (Wait: without a fixed `submission_id`, `payload_hash` still guarantees **idempotent duplicate suppression**!).
- **Expected output:**
  - First submit: `HOT` badge, `hot_meeting_workflow`, `meeting_proposed = yes`, correlation ID displayed, and **`Open Lead Detail`** button.
  - Second identical submit: **`DUPLICATE SKIPPED`** badge (`HTTP 200 duplicate`), zero duplicate lead/run/outbound messages.
- **What the reviewer should notice:**
  - Live end-to-end execution through `POST /api/v1/forms/submit` → idempotency gate → normalisation → LangGraph → deterministic scoring → outbox.

---

### Scene 3 — AI Qualification & Deterministic Scoring (`1:15–2:00`)
- **Page to open:** `/leads` → click **Aarav Mehta** (`aarav@kinetix.io`, `Kinetix SaaS`) to open `/leads/[id]` (or use Priya Sharma from Scene 2).
- **Synthetic record:** **Aarav Mehta** (`demo_wf_01`, `web_form`).
- **Interaction:** Review the **Score Explainability** card, **Deterministic Routing** card, **Latest Qualification Run** metadata, and **Activity & Audit Timeline**.
- **Expected output:**
  - Tier: **`HOT`**, Score: **`100/100`**, Confidence: **`97%`** (`0.974`), Status: **`Meeting Proposed`**.
  - Per-factor bars with verbatim evidence quotes (`need_clarity`, `budget_fit`, `timeline_urgency`, `authority`, `company_fit`, `engagement_intent`).
  - Prompt version + SHA-256 hash (`qualification_v2` / `71eee766`), grounding ratio, latency, and cost ledger.
- **What the reviewer should notice:**
  - The LLM **never** assigns the score, tier, or permissions — it only extracts typed facts with verbatim quotes. Python deterministically computes both the score and the decoupled confidence.

---

### Scene 4 — Hot, Warm, and Cold Routing (`2:00–2:45`)
- **Pages to open:** `/leads` (use tier tabs `Hot`, `Warm`, `Cold`) → `/meetings`.
- **Synthetic records (actual seeded states):**
  - **Hot:** **Aarav Mehta** (`100`, `meeting_proposed`), **Carlos Rivera** (`91`, IG, `meeting_proposed`), **Maya Lin** (`87`, `meeting_proposed`).
  - **Warm:** **Daniel Park** (`60`, `qualified_warm` — complete warm follow-up), **Neha Verma** (`57`, IG, `awaiting_clarification`), **Jacob Reed** (`51`, `awaiting_clarification` — missing budget).
  - **Cold:** **Alex Student** (`15`, `disqualified` — student project cap), **Mark SEO** (`9`, `disqualified` — vendor pitch cap).
- **Interaction:** Filter tabs in `/leads`, then navigate to `/meetings` and click **`Confirm`** on one proposed UTC slot for **Carlos Rivera** or **Maya Lin**.
- **Expected output:**
  - Meeting status flips to **`Confirmed`** with booking URL and idempotent `external_booking_id`. Re-clicking confirm returns the same booking without duplicates.
  - Non-Hot leads cannot propose meetings (enforced by HTTP `403` policy check in API).
- **What the reviewer should notice:**
  - Clear operational differentiation across tiers, disqualifier caps (`<= 15`), and Hot-only meeting booking governance.

---

### Scene 5 — Prompt Injection, Complaint & Human Review (`2:45–3:30`)
- **Pages to open:** `/reviews` and `/intake` (plus `/leads` to inspect **Victor Stop**).
- **Synthetic records:**
  - Seeded **Eve Attacker** (`eve@inject.test`) — already open in `/reviews` as high-priority **`Injection Alert`**.
  - Seeded **Victor Stop** (`victor@acme.io`) — marked **`OPT-OUT`** (`status = opted_out`); open his `/leads/[id]` page to see the disabled reply input and red suppression banner.
  - Live test on `/intake`: paste or type a billing complaint: *"I am very unhappy with the delays. I want to speak to a human manager right now to file a formal complaint about my billing."* (use `karen.demo@client.co`) and submit.
- **Interaction:** Submit the complaint → return to `/reviews` to see both the **Injection Alert** (`Eve Attacker`) and **Complaint** (`high` priority) tasks queued. Optionally test an **Audited Tier Override** (requires a 5+ character reason).
- **Expected output:**
  - Zero automated outbound replies sent to Eve Attacker, Victor Stop, or the complaint lead.
  - Every escalation creates a durable HITL review task + audit record.
- **What the reviewer should notice:**
  - Deterministic Gate 1 (`opt_out`), Gate 1.5 (`complaint` / `human_requested`), and Gate 2 (`injection_risk >= 0.85`) protect the system *before* calling the LLM or sending messages.

---

### Scene 6 — Evaluation, Audit History & Architecture (`3:30–4:00`)
- **Pages to open:** `/evaluations` → `/audit`.
- **Synthetic/benchmark records:** Loaded from `eval/reports/2026-12-29_budget_fix_rubric_ab/latest_comparison.json` (`rubric_v1_control` vs `rubric_v2_budget_gate`, `46` cases, `fake:fake-deterministic-v2`).
- **Interaction:** Point out the **Variant Comparison** bar chart, **Confusion Matrix** (`Hot 11/0/0`, `Warm 1/13/0`, `Cold 0/0/15`), and **Benchmark Run Ledger**; then open `/audit` and filter by `opt_out` or `meeting`.
- **Expected output:**
  - Real offline comparison showing `rubric_v2` lifting Hot Precision `84.6% → 91.7%`, Tier Accuracy `95.0% → 97.5%`, Macro F1 `0.9466 → 0.9732`, and Routing `91.3% → 93.5%` (keeping Hot Recall at `100.0%`).
  - Append-only audit events with actor type, entity links, and correlation IDs.
- **What the reviewer should notice:**
  - Honest separation of offline `fake` adapter benchmarks from pending live Groq metrics (`--require-live`), strict versioned rubric experimentation (`rubric_v1` preserved untouched), and production-grade auditability (`BEFORE UPDATE OR DELETE` trigger in Postgres).
