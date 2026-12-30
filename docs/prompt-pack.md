# Prewise LeadOS — Prompt Pack & Schema Reference

All prompts live as versioned Markdown files under `apps/api/src/leados/llm/prompts/` and are loaded by [registry.py](file:///c:/Users/Asus/Downloads/Prewise/apps/api/src/leados/llm/registry.py), which computes a canonical 16-char SHA-256 hash stored on every `qualification_runs` and `eval_runs` record.

---

## 1. Registered Prompt Versions

| Version | File | SHA-256 (16-char) | Purpose |
|---|---|---|---|
| **`qualification_v1`** | [qualification_v1.md](file:///c:/Users/Asus/Downloads/Prewise/apps/api/src/leados/llm/prompts/qualification_v1.md) | `c4a57a40afb9e14d` | Terse baseline structured extraction prompt (minimal disqualifier and band guidance). |
| **`qualification_v2`** | [qualification_v2.md](file:///c:/Users/Asus/Downloads/Prewise/apps/api/src/leados/llm/prompts/qualification_v2.md) | `71eee7665a916781` | Hardened default extraction prompt with explicit XML trust boundary, enumerated band definitions, disqualifiers, contradiction & opt-out flags, verbatim quote rules, and field-level confidence guidance. |
| **`clarifier_v1`** | [clarifier_v1.md](file:///c:/Users/Asus/Downloads/Prewise/apps/api/src/leados/llm/prompts/clarifier_v1.md) | `b979871b71789115` | Drafts at most 2 concise clarifying questions strictly for the deterministic `missing_fields` list (<400 chars, no pricing/discounts/URLs). |
| **`followup_v1`** | [followup_v1.md](file:///c:/Users/Asus/Downloads/Prewise/apps/api/src/leados/llm/prompts/followup_v1.md) | `2b6dd95a10f7c0e4` | Drafts concise Warm follow-up strictly referencing verified extracted facts (<500 chars, no discounts/guarantees/unapproved URLs). |

---

## 2. Structured Extraction Schema (`LeadExtraction`, `extra="forbid"`)

Defined in [schemas.py](file:///c:/Users/Asus/Downloads/Prewise/apps/api/src/leados/normalisation/schemas.py). **Contains zero score, tier, routing, or permission fields.**

| Field | Type | Notes |
|---|---|---|
| `business_need_summary` | `str \| None` (max 400) | Concise factual summary of stated need |
| `need_clarity` | `NeedClarity` | `clear_specific` \| `general_goal` \| `exploratory` \| `unclear` |
| `budget_band` | `BudgetBand` | `enterprise` \| `mid_market` \| `constrained` \| `no_budget` \| `unknown` |
| `budget_raw_text` | `str \| None` (max 200) | Exact stated budget phrase |
| `timeline_band` | `TimelineBand` | `immediate` \| `short_term` \| `medium_term` \| `long_term` \| `unknown` |
| `timeline_raw_text` | `str \| None` (max 200) | Exact stated timeline phrase |
| `authority_level` | `AuthorityLevel` | `decision_maker` \| `influencer` \| `researcher` \| `unknown` |
| `role_title` | `str \| None` (max 120) | Role/title when stated |
| `company_name` | `str \| None` (max 160) | Company name when stated |
| `company_fit` | `CompanyFit` | `strong_b2b` \| `small_plausible` \| `unverified` |
| `engagement_intent` | `EngagementIntent` | `explicit_booking` \| `active_engagement` \| `passive` |
| `team_or_volume_hint` | `str \| None` (max 160) | Team size or lead volume hint |
| `disqualifiers` | `list[DisqualifierType]` | `spam_or_bot`, `job_seeker`, `student_project`, `vendor_pitch`, `explicit_no_budget` |
| `contradictions_detected` | `list[str]` (max 5) | Conflicting claims lowering confidence |
| `evidence_quotes` | `dict[str, str]` | Verbatim substrings verified by `verify_evidence_grounding()` |
| `field_confidence` | `dict[str, float]` | Per-field confidence, capped at `0.90` in confidence engine |
| `ambiguities` | `list[str]` (max 6) | Explicit unknowns/ambiguities |
| `explicit_opt_out_intent` | `bool` | Backup signal checked alongside deterministic opt-out regex |
| `suspicious_instruction_detected` | `bool` | Triggers minimum `0.55` injection risk floor |

---

## 3. Prompt Injection Protections (5 Layers)

1. **Delimiter Isolation:** Inbound text is stripped of control characters, truncated to `4,000` chars, neutralised against spoofed closing tags (`[removed-delimiter]`), and wrapped in `<untrusted_lead_message>...</untrusted_lead_message>`.
2. **Heuristic Pre-Filter (`security/injection.py`):** Scans for instruction overrides, system prompt probes, score manipulation, role overrides, delimiter spoofing, SQL/tool injection, and opt-out bypasses. Risk `>= 0.85` bypasses the LLM entirely and escalates to `human_review` (`injection_alert`).
3. **Strict Schema + Evidence Grounding:** `LeadExtraction` enforces `extra="forbid"`, strict enums, and length bounds. `verify_evidence_grounding()` checks every quote against the raw input text (substring or `>= 0.75` token overlap).
4. **Zero Privilege:** `LLMProvider` exposes only `generate_structured` and `generate_text`. Zero DB, HTTP, email, or calendar tools are bound.
5. **Outbound Policy Validator (`security/outbound_policy.py`):** Blocks leaked prompt strings, unapproved URLs, discount/ROI promises, secret key patterns, and sends to opted-out leads.

---

## 4. Key Prompt Design Decisions
- **`temperature=0.0`** for extraction to maximise evaluation stability; `0.2` for customer-facing drafts.
- **No self-scoring:** Asking an LLM to output `0–100` invites hallucination and injection drift. Separating fact extraction from Python rubric evaluation makes every score auditable and replayable across rubric versions.
- **Repair loop capped at `2`:** Invalid JSON appends a minimal schema-error repair note and retries once; exhaustion safely escalates to `human_review` (`retry_exhausted`).
- **Offline fallback transparency:** When `GROQ_API_KEY` is absent, `FakeDeterministicAdapter` runs rule-based extraction tagged `provider="fake"`. `cli.py --require-live` aborts rather than substituting fake outputs.
