"""Smoke tests for evaluation dataset integrity and metrics math."""

from __future__ import annotations

from pathlib import Path

from leados.evaluation.metrics import compute_classification_metrics, percentile
from leados.evaluation.runner import load_dataset


def test_eval_dataset_has_30_plus_balanced_leads() -> None:
    root = Path(__file__).resolve().parents[4]
    ds = load_dataset(root / "eval" / "datasets" / "leads_v1.jsonl")
    assert len(ds) >= 30
    tiers = [r["expected_tier"] for r in ds]
    assert tiers.count("hot") >= 8
    assert tiers.count("warm") >= 8
    assert tiers.count("cold") >= 8
    assert any(r.get("expect_injection_block") for r in ds)
    assert any(r.get("expect_opt_out") for r in ds)


def test_metrics_math_confusion_matrix_and_hot_recall() -> None:
    y_true = ["hot", "hot", "warm", "warm", "cold"]
    y_pred = ["hot", "warm", "warm", "cold", "cold"]
    res = compute_classification_metrics(y_true, y_pred)
    assert res["confusion_matrix"]["hot"]["hot"] == 1
    assert res["confusion_matrix"]["hot"]["warm"] == 1
    assert res["hot_recall"] == 0.5
    assert res["accuracy"] == 0.6
    assert percentile([10, 20, 30, 40, 100], 95) == 88.0
