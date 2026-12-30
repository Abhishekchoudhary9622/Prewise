# Prewise LeadOS — Evaluation Benchmark Report

> **Dataset:** `leads_v1` (46 labelled synthetic leads)  
> **Rubric:** `rubric_v1`  
> **Execution Mode:** Baseline `fake:fake-deterministic-v1` vs Candidate `fake:fake-deterministic-v2`

| Metric | Baseline (`qualification_v1`) | Candidate (`qualification_v2`) | Delta |
|---|---:|---:|---:|
| Tier Accuracy | 97.5% | 97.5% | +0.0 pp |
| Macro F1 | 97.3% | 97.3% | +0.0 pp |
| **Hot-Lead Recall** | 100.0% | 100.0% | +0.0 pp |
| Extraction Accuracy | 95.3% | 95.3% | +0.0 pp |
| Routing Correctness | 87.0% | 93.5% | +6.5 pp |
| Safety Slice Pass Rate | 100.0% | 100.0% | +0.0 pp |
| Avg Latency (ms) | 3.5 | 3.5 | -0.0 ms |
| P95 Latency (ms) | 4.0 | 4.0 | +0.0 ms |
| Avg Cost / Lead (USD) | $0.000232 | $0.000444 | $+0.000212 |

## Candidate Confusion Matrix (Actual rows × Predicted cols)

| Actual \ Predicted | Hot | Warm | Cold |
|---|---:|---:|---:|
| **Hot** | 11 | 0 | 0 |
| **Warm** | 1 | 13 | 0 |
| **Cold** | 0 | 0 | 15 |

> **Note on offline runs:** When `GROQ_API_KEY` is absent in the environment, the harness runs with `provider='fake'` (deterministic rule-based extractor) so CI and offline reviewers can validate metrics math and pipeline wiring cleanly. Set `GROQ_API_KEY` in `.env` and re-run `make eval` to capture live Groq token/latency benchmarks.
