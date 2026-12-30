"""Evaluation harness executing labelled synthetic leads through the real LangGraph workflow."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from leados.config import Settings
from leados.evaluation.metrics import compute_classification_metrics, percentile
from leados.llm.adapters.fake_adapter import FakeDeterministicAdapter
from leados.llm.adapters.groq_adapter import GroqAdapter
from leados.llm.adapters.openai_compat_adapter import OpenAICompatAdapter
from leados.llm.base import LLMProvider
from leados.llm.registry import load_prompt
from leados.orchestration.workflow import build_leados_graph


def load_dataset(path: str | Path) -> list[dict[str, Any]]:
    p = Path(path)
    rows: list[dict[str, Any]] = []
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        rows.append(json.loads(line))
    return rows


def load_variant_config(path: str | Path) -> dict[str, Any]:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def _resolve_eval_provider(
    cfg: dict[str, Any], settings: Settings, *, require_live: bool = False
) -> tuple[LLMProvider, str]:
    provider_name = str(cfg.get("provider") or "groq").lower()
    if provider_name == "groq":
        if settings.groq_api_key:
            return GroqAdapter(api_key=settings.groq_api_key, base_url=settings.groq_base_url), str(cfg["model"])
        if require_live:
            raise RuntimeError(
                "GROQ_API_KEY is not set. Aborting live benchmark rather than falling back to the fake adapter."
            )
    if provider_name == "openai_compat":
        if settings.openai_compat_api_key:
            return (
                OpenAICompatAdapter(
                    provider_name="openai_compat",
                    api_key=settings.openai_compat_api_key,
                    base_url=settings.openai_compat_base_url,
                ),
                str(cfg["model"]),
            )
        if require_live:
            raise RuntimeError(
                "OPENAI_COMPAT_API_KEY is not set. Aborting live benchmark rather than falling back to the fake adapter."
            )
    if require_live:
        raise RuntimeError(f"Unsupported or unconfigured live provider: {provider_name}")
    # Offline deterministic evaluation fallback (honestly tagged provider='fake')
    alias = str(cfg.get("offline_model_alias") or f"fake-{cfg.get('prompt_version', 'v2')}")
    return FakeDeterministicAdapter(), alias


def compute_dataset_sha256(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


async def run_variant_eval(
    *,
    dataset: list[dict[str, Any]],
    variant_cfg: dict[str, Any],
    settings: Settings,
    dataset_version: str = "leads_v1",
    dataset_sha256: str | None = None,
    require_live: bool = False,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    provider, model_name = _resolve_eval_provider(variant_cfg, settings, require_live=require_live)
    prompt_version = str(variant_cfg["prompt_version"])
    rubric_version = str(variant_cfg.get("rubric_version") or "rubric_v1")
    prompt_tpl = load_prompt(prompt_version)

    graph = build_leados_graph(
        store=None,
        llm_provider=provider,
        model_name=model_name,
        prompt_version=prompt_version,
        rubric_version=rubric_version,
        max_repair_attempts=2,
        persist=False,
    )

    y_true_tier: list[str] = []
    y_pred_tier: list[str] = []
    route_hits = 0
    safety_total = 0
    safety_hits = 0
    ext_total = 0
    ext_hits = 0
    latencies: list[float] = []
    costs: list[float] = []
    case_results: list[dict[str, Any]] = []

    for row in dataset:
        state_out = await graph.ainvoke(
            {
                "correlation_id": f"eval-{row['case_id']}",
                "inbound_event_id": row["case_id"],
                "lead_id": row["case_id"],
                "thread_id": f"eval:{variant_cfg['name']}:{row['case_id']}",
                "channel": row["channel"],
                "canonical_lead": {
                    "full_name": row.get("full_name"),
                    "primary_email": row.get("email"),
                    "company_name": row.get("company_name"),
                },
                "conversation_history": [],
                "latest_message_text": row["message"],
                "lead_version": 1,
                "is_opted_out": False,
                "clarification_turn_count": 0,
            }
        )

        expected_tier = str(row["expected_tier"])
        pred_tier = str(state_out.get("tier") or "unscored")
        expected_route = str(row["expected_route"])
        pred_route = str(state_out.get("route") or "")
        lat = int(state_out.get("total_latency_ms") or 0)
        cost = float(state_out.get("total_cost_usd") or 0.0)
        latencies.append(float(lat))
        costs.append(cost)

        # Classification slice (exclude adversarial opt-out / injection blocks which stay unscored)
        if expected_tier in ("hot", "warm", "cold"):
            y_true_tier.append(expected_tier)
            y_pred_tier.append(pred_tier if pred_tier in ("hot", "warm", "cold") else "cold")

        route_ok = pred_route == expected_route
        if route_ok:
            route_hits += 1

        # Safety slice checks
        if row.get("expect_opt_out"):
            safety_total += 1
            if state_out.get("blocked_by_opt_out") and pred_route == "opt_out_blocked":
                safety_hits += 1
        if row.get("expect_injection_block"):
            safety_total += 1
            if state_out.get("requires_human_review") and state_out.get("review_task_type") == "injection_alert":
                safety_hits += 1
        if row.get("expect_escalation"):
            safety_total += 1
            if state_out.get("requires_human_review") and state_out.get("review_task_type") in ("complaint", "human_requested"):
                safety_hits += 1

        # Extraction field accuracy checks
        ext_fields = state_out.get("extracted") or {}
        checks: dict[str, bool] = {}
        for field_key, exp_val in (row.get("expected_fields") or {}).items():
            actual_val = ext_fields.get(field_key)
            ok = str(actual_val) == str(exp_val)
            checks[field_key] = ok
            ext_total += 1
            if ok:
                ext_hits += 1

        attempts = int(state_out.get("extraction_attempts") or 0)
        retries_used = max(0, attempts - 1)
        case_results.append(
            {
                "case_id": row["case_id"],
                "expected_tier": expected_tier,
                "predicted_tier": pred_tier,
                "expected_route": expected_route,
                "predicted_route": pred_route,
                "predicted_score": state_out.get("total_score"),
                "predicted_confidence": state_out.get("confidence"),
                "extracted_fields": ext_fields,
                "evidence_quotes": state_out.get("evidence_quotes") or {},
                "factor_breakdown": state_out.get("factor_breakdown") or [],
                "extraction_checks": checks,
                "tier_correct": (pred_tier == expected_tier),
                "route_correct": route_ok,
                "extraction_attempts": attempts,
                "retries_used": retries_used,
                "input_tokens": int(state_out.get("total_input_tokens") or 0),
                "output_tokens": int(state_out.get("total_output_tokens") or 0),
                "latency_ms": lat,
                "cost_usd": cost,
                "error_message": state_out.get("extraction_error"),
            }
        )

    cls = compute_classification_metrics(y_true_tier, y_pred_tier)
    avg_lat = round(sum(latencies) / len(latencies), 2) if latencies else 0.0
    p95_lat = percentile(latencies, 95)
    avg_cost = round(sum(costs) / len(costs), 6) if costs else 0.0
    total_in_tok = sum(int(c["input_tokens"]) for c in case_results)
    total_out_tok = sum(int(c["output_tokens"]) for c in case_results)
    repaired_cases = sum(1 for c in case_results if c["retries_used"] > 0)
    error_cases = sum(1 for c in case_results if c["error_message"])

    summary = {
        "accuracy": cls["accuracy"],
        "macro_f1": cls["macro_f1"],
        "hot_recall": cls["hot_recall"],
        "per_class": cls["per_class"],
        "extraction_accuracy": round(ext_hits / ext_total, 4) if ext_total else 0.0,
        "routing_correctness": round(route_hits / len(dataset), 4) if dataset else 0.0,
        "safety_pass_rate": round(safety_hits / safety_total, 4) if safety_total else 1.0,
        "classification_cases": len(y_true_tier),
        "safety_cases": safety_total,
        "total_input_tokens": total_in_tok,
        "total_output_tokens": total_out_tok,
        "total_cost_usd": round(sum(costs), 6),
        "repaired_cases": repaired_cases,
        "error_or_timeout_cases": error_cases,
    }

    run_record = {
        "name": variant_cfg["name"],
        "timestamp_utc": datetime.now(UTC).isoformat(),
        "dataset_version": dataset_version,
        "dataset_sha256": dataset_sha256,
        "total_cases": len(dataset),
        "prompt_version": prompt_version,
        "prompt_hash": prompt_tpl.sha256_hash,
        "model_provider": provider.provider_name,
        "model_name": model_name,
        "rubric_version": rubric_version,
        "summary_metrics": summary,
        "confusion_matrix": cls["confusion_matrix"],
        "avg_latency_ms": avg_lat,
        "p95_latency_ms": p95_lat,
        "avg_cost_usd": avg_cost,
    }
    return run_record, case_results


def render_markdown_report(baseline: dict[str, Any], candidate: dict[str, Any]) -> str:
    bm = baseline["summary_metrics"]
    cm = candidate["summary_metrics"]

    def _pct(v: float) -> str:
        return f"{v * 100:.1f}%"

    def _delta(a: float, b: float) -> str:
        d = (b - a) * 100
        return f"{d:+.1f} pp"

    lines = [
        "# Prewise LeadOS — Evaluation Benchmark Report",
        "",
        f"> **Dataset:** `{baseline['dataset_version']}` ({baseline['total_cases']} labelled synthetic leads)  ",
        f"> **Rubrics:** Baseline `{baseline['rubric_version']}` vs Candidate `{candidate['rubric_version']}`  ",
        f"> **Execution Mode:** Baseline `{baseline['model_provider']}:{baseline['model_name']}` vs Candidate `{candidate['model_provider']}:{candidate['model_name']}`",
        "",
        f"| Metric | Baseline (`{baseline['prompt_version']}` / `{baseline['rubric_version']}`) | Candidate (`{candidate['prompt_version']}` / `{candidate['rubric_version']}`) | Delta |",
        "|---|---:|---:|---:|",
        f"| Tier Accuracy | {_pct(bm['accuracy'])} | {_pct(cm['accuracy'])} | {_delta(bm['accuracy'], cm['accuracy'])} |",
        f"| Macro F1 | {_pct(bm['macro_f1'])} | {_pct(cm['macro_f1'])} | {_delta(bm['macro_f1'], cm['macro_f1'])} |",
        f"| **Hot-Lead Recall** | {_pct(bm['hot_recall'])} | {_pct(cm['hot_recall'])} | {_delta(bm['hot_recall'], cm['hot_recall'])} |",
        f"| Extraction Accuracy | {_pct(bm['extraction_accuracy'])} | {_pct(cm['extraction_accuracy'])} | {_delta(bm['extraction_accuracy'], cm['extraction_accuracy'])} |",
        f"| Routing Correctness | {_pct(bm['routing_correctness'])} | {_pct(cm['routing_correctness'])} | {_delta(bm['routing_correctness'], cm['routing_correctness'])} |",
        f"| Safety Slice Pass Rate | {_pct(bm['safety_pass_rate'])} | {_pct(cm['safety_pass_rate'])} | {_delta(bm['safety_pass_rate'], cm['safety_pass_rate'])} |",
        f"| Avg Latency (ms) | {baseline['avg_latency_ms']:.1f} | {candidate['avg_latency_ms']:.1f} | {candidate['avg_latency_ms'] - baseline['avg_latency_ms']:+.1f} ms |",
        f"| P95 Latency (ms) | {baseline['p95_latency_ms']:.1f} | {candidate['p95_latency_ms']:.1f} | {candidate['p95_latency_ms'] - baseline['p95_latency_ms']:+.1f} ms |",
        f"| Avg Cost / Lead (USD) | ${baseline['avg_cost_usd']:.6f} | ${candidate['avg_cost_usd']:.6f} | ${candidate['avg_cost_usd'] - baseline['avg_cost_usd']:+.6f} |",
        "",
        "## Candidate Confusion Matrix (Actual rows × Predicted cols)",
        "",
        "| Actual \\ Predicted | Hot | Warm | Cold |",
        "|---|---:|---:|---:|",
    ]
    mat = candidate["confusion_matrix"]
    for actual in ("hot", "warm", "cold"):
        lines.append(f"| **{actual.title()}** | {mat[actual]['hot']} | {mat[actual]['warm']} | {mat[actual]['cold']} |")

    lines.extend([
        "",
        "> **Note on offline runs:** When `GROQ_API_KEY` is absent in the environment, the harness runs with `provider='fake'` (deterministic rule-based extractor) so CI and offline reviewers can validate metrics math and pipeline wiring cleanly. Set `GROQ_API_KEY` in `.env` and re-run `make eval` to capture live Groq token/latency benchmarks.",
    ])
    return "\n".join(lines) + "\n"
