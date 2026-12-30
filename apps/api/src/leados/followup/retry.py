"""Transient vs permanent error taxonomy and bounded exponential backoff."""

from __future__ import annotations

import random
from enum import StrEnum


class FailureKind(StrEnum):
    TRANSIENT = "transient"
    PERMANENT = "permanent"


class TransientDeliveryError(RuntimeError):
    """Retryable error (rate limit, timeout, 5xx)."""


class PermanentDeliveryError(RuntimeError):
    """Non-retryable error (bad recipient, rejected payload, auth misconfig)."""


def classify_exception(exc: BaseException) -> FailureKind:
    if isinstance(exc, TransientDeliveryError):
        return FailureKind.TRANSIENT
    if isinstance(exc, PermanentDeliveryError):
        return FailureKind.PERMANENT
    if isinstance(exc, (TimeoutError, ConnectionError)):
        return FailureKind.TRANSIENT
    msg = str(exc).lower()
    if any(tok in msg for tok in ("429", "rate limit", "timeout", "502", "503", "504", "temporar")):
        return FailureKind.TRANSIENT
    return FailureKind.PERMANENT


def compute_backoff_seconds(
    attempt: int,
    *,
    base_seconds: float = 2.0,
    cap_seconds: float = 300.0,
    jitter: bool = True,
) -> float:
    """Bounded exponential backoff with full jitter."""
    exp = min(cap_seconds, base_seconds * (2 ** max(0, attempt - 1)))
    if not jitter:
        return round(exp, 3)
    return round(random.uniform(0.5 * exp, exp), 3)
