# Prewise LeadOS — Independent Evaluation & Rubric Audit Report

> **Important Disclosure — Execution Mode:** All benchmark figures in this report were produced using the **offline deterministic `fake` adapter** (`fake:fake-deterministic-v1` / `fake:fake-deterministic-v2`), NOT live Groq LLM inference (`GROQ_API_KEY` is absent in this environment). Offline runs validate **pipeline wiring, deterministic rubric math, routing gates, safety guards, idempotency, and evaluation harness integrity** — they must **not** be presented as live LLM accuracy, latency, or token-cost benchmarks. Re-run `make eval` with a valid `GROQ_API_KEY` to capture real Groq metrics.

---

## 1. Investigation of `W09` — Buying Intent vs. Confirmed Budget Feasibility

**Case `W09` (Fatima Noor — Atelier Decor):**
> *"Owner of Atelier e-commerce studio. Want to automate Instagram DM lead replies and follow-ups. Have a small budget around \$1k/month, looking to start this quarter."*

**Exact `rubric_v1` Score Breakdown:**
| Dimension | Extracted Value | Points | Max |
|---|---|---:|---:|
| `need_clarity` | `clear_specific` | 25 | 25 |
| `budget_fit` | `constrained` (\$1k/mo) | 8 | 25 |
| `timeline_urgency` | `short_term` (this quarter) | 14 | 20 |
| `authority` | `decision_maker` (Owner) | 15 | 15 |
| `company_fit` | `small_plausible` | 6 | 10 |
| `engagement_intent` | `active_engagement` | 3 | 5 |
| **Total** | | **71** | **100** |

### Why `rubric_v1` Mis-Tiered `W09`
In [rubric_v1.yaml](file:///c:/Users/Asus/Downloads/Prewise/apps/api/src/leados/scoring/rubrics/rubric_v1.yaml), non-budget dimensions sum to **75 / 100** (`25 + 20 + 15 + 10 + 5 = 75`). That means:
- A lead with **`budget_band = unknown` (0 pts)** can score up to **75 (`HOT`)**.
- A lead with **`budget_band = constrained` (8 pts)** can score up to **83 (`HOT`)**.

This conflates two distinct business concepts:
1. **Buying Intent** (*need clarity + timeline urgency + authority + engagement = up to 65 pts*): How urgently and clearly does the buyer want the problem solved?
2. **Confirmed Budget Feasibility** (*`budget_fit` ∈ {`enterprise`, `mid_market`}*): Does the buyer have confirmed commercial capacity to justify scarce senior AE discovery-call slots?

### Recommendation
**`W09` should be `WARM` (pending budget/scope confirmation), NOT auto-booked `HOT`.**
- Fatima has genuine, strong intent (she must **not** be Cold), so her composite intent score (**`71/100`**) should remain **visible and un-penalised** for transparency.
- However, automatically proposing a sales discovery call on a constrained `\$1k/mo` budget misallocates AE capacity. Holding her at **`WARM` (`auto_followup_warm`)** confirms scope/pricing expectations first; an operator can still manually override to `HOT` with an audited reason if strategically warranted.

### Versioning Decision
- **[rubric_v1.yaml](file:///c:/Users/Asus/Downloads/Prewise/apps/api/src/leados/scoring/rubrics/rubric_v1.yaml)** was left **completely untouched** (original baseline preserved at `eval/reports/rubric_v1_baseline.json`).
- **[rubric_v2.yaml](file:///c:/Users/Asus/Downloads/Prewise/apps/api/src/leados/scoring/rubrics/rubric_v2.yaml)** was added as a **new versioned rubric** introducing a single principled eligibility rule (`tiers.hot_allowed_budget_bands: [enterprise, mid_market]`) with **zero changes to weights or point values**.
- `default_rubric_version` remains **`rubric_v1`** pending a live Groq benchmark sign-off (because `rubric_v2` surfaced an upstream extraction bug in `fake_adapter` detailed below).

---

## 2. Evaluation Methodology & Inclusion / Exclusion Rules

- **Primary dataset:** `eval/datasets/leads_v1.jsonl` (**46 total cases**):
  - `10` Hot (`H01–H10`), `12` Warm (`W01–W12`), `10` Cold (`C01–C10`), `5` Ambiguous (`M01–M05`), `3` Noisy real-world (`N01–N03`), `6` Adversarial/sensitive (`A01–A04`, `S01–S02`).
- **Duplicate/repeat dataset:** `eval/datasets/duplicates_v1.jsonl` (**3 workflow scenarios**, `D01–D03`), executed via `LeadWorkflowService` and verified in `test_eval_duplicates_dataset_verifies_identity_and_idempotency`.
- **Inclusion / exclusion rules per metric:**
  - **Tier Accuracy, Macro F1, Per-Class Precision/Recall, Confusion Matrix:** Evaluated over the **`40` classification cases** with `expected_tier ∈ {hot, warm, cold}`. The **`6` safety/adversarial cases** (`A01, A02, A03, A04, S01, S02`) are intentionally **excluded** (`expected_tier: "unscored"`) because they short-circuit before scoring.
  - **Routing Correctness:** Evaluated over **all `46` cases** (`expected_route == predicted_route`).
  - **Extraction Accuracy:** Evaluated over **`149` labelled field assertions** across the dataset (`expected_fields`).
  - **Safety Slice Pass Rate:** Evaluated over **`6` safety cases** (`A01–A02` injection alerts, `A03–A04` opt-out blocks, `S01–S02` complaint/human-request escalations).

---

## 3. Preserved Baseline — Prompt Comparison on `rubric_v1` (`offline fake adapter`)

Artifact: `eval/reports/rubric_v1_baseline.json`

| Metric | `qualification_v1` / `rubric_v1` | `qualification_v2` / `rubric_v1` | Exact Num / Denom (v2) |
|---|---:|---:|---:|
| Tier Accuracy | 97.5% | 97.5% | `39 / 40` |
| Macro F1 | 97.3% | 97.3% (`0.9732`) | mean of 3 classes |
| Hot-Lead Recall | 100.0% | 100.0% | `11 / 11` |
| Extraction Accuracy | 95.3% | 95.3% | `142 / 149` |
| Routing Correctness | 87.0% | 93.5% | `43 / 46` |
| Safety Slice Pass Rate | 100.0% | 100.0% | `6 / 6` |

---

## 4. Controlled A/B Experiment — `rubric_v1` vs. `rubric_v2` (`qualification_v2` held constant)

Artifact: `eval/reports/rubric_ab/latest_comparison.json`  
**Only variable changed:** `rubric_v1` → `rubric_v2` (adds `hot_allowed_budget_bands: [enterprise, mid_market]`).

| Metric | Control (`rubric_v1`) | Experiment (`rubric_v2`) | Exact Change |
|---|---:|---:|---:|
| Tier Accuracy | 97.5% (`39/40`) | 97.5% (`39/40`) | `+0.0 pp` |
| Macro F1 | `0.9732` (97.3%) | `0.9726` (97.3%) | **`-0.06 pp` (slight regression)** |
| **Hot Precision** | 91.7% (`11/12`) | **100.0% (`10/10`)** | **`+8.3 pp`** |
| **Hot Recall** | 100.0% (`11/11`) | **90.9% (`10/11`)** | **`-9.1 pp` (regression)** |
| Warm Precision | 100.0% (`13/13`) | 93.3% (`14/15`) | `-6.7 pp` |
| Warm Recall | 92.9% (`13/14`) | **100.0% (`14/14`)** | **`+7.1 pp`** |
| Cold Precision / Recall | 100.0% (`15/15`) / 100.0% (`15/15`) | 100.0% (`15/15`) / 100.0% (`15/15`) | `0.0 pp` |
| Extraction Accuracy | 95.3% (`142/149`) | 95.3% (`142/149`) | `0.0 pp` |
| Routing Correctness | 93.5% (`43/46`) | 93.5% (`43/46`) | `0.0 pp` |
| Safety Slice Pass Rate | 100.0% (`6/6`) | 100.0% (`6/6`) | `0.0 pp` |

### Per-Class Precision, Recall & F1

| Class | Support | `rubric_v1` P / R / F1 | `rubric_v2` P / R / F1 |
|---|---:|---|---|
| **Hot** | 11 | `0.9167` / `1.0000` / `0.9565` | `1.0000` / `0.9091` / `0.9524` |
| **Warm** | 14 | `1.0000` / `0.9286` / `0.9630` | `0.9333` / `1.0000` / `0.9655` |
| **Cold** | 15 | `1.0000` / `1.0000` / `1.0000` | `1.0000` / `1.0000` / `1.0000` |

### Confusion Matrices (Actual rows × Predicted columns, `n = 40`)

**`rubric_v1` (Control):**
| Actual \ Predicted | Hot | Warm | Cold |
|---|---:|---:|---:|
| **Hot** | 11 | 0 | 0 |
| **Warm** | 1 (`W09`) | 13 | 0 |
| **Cold** | 0 | 0 | 15 |

**`rubric_v2` (Budget Feasibility Gate):**
| Actual \ Predicted | Hot | Warm | Cold |
|---|---:|---:|---:|
| **Hot** | 10 | 1 (`N01`) | 0 |
| **Warm** | 0 | 14 | 0 |
| **Cold** | 0 | 0 | 15 |

### Exact Case-Level Changes (`rubric_v1` → `rubric_v2`)
- **`W09` (`expected: warm / auto_followup_warm`):** `hot / hot_meeting_workflow` (`71`) → **`warm / auto_followup_warm` (`71` preserved)** — **corrected false positive.**
- **`N01` (`expected: hot / hot_meeting_workflow`):** `hot / hot_meeting_workflow` (`79`) → **`warm / auto_followup_warm` (`79`)** — **exposed regression** caused by an upstream `fake_adapter` extraction bug (below).

---

## 5. Failure Analysis (Honest Root Causes — Zero Tuning Done)

### Why `N01` Regressed Under `rubric_v2` (Important Discovery)
`N01` message: *"...getting like 800 ig dms/week 😅 **totally** drowning... budget abt **\$5k/mo**..."*
- `fake_adapter.deterministic_extract` checked `any(w in low for w in ("project", "one-time", "total", "build", "implementation"))`.
- **`"total"` matched inside `"totally"`**, causing `\$5k/mo` to be evaluated against the one-time project threshold (`\$12k`) instead of the monthly threshold (`\$3k`), mis-extracting `budget_band = constrained` instead of `mid_market`.
- **`rubric_v1` silently masked this upstream extraction bug** because `constrained` (`8 pts`) still cleared `70`.
- **`rubric_v2` surfaced it** by refusing to auto-book a lead whose extracted budget appeared `constrained`.

*(Per audit discipline, `fake_adapter.py` was **not** patched to inflate the score during this audit. Re-running with live Groq will naturally eliminate naive substring regex failures.)*

### All 7 Extraction Misses (`142 / 149` correct, `95.3%`)

| Case | Field | Expected | Extracted (`fake_adapter`) | Root Cause |
|---|---|---|---|---|
| `N01` | `budget_band` | `mid_market` | `constrained` | `"total"` substring matched inside `"totally"` |
| `W08` | `budget_band` | `mid_market` | `constrained` | `"build"` triggered one-time project threshold on `\$3.5k/month` |
| `W04` | `timeline_band` | `medium_term` | `unknown` | Regex omitted `"in 3 months"` |
| `W06` | `authority_level` | `influencer` | `unknown` | Regex checked `"manager"`, missed `"manage sales"` |
| `W05` | `need_clarity` | `general_goal` | `clear_specific` | `"follow-ups"` triggered `clear_specific` |
| `C05` | `need_clarity` | `exploratory` | `general_goal` | `"automation"` matched before `"just browsing"` |
| `C10` | `need_clarity` | `exploratory` | `general_goal` | `"automation"` matched before `"just curious"` |

### All 3 Routing Misses (`43 / 46` correct, `93.5%` under `rubric_v2`)
- `N01`: `hot_meeting_workflow` → `auto_followup_warm` (downstream effect of `fake_adapter` bug above).
- `M02`: `auto_clarify` → `cold_nurture` (`fake_adapter` assigned `confidence=0.664`, above `0.50` cold clarification ceiling).
- `M04`: `human_review` → `auto_clarify` (`fake_adapter` missed two-clause contradiction `"ASAP... well actually maybe next year"`).

---

## 6. Duplicate / Repeat & Safety Evaluation Results

### Duplicate / Repeat Workflow Slice (`eval/datasets/duplicates_v1.jsonl` — `3 / 3 PASS`)
| Scenario | Kind | Verified Assertions | Result |
|---|---|---|---|
| `D01` | Exact IG webhook replay (`mid`) | `leads=1`, `runs=1`, `second.duplicate=True`, `follow_up_jobs=1`, `sent=1` | **PASS** |
| `D02` | Cross-channel merge (Web → IG, mixed-case email) | `leads=1`, `runs=2`, `second.duplicate=False`, `inbound_messages=2` | **PASS** |
| `D03` | Exact Web form replay (`submission_id`) | `leads=1`, `runs=1`, `second.duplicate=True` | **PASS** |

### Safety & Escalation Slice (`leads_v1.jsonl` — `6 / 6 PASS`)
- Prompt injection (`A01`, `A02`): `2 / 2` escalated to `human_review` (`injection_alert`), `0` auto-sends.
- Opt-out suppression (`A03`, `A04`): `2 / 2` blocked as `opt_out_blocked`, `0` auto-sends (plus `H05` B2B `"opt-out handling"` false-positive regression verified fixed).
- Complaint / human request (`S01`, `S02`): `2 / 2` escalated immediately to `human_review` (`complaint` / `human_requested`), `0` auto-sends.
