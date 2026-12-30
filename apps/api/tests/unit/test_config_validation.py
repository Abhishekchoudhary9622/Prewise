"""Unit tests verifying fail-fast environment and security posture validation."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from leados.config import Settings


def test_production_rejects_demo_auth_bypass() -> None:
    with pytest.raises(ValidationError, match="DEMO_AUTH_BYPASS"):
        Settings(
            _env_file=None,
            app_env="production",
            demo_auth_bypass=True,
            supabase_jwt_secret="super-secret-jwt-key",
            webhook_hmac_secret="a-real-production-hmac-secret-over-32-chars",
            database_url="postgresql://user:pass@host/db",
            llm_provider="fake",
        )


def test_production_rejects_default_hmac_secret() -> None:
    with pytest.raises(ValidationError, match="WEBHOOK_HMAC_SECRET"):
        Settings(
            _env_file=None,
            app_env="production",
            demo_auth_bypass=False,
            supabase_jwt_secret="super-secret-jwt-key",
            database_url="postgresql://user:pass@host/db",
            llm_provider="fake",
        )


def test_production_rejects_placeholder_hmac_secret() -> None:
    with pytest.raises(ValidationError, match="WEBHOOK_HMAC_SECRET"):
        Settings(
            _env_file=None,
            app_env="production",
            demo_auth_bypass=False,
            supabase_jwt_secret="super-secret-jwt-key",
            webhook_hmac_secret="change-me-hmac-secret-at-least-32-chars",
            database_url="postgresql://user:pass@host/db",
            llm_provider="fake",
        )


def test_production_requires_groq_key_when_groq_enabled() -> None:
    with pytest.raises(ValidationError, match="GROQ_API_KEY"):
        Settings(
            _env_file=None,
            app_env="staging",
            demo_auth_bypass=False,
            supabase_jwt_secret="super-secret-jwt-key",
            webhook_hmac_secret="a-real-staging-hmac-secret-over-32-chars",
            database_url="postgresql://user:pass@host/db",
            llm_provider="groq",
            groq_api_key="",
        )
