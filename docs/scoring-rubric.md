# Prewise LeadOS — Scoring Rubric & Routing Specification

All scoring, confidence, and routing logic runs deterministically in Python from versioned YAML files under `apps/api/src/leados/scoring/rubrics/`. The LLM **never** assigns points, scores, tiers, or permissions.

---

## 1. Version Separation

| Version | File | Status | Difference |
|---|---|---|---|
| **`rubric_v1`** | [rubric_v1.yaml](file:///c:/Users/Asus/Downloads/Prewise/apps/api/src/leados/scoring/rubrics/rubric_v1.yaml) | Current default (preserved untouched) | Pure additive score threshold (`Hot >= 70`, `Warm 40–69`, `Cold < 40`) + disqualifier caps. Allows `unknown` (max `75`) or `constrained` (max `83`) budget leads to reach `Hot`. |
| **`rubric_v2`** | [rubric_v2.yaml](file:///c:/Users/Asus/Downloads/Prewise/apps/api/src/leados/scoring/rubrics/rubric_v2.yaml) | Versioned candidate (evaluated) | Identical weights, points, and confidence formula. Adds **`tiers.hot_allowed_budget_bands: [enterprise, mid_market]`**: preserves composite intent score (e.g., `W09 = 71`), but holds tier at `Warm` until budget feasibility is confirmed. |

---

## 2. Dimension Weights & Point Table (Shared by `rubric_v1` & `rubric_v2`)

| Dimension | Max | Values & Points |
|---|---:|---|
| **`need_clarity`** | **25** | `clear_specific`: `25` · `general_goal`: `14` · `exploratory`: `6` · `unclear`: `0` |
| **`budget_fit`** | **25** | `enterprise`: `25` · `mid_market`: `16` · `constrained`: `8` · `no_budget`: `0` · `unknown`: `0` |
| **`timeline_urgency`** | **20** | `immediate`: `20` · `short_term`: `14` · `medium_term`: `7` · `long_term`: `2` · `unknown`: `0` |
| **`authority`** | **15** | `decision_maker`: `15` · `influencer`: `9` · `researcher`: `4` · `unknown`: `0` |
| **`company_fit`** | **10** | `strong_b2b`: `10` · `small_plausible`: `6` · `unverified`: `0` |
| **`engagement_intent`** | **5** | `explicit_booking`: `5` · `active_engagement`: `3` · `passive`: `1` |
| **Total** | **100** | Strictly clamped to `[0, 100]` |

### Disqualifier Caps
| Disqualifier | Score Cap | Forced Tier |
|---|---:|---|
| `spam_or_bot` | `15` | `cold` |
| `job_seeker` | `15` | `cold` |
| `student_project` | `15` | `cold` |
| `vendor_pitch` | `15` | `cold` |
| `explicit_no_budget` | `35` | Scored by threshold (cannot reach `Hot`) |

---

## 3. Tier Definitions
- **`Hot` (`>= 70`):** High buying intent. In **`rubric_v2`**, also requires confirmed feasible budget (`budget_band ∈ {enterprise, mid_market}`). Auto-booking additionally requires `confidence >= 0.70`, no contradictions, and core fields present (`need` + (`budget` or `timeline`)).
- **`Warm` (`40–69`, or `>= 70` held by `rubric_v2` budget gate):** Legitimate opportunity needing either clarification (missing `budget`/`timeline`/`authority`) or soft follow-up / scope confirmation.
- **`Cold` (`< 40`, or hard disqualifier):** Low fit, low urgency, or disqualified contact. No aggressive outreach.

---

## 4. Decoupled Confidence Formula (`scoring/confidence.py`)

\[\text{confidence} = 0.40 \cdot C_{\text{completeness}} + 0.25 \cdot C_{\text{grounding}} + 0.20 \cdot C_{\text{llm\_cal}} + 0.15 \cdot C_{\text{consistency}}\]

- **`C_completeness` (40%):** Weighted presence of `need` (`0.30`), `budget` (`0.25`), `timeline` (`0.20`), `authority` (`0.15`), `company` (`0.10`).
- **`C_grounding` (25%):** Fraction of extracted `evidence_quotes` verified verbatim (or token overlap `>= 0.75`) in the inbound source text.
- **`C_llm_cal` (20%):** Mean LLM field-level confidence, conservatively capped at `0.90`.
- **`C_consistency` (15%):** Starts at `1.0`; subtracts `0.15` per contradiction, `0.15` medium / `0.30` high injection risk, and `0.10` if a repair retry was used.

---

## 5. Deterministic Routing Priority (`routing/rules.py` & `orchestration/workflow.py`)

Evaluated in strict precedence order:
1. **Opt-out (`Gate 1`):** `is_opted_out == true` → `opt_out_blocked` (cancels pending jobs; hard overrides everything).
2. **Escalation (`Gate 1.5`):** Complaint or explicit human-agent request → `human_review` (`complaint` / `human_requested`, priority `high`, 0 auto-send).
3. **Prompt Injection (`Gate 2`):** `injection_risk_score >= 0.85` → `human_review` (`injection_alert`, priority `high`, 0 auto-send).
4. **Extraction Failure:** Retries exhausted → `human_review` (`retry_exhausted`, priority `high`).
5. **Hard Disqualifier:** `disqualified_archive` (0 auto-send).
6. **Hot Tier:** High confidence + complete + no contradictions → `hot_meeting_workflow`; otherwise `human_review` (`hot_approval`).
7. **Warm Tier:** Missing high-impact field (`budget`, `timeline`, `authority`) → `auto_clarify` (up to `2` turns, then `human_review` `clarification_limit`); else if `confidence < 0.55` → `human_review` (`low_confidence`); else `auto_followup_warm`.
8. **Cold Tier:** `confidence < 0.50` and `turn == 0` and (`need` missing or `exploratory`) → `auto_clarify` (1 prompt); else `cold_nurture`.

---

## 6. Known Rubric Design Limitations (See [EVALUATION_INTEGRITY_REVIEW.md](file:///c:/Users/Asus/Downloads/Prewise/docs/EVALUATION_INTEGRITY_REVIEW.md))
- In `W08` (team lead, 3–6 mo timeline, `\$3.5k/mo`, no booking ask), score lands on exact `70` under both `rubric_v1` and `rubric_v2` partly because `fake_adapter` grants `active_engagement=3` from message length `> 90` and `strong_b2b=10` from bare `"SaaS"`.
- Future `rubric_v3` candidate (unimplemented, pending live Groq eval): require `immediate`/`short_term` urgency or `explicit_booking` intent alongside feasible budget for auto-`Hot`.
