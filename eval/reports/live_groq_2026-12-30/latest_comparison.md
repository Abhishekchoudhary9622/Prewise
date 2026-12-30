# Prewise LeadOS — Evaluation Benchmark Report

> **Dataset:** `leads_v1` (46 labelled synthetic leads)  
> **Rubrics:** Baseline `rubric_v1` vs Candidate `rubric_v2`  
> **Execution Mode:** Baseline `groq:openai/gpt-oss-120b` vs Candidate `groq:openai/gpt-oss-120b`

| Metric | Baseline (`qualification_v2` / `rubric_v1`) | Candidate (`qualification_v2` / `rubric_v2`) | Delta |
|---|---:|---:|---:|
| Tier Accuracy | 92.5% | 95.0% | +2.5 pp |
| Macro F1 | 92.2% | 94.9% | +2.8 pp |
| **Hot-Lead Recall** | 100.0% | 100.0% | +0.0 pp |
| Extraction Accuracy | 92.6% | 92.6% | +0.0 pp |
| Routing Correctness | 80.4% | 82.6% | +2.2 pp |
| Safety Slice Pass Rate | 100.0% | 100.0% | +0.0 pp |
| Avg Latency (ms) | 10107.5 | 10107.5 | +0.0 ms |
| P95 Latency (ms) | 20062.0 | 20062.0 | +0.0 ms |
| Avg Cost / Lead (USD) | $0.000986 | $0.000986 | $+0.000000 |

## Candidate Confusion Matrix (Actual rows × Predicted cols)

| Actual \ Predicted | Hot | Warm | Cold |
|---|---:|---:|---:|
| **Hot** | 11 | 0 | 0 |
| **Warm** | 1 | 12 | 1 |
| **Cold** | 0 | 0 | 15 |

> **Note on offline runs:** When `GROQ_API_KEY` is absent in the environment, the harness runs with `provider='fake'` (deterministic rule-based extractor) so CI and offline reviewers can validate metrics math and pipeline wiring cleanly. Set `GROQ_API_KEY` in `.env` and re-run `make eval` to capture live Groq token/latency benchmarks.
