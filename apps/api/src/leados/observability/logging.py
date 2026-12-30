"""Structured JSON logging with correlation ID propagation and PII redaction.

Uses `structlog` when installed and falls back cleanly to stdlib JSON logging
with identical correlation ID and PII-redaction semantics.
"""

from __future__ import annotations

import json
import logging
import re
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

try:
    import structlog  # type: ignore[import-not-found]
    HAS_STRUCTLOG = True
except ImportError:
    structlog = None
    HAS_STRUCTLOG = False

_correlation_id_ctx: ContextVar[str] = ContextVar("correlation_id", default="-")

EMAIL_RE = re.compile(r"\b([A-Za-z0-9._%+-]{1,2})[A-Za-z0-9._%+-]*@([A-Za-z0-9.-]+\.[A-Za-z]{2,})\b")
PHONE_RE = re.compile(r"(?<!\w)(\+?\d[\d\s\-()]{6,}\d)(?!\w)")
SECRET_KEYS = {
    "authorization",
    "x-hub-signature-256",
    "x-api-key",
    "api_key",
    "groq_api_key",
    "supabase_service_role_key",
    "supabase_jwt_secret",
    "webhook_hmac_secret",
    "password",
    "token",
}
PII_KEYS = {"email", "primary_email", "phone", "primary_phone"}


def get_correlation_id() -> str:
    return _correlation_id_ctx.get()


def set_correlation_id(cid: str) -> None:
    _correlation_id_ctx.set(cid)


def mask_email(value: str) -> str:
    return EMAIL_RE.sub(r"\1***@\2", value)


def mask_phone(value: str) -> str:
    def _repl(match: re.Match[str]) -> str:
        digits = re.sub(r"\D", "", match.group(1))
        if len(digits) < 7:
            return match.group(1)
        return f"***{digits[-4:]}"

    return PHONE_RE.sub(_repl, value)


def _redact_value(key: str, value: Any) -> Any:
    k_low = key.lower()
    if k_low in SECRET_KEYS:
        return "[REDACTED]"
    if isinstance(value, str):
        if k_low in PII_KEYS:
            return mask_email(value) if "@" in value else mask_phone(value)
        return mask_phone(mask_email(value))
    if isinstance(value, dict):
        return {k: _redact_value(k, v) for k, v in value.items()}
    if isinstance(value, list):
        return [_redact_value(key, item) for item in value]
    return value


def pii_redaction_processor(
    logger: Any, method_name: str, event_dict: dict[str, Any]
) -> dict[str, Any]:
    return {k: _redact_value(k, v) for k, v in event_dict.items()}


def add_correlation_id_processor(
    logger: Any, method_name: str, event_dict: dict[str, Any]
) -> dict[str, Any]:
    event_dict.setdefault("correlation_id", get_correlation_id())
    return event_dict


class _StructuredFallbackLogger:
    """Thin adapter exposing structlog-style kwargs on top of stdlib logging."""

    def __init__(self, logger: logging.Logger) -> None:
        self._logger = logger

    def _emit(self, level: int, event: str, **kwargs: Any) -> None:
        payload: dict[str, Any] = {
            "ts": datetime.now(UTC).isoformat(),
            "level": logging.getLevelName(level).lower(),
            "logger": self._logger.name,
            "event": event,
            "correlation_id": get_correlation_id(),
            **kwargs,
        }
        redacted = pii_redaction_processor(None, "", payload)
        self._logger.log(level, json.dumps(redacted, default=str))

    def debug(self, event: str, **kwargs: Any) -> None:
        self._emit(logging.DEBUG, event, **kwargs)

    def info(self, event: str, **kwargs: Any) -> None:
        self._emit(logging.INFO, event, **kwargs)

    def warning(self, event: str, **kwargs: Any) -> None:
        self._emit(logging.WARNING, event, **kwargs)

    def error(self, event: str, **kwargs: Any) -> None:
        self._emit(logging.ERROR, event, **kwargs)


def configure_logging(log_level: str = "INFO") -> None:
    level = getattr(logging, log_level.upper(), logging.INFO)
    logging.basicConfig(format="%(message)s", level=level)

    if HAS_STRUCTLOG:
        structlog.configure(
            processors=[
                structlog.stdlib.add_log_level,
                structlog.processors.TimeStamper(fmt="iso", utc=True),
                add_correlation_id_processor,
                pii_redaction_processor,
                structlog.processors.StackInfoRenderer(),
                structlog.processors.format_exc_info,
                structlog.processors.JSONRenderer(),
            ],
            wrapper_class=structlog.make_filtering_bound_logger(level),
            logger_factory=structlog.stdlib.LoggerFactory(),
            cache_logger_on_first_use=True,
        )


def get_logger(name: str) -> Any:
    if HAS_STRUCTLOG:
        return structlog.get_logger(name)
    return _StructuredFallbackLogger(logging.getLogger(name))
