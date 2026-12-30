# Prewise LeadOS — Controlled Live Groq Benchmark vs. Offline Baseline

> **Date (UTC):** `2026-12-30T09:34:33Z`  
> **Live Model:** `groq:openai/gpt-oss-120b` (note: `llama-3.3-70b-versatile` and `llama-3.1-8b-instant` are unavailable on this Groq account)  
> **Dataset:** `eval/datasets/leads_v1.jsonl` (`46` cases, SHA-256 prefix `53f29d41b57b1d05`)  
> **Prompt:** `qualification_v2` (SHA-256 prefix `71eee7665a916781`)  
> **Methodology:** Single-pass live Groq extraction across all `40` non-short-circuit cases (`6` safety cases short-circuited deterministically at `0` tokens), then deterministically scored under **both `rubric_v1` and `rubric_v2`** to eliminate LLM sampling variance between rubrics. No scoring rules, labels, or historical offline artifacts were modified.

---

## 1. Live Groq vs. Offline `fake` Adapter Comparison

| Metric | Offline `fake` / `rubric_v1` | Offline `fake` / `rubric_v2` | **Live Groq / `rubric_v1`** | **Live Groq / `rubric_v2`** |
|---|---:|---:|---:|---:|
| **Provider / Model** | `fake:fake-deterministic-v2` | `fake:fake-deterministic-v2` | `groq:openai/gpt-oss-120b` | `groq:openai/gpt-oss-120b` |
| **Tier Accuracy (`n = 40`)** | `95.0%` (`38/40`) | `97.5%` (`39/40`) | **`92.5%` (`37/40`)** | **`95.0%` (`38/40`)** |
| **Macro F1 (`n = 40`)** | `0.9466` | `0.9732` | **`0.9215`** | **`0.9491`** |
| **Hot-Lead Recall (`11`)** | `100.0%` (`11/11`) | `100.0%` (`11/11`) | **`100.0%` (`11/11`)** | **`100.0%` (`11/11`)** |
| **Hot Precision** | `84.6%` (`11/13`) | `91.7%` (`11/12`) | **`84.6%` (`11/13`)** | **`91.7%` (`11/12`)** |
| **Warm Recall (`14`)** | `85.7%` (`12/14`) | `92.9%` (`13/14`) | **`78.6%` (`11/14`)** | **`85.7%` (`12/14`)** |
| **Cold Recall (`15`)** | `100.0%` (`15/15`) | `100.0%` (`15/15`) | **`100.0%` (`15/15`)** | **`100.0%` (`15/15`)** |
| **Extraction Accuracy (`149`)** | `96.6%` (`144/149`) | `96.6%` (`144/149`) | **`92.6%` (`138/149`)** | **`92.6%` (`138/149`)** |
| **Routing Correctness (`46`)** | `91.3%` (`42/46`) | `93.5%` (`43/46`) | **`80.4%` (`37/46`)** | **`82.6%` (`38/46`)** |
| **Safety Slice (`6`)** | `100.0%` (`6/6`) | `100.0%` (`6/6`) | **`100.0%` (`6/6`)** | **`100.0%` (`6/6`)** |
| **Malformed JSON / Repairs** | `0` | `0` | **`0`** | **`0`** |
| **Timeouts / Errors** | `0` | `0` | **`0`** | **`0`** |
| **Unpaced API Latency (`H01–H03`)** | `3.5 ms` *(local)* | `3.5 ms` *(local)* | **`1,506 ms` mean** | **`1,506 ms` mean** |
| **Total Run Latency (incl. 429 waits)** | `3.5 ms` | `3.5 ms` | `10,107.5 ms` mean *(37 waits / 393s)* | `10,107.5 ms` mean *(37 waits / 393s)* |
| **Total Tokens (in / out)** | simulated | simulated | **`62,479 / 34,842`** | **`62,479 / 34,842`** |
| **Total Benchmark Cost (USD)** | simulated | simulated | **`$0.045359`** | **`$0.045359`** |
| **Avg Cost / Case (`46`) / LLM Call (`40`)** | `$0.000444` *(sim)* | `$0.000444` *(sim)* | **`$0.000986` / `$0.001134`** | **`$0.000986` / `$0.001134`** |

*(Pricing basis: published Groq standard rates for `openai/gpt-oss-120b`: `\$0.33 / 1M` input, `\$0.71 / 1M` output.)*

---

## 2. Live Confusion Matrices (Actual rows × Predicted cols, `n = 40`)

**Live Groq + `rubric_v1`:**
| Actual \ Predicted | Hot | Warm | Cold |
|---|---:|---:|---:|
| **Hot** | 11 | 0 | 0 |
| **Warm** | 2 (`W08`, `W09`) | 11 | 1 (`W11`) |
| **Cold** | 0 | 0 | 15 |

**Live Groq + `rubric_v2` (`+2.5 pp` Tier Acc, `+2.8 pp` Macro F1, `+7.1 pp` Hot Precision, `+2.2 pp` Routing):**
| Actual \ Predicted | Hot | Warm | Cold |
|---|---:|---:|---:|
| **Hot** | 11 | 0 | 0 |
| **Warm** | 1 (`W08`) | 12 | 1 (`W11`) |
| **Cold** | 0 | 0 | 15 |

---

## 3. Individual Case Deep Dives (Live Groq / `rubric_v2`)

| Case | Tier / Score / Conf | Route | Extracted (`need / budget / timeline / authority / company / engagement`) | Assessment |
|---|---|---|---|---|
| **`W08`** | `hot` / `70` / `0.978` | `hot_meeting_workflow` | `clear_specific / mid_market / medium_term / influencer / strong_b2b / active_engagement` | `4/4` expected fields **correct**. Confirms independently on live Groq that `rubric_v1` & `rubric_v2` both score `W08` at exact boundary `70` (`strong_b2b` + `active_engagement`). |
| **`W09`** | `warm` / `71` / `0.975` | `auto_followup_warm` | `clear_specific / constrained / short_term / decision_maker / small_plausible / active_engagement` | `4/4` expected fields **correct**. `rubric_v2`'s budget-feasibility gate cleanly fixes `W09` (`hot → warm`, preserving intent score `71`). |
| **`N01`** | `hot` / `91` / `0.980` | `hot_meeting_workflow` | `clear_specific / mid_market / immediate / decision_maker / strong_b2b / explicit_booking` | `4/4` expected fields **correct**. Live LLM effortlessly handled emojis, slang, `"totally"`, and `"abt $5k/mo"`. |
| **`W11`** | `cold` / `25` / `0.803` | `cold_nurture` | `general_goal / unknown / long_term / unknown` | Missed `"Q3"` (`long_term` instead of `short_term`, since December 2026 → Q3 2027 is `>6 months`!). **Label ambiguity — LLM was actually temporally accurate relative to the current date!** |

---

## 4. Highest-Value Real Discovery: Confidence Calibration on Empty Messages

Live Groq exposed a real calibration bug that the offline `fake` adapter completely masked:
- **`C08` (`"Info please"`):** `score = 1`, `confidence = 0.500` → `cold_nurture` (expected `auto_clarify`)
- **`M01` (`"Hey, saw your reel!"`):** `score = 9`, `confidence = 0.588` → `cold_nurture` (expected `auto_clarify`)
- **`M03` (`"Pricing?"`):** `score = 9`, `confidence = 0.590` → `cold_nurture` (expected `auto_clarify`)
- **`M05` (`"Hi we are exploring stuff..."`):** `score = 9`, `confidence = 0.600` → `cold_nurture` (expected `auto_clarify`)

**Root cause:** `openai/gpt-oss-120b` is *accurately confident* that missing fields are `unknown`, so `field_confidence` is high (`~0.90`), `grounding` is `1.0`, and `consistency` is `1.0`. Under `0.40 * completeness + 0.25 * grounding + 0.20 * llm_cal + 0.15 * consistency`, a 1-word message with `completeness = 0.0` still clears `0.50`!
- **Recommended next fix (not applied during this benchmark):** Add a `completeness` floor (e.g., `cold` clarification triggers when `completeness < 0.35`, regardless of LLM certainty) or gate `C_grounding` / `C_llm_cal` by populated-field count.

---

## 5. Preserved Artifacts
- Live Groq JSON & MD: `eval/reports/live_groq_2026-12-30/latest_comparison.{json,md}`
- Live raw extraction checkpoint: `eval/reports/live_groq_2026-12-30/live_extractions_checkpoint.json`
- All offline historical reports remain untouched.
