"""Deterministic evaluation metrics: confusion matrix, P/R/F1, Hot recall, extraction & routing accuracy."""

from __future__ import annotations

import math
from typing import Any

TIERS = ["hot", "warm", "cold"]


def compute_confusion_matrix(
    y_true: list[str], y_pred: list[str], labels: list[str] = TIERS
) -> dict[str, dict[str, int]]:
    matrix: dict[str, dict[str, int]] = {
        actual: {pred: 0 for pred in labels} for actual in labels
    }
    for t, p in zip(y_true, y_pred):
        if t in matrix and p in matrix[t]:
            matrix[t][p] += 1
    return matrix


def compute_classification_metrics(
    y_true: list[str], y_pred: list[str], labels: list[str] = TIERS
) -> dict[str, Any]:
    cm = compute_confusion_matrix(y_true, y_pred, labels)
    per_class: dict[str, dict[str, float]] = {}
    total = len(y_true)
    correct = sum(1 for t, p in zip(y_true, y_pred) if t == p)

    for lbl in labels:
        tp = cm[lbl][lbl]
        fp = sum(cm[other][lbl] for other in labels if other != lbl)
        fn = sum(cm[lbl][other] for other in labels if other != lbl)
        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
        per_class[lbl] = {
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "f1": round(f1, 4),
            "support": float(sum(cm[lbl].values())),
        }

    macro_f1 = sum(per_class[lbl]["f1"] for lbl in labels) / len(labels) if labels else 0.0
    accuracy = correct / total if total > 0 else 0.0
    return {
        "confusion_matrix": cm,
        "per_class": per_class,
        "accuracy": round(accuracy, 4),
        "macro_f1": round(macro_f1, 4),
        "hot_recall": per_class.get("hot", {}).get("recall", 0.0),
    }


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    idx = (len(s) - 1) * (p / 100.0)
    lo = math.floor(idx)
    hi = math.ceil(idx)
    if lo == hi:
        return round(s[lo], 2)
    return round(s[lo] + (s[hi] - s[lo]) * (idx - lo), 2)
