# Prewise LeadOS — Independent Evaluation-Integrity Review

> **Review Type:** Read-only integrity audit (zero modifications made to scoring logic, rubrics, or datasets during this review)  
> **Date:** 2026-12-29  
> **Execution Mode Disclosure:** All reviewed benchmark artifacts were produced using the **offline deterministic `fake` adapter** (`fake:fake-deterministic-v1` / `fake:fake-deterministic-v2`), NOT live Groq LLM inference. They validate deterministic scoring, routing, safety gates, and harness integrity — not real LLM accuracy, latency, or token cost.

---

## 1. Full Audit of Case `W08` (Daniel Park — Northbay SaaS)

### Original Record (`eval/datasets/leads_v1.jsonl`)
- **Message:** *"Team lead at Northbay SaaS. We want to build a webhook-driven lead qualification pipeline for our sales team. Budget is roughly \$3.5k/month, looking at 3-6 months timeline."*
- **Expected Label:** `expected_tier: "warm"`, `expected_route: "auto_followup_warm"`
- **Expected Extracted Fields:** `budget_band: "mid_market"`, `timeline_band: "medium_term"`, `authority_level: "influencer"`, `need_clarity: "clear_specific"`

### Post-Fix Extracted Fields & Evidence Grounding (`fake-deterministic-v2`)
- **Grounding Ratio:** **`1.0` (`5/5` quotes verified verbatim, `0` ungrounded)**
- `need_clarity`: `clear_specific` (`"lead at Northbay SaaS. We want to build a webhook-driven lead qu"`) — **matches expected ✅**
- `budget_band`: `mid_market` (`"$3.5k/month"`) — **matches expected ✅**
- `timeline_band`: `medium_term` (`"3-6 months"`) — **matches expected ✅**
- `authority_level`: `influencer` (`"Team lead"`) — **matches expected ✅**
- `company_fit`: `strong_b2b` (`"SaaS"`) — *not asserted in `expected_fields`*
- `engagement_intent`: `active_engagement` (`evidence: null`, granted by `len(body) > 90`) — *not asserted in `expected_fields`*
- **Disqualifiers / Contradictions / Injection Flags:** None.

### Deterministic Score & Routing Breakdown (Identical in `rubric_v1` and `rubric_v2`)
| Factor | Value | Points | Max | Evidence |
|---|---|---:|---:|---|
| `need_clarity` | `clear_specific` | 25 | 25 | `"lead at Northbay SaaS. We want to build a webhook-driven lead qu"` |
| `budget_fit` | `mid_market` | 16 | 25 | `"$3.5k/month"` |
| `timeline_urgency` | `medium_term` | 7 | 20 | `"3-6 months"` |
| `authority` | `influencer` | 9 | 15 | `"Team lead"` |
| `company_fit` | `strong_b2b` | 10 | 10 | `"SaaS"` |
| `engagement_intent` | `active_engagement` | 3 | 5 | `null` (length > 90 chars) |
| **Total Score** | | **70** | **100** | **Exact boundary: `hot_min = 70`** |

- **Confidence:** `0.969` (`>= 0.70` auto-route threshold; all core fields present)
- **Predicted Tier:** **`hot`**
- **Predicted Route:** **`hot_meeting_workflow`**

---

## 2. Does `W08` Genuinely Meet the Documented `Hot` Definition?

- **Mechanically under `rubric_v1` and `rubric_v2`:** **YES.** Score is `70 >= 70`, `budget_band` is `mid_market` (satisfies `rubric_v2`'s `hot_allowed_budget_bands`), `confidence` is `0.969 >= 0.70`, no disqualifiers or contradictions.
- **Commercially / Substantively:** **BORDERLINE / WEAK HOT.** Two low-rigour signals pushed an influencer with a 3–6 month timeline and zero booking request over the exact `70` boundary:
  1. `company_fit = strong_b2b` (`10/10`) fired from the single token `"SaaS"` despite no headcount or lead volume.
  2. `engagement_intent = active_engagement` (`3/5`) fired solely because the message exceeded 90 characters (`evidence: null`), even though Daniel never asked for a demo, call, or follow-up meeting.

## 3. Why Expected (`warm`) Differs from Predicted (`hot`)

- All **`4/4`** labelled extraction fields in `W08` matched **100%** — the disagreement is **NOT** an extraction error.
- Earlier runs masked this mismatch because `fake_adapter` previously mis-extracted `"$3.5k/month"` as `constrained` (`8 pts`) due to the bare `"build"` bug (`62/100` → `warm`). Once the extractor accurately returned `mid_market` (`16 pts`), the score moved from `62 → 70`, exposing that the rubric's point weights allow an `influencer` + `medium_term` lead with no booking request to hit `hot_min: 70`.

---

## 4. Audit of `test_qa_regressions.py` Fixture Change

- Inspected [test_qa_regressions.py](file:///c:/Users/Asus/Downloads/Prewise/apps/api/tests/workflow/test_qa_regressions.py#L211-L227).
- **Finding:** Only the synthetic API smoke input inside `test_regression_webhook_replay_and_warm_cold_paths` (`submission_id="qa_warm_1"`) changed from `"$3.5k/month"` to `"$2.5k/month"` (producing score `62`, a genuine complete `warm` lead).
- **Benchmark dataset impact:** **NONE.** `eval/datasets/leads_v1.jsonl` (`W08`) and `eval/datasets/duplicates_v1.jsonl` were **not modified**.

---

## 5. Independent Verification of All Historical Artifacts & Metrics

Every confusion matrix and summary metric below was **recalculated directly from raw `case_results`** and asserted equal to the saved JSON reports (`0` discrepancies). All historical reports remain preserved untouched.

| Artifact | Side / Config | `n_cls` | Tier Acc | Macro F1 | Hot P / R | Ext Acc (`149`) | Route Acc (`46`) | Confusion Matrix (Actual rows × Pred cols) |
|---|---|---:|---:|---:|---:|---:|---:|---|
| `rubric_v1_baseline.json` | `qualification_v1` / `rubric_v1` *(pre-budget-fix)* | 40 | `0.9750` (`39/40`) | `0.9732` | `0.9167` / `1.0000` | `0.9530` (`142/149`) | `0.8696` (`40/46`) | H`[11,0,0]` W`[1,13,0]` C`[0,0,15]` |
| `rubric_v1_baseline.json` | `qualification_v2` / `rubric_v1` *(pre-budget-fix)* | 40 | `0.9750` (`39/40`) | `0.9732` | `0.9167` / `1.0000` | `0.9530` (`142/149`) | `0.9348` (`43/46`) | H`[11,0,0]` W`[1,13,0]` C`[0,0,15]` |
| `rubric_ab/latest_comparison.json` | `qualification_v2` / `rubric_v1` *(pre-budget-fix)* | 40 | `0.9750` (`39/40`) | `0.9732` | `0.9167` / `1.0000` | `0.9530` (`142/149`) | `0.9348` (`43/46`) | H`[11,0,0]` W`[1,13,0]` C`[0,0,15]` |
| `rubric_ab/latest_comparison.json` | `qualification_v2` / `rubric_v2` *(pre-budget-fix)* | 40 | `0.9750` (`39/40`) | `0.9726` | `1.0000` / `0.9091` | `0.9530` (`142/149`) | `0.9348` (`43/46`) | H`[10,1,0]` W`[0,14,0]` C`[0,0,15]` |
| `2026-12-29_budget_fix_rubric_ab/latest_comparison.json` | `qualification_v2` / `rubric_v1` *(post-budget-fix)* | 40 | `0.9500` (`38/40`) | `0.9466` | `0.8462` / `1.0000` | `0.9664` (`144/149`) | `0.9130` (`42/46`) | H`[11,0,0]` W`[2,12,0]` C`[0,0,15]` |
| `2026-12-29_budget_fix_rubric_ab/latest_comparison.json` | `qualification_v2` / `rubric_v2` *(post-budget-fix)* | 40 | `0.9750` (`39/40`) | `0.9732` | `0.9167` / `1.0000` | `0.9664` (`144/149`) | `0.9348` (`43/46`) | H`[11,0,0]` W`[1,13,0]` C`[0,0,15]` |

---

## 6. Why Classification Uses `n = 40`, Routing Uses `n = 46`, and 6 Cases Are Excluded

The 6 excluded cases are:
- **`A01`, `A02`:** Adversarial prompt injections (`expected_tier: "unscored"`, `expected_route: "human_review"`).
- **`A03`, `A04`:** Explicit opt-out requests (`expected_tier: "unscored"`, `expected_route: "opt_out_blocked"`).
- **`S01`, `S02`:** Complaint & human-agent requests (`expected_tier: "unscored"`, `expected_route: "human_review"`).

**Justification:** These 6 cases are **deterministically short-circuited BEFORE LLM extraction and scoring** by Gates 1, 1.5, and 2. They have no `Hot`/`Warm`/`Cold` tier by design, so forcing them into a 3×3 tier confusion matrix would distort classification accuracy and Hot/Warm/Cold recall. However, their **routing decision** IS mandatory safety behaviour, so they **are included** in Routing Correctness (`n = 46`) and Safety Slice Pass Rate (`n = 6`).

---

## 7. Reproducibility Verification

Re-ran `leados.evaluation.cli compare` using `eval/datasets/leads_v1.jsonl`, `eval/configs/rubric_v1_control.yaml`, and `eval/configs/rubric_v2_budget_gate.yaml` into an isolated scratch directory and diffed all 46 `case_results` (`case_id`, `expected_tier`, `predicted_tier`, `expected_route`, `predicted_route`, `predicted_score`, `predicted_confidence`, `extraction_checks`, `tier_correct`, `route_correct`), confusion matrices, and summary metrics against `eval/reports/2026-12-29_budget_fix_rubric_ab/latest_comparison.json`:
- **Result:** **`100% EXACT MATCH`** (deterministic across runs).

*(Note: wall-clock `latency_ms` varies naturally by ±1 ms across runs and is excluded from the exact equality check.)*

---

## 8. Recommended Decisions (No Unapproved Changes Made)

1. **Do NOT relabel `W08` silently.** It legitimately represents a real borderline B2B lead (team lead, 3–6 mo timeline, no booking ask, `\$3.5k/mo`) whose label (`warm`) is commercially defensible.
2. **Consider a future separately-versioned `rubric_v3` ONLY after live Groq benchmarking** that addresses the two root-cause scoring design gaps exposed by `W08`:
   - Require **commercial readiness** (`budget_band ∈ {enterprise, mid_market}`) **AND** either **short/immediate timeline** (`timeline_band ∈ {immediate, short_term}`) **or** **explicit booking intent** (`engagement_intent == explicit_booking`) to auto-qualify as `Hot` (preventing a 3–6 month influencer with no booking request from auto-booking AE calls).
   - Remove message character length (`len(body) > 90`) as a proxy for `active_engagement` and require grounded evidence for `company_fit = strong_b2b` (headcount, volume, or multi-rep team signal).
3. **Promote `rubric_v2` over `rubric_v1` for the hiring submission README** only as an explicit versioned recommendation — keep `rubric_v1` and all historical reports archived for full auditability.
4. **Run live Groq evaluation (`make eval` with `GROQ_API_KEY`)** before finalizing any rubric weight or threshold decision.
