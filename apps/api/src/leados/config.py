"""Strict environment-backed settings with fail-fast safety validation."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Environment
    app_env: Literal["local", "test", "staging", "production"] = "local"
    log_level: str = "INFO"
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    cors_origins: str = "http://localhost:3000"

    # Auth & security
    demo_auth_bypass: bool = False
    demo_user_role: Literal["admin", "reviewer", "viewer"] = "admin"
    seed_demo_data: bool = False
    eval_report_path: str = "../../eval/reports/latest_comparison.json"
    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""
    supabase_jwt_secret: str = ""
    webhook_verify_token: str = "dev-verify-token"
    webhook_hmac_secret: str = "dev-hmac-secret-change-me-in-production-32b"
    form_api_key: str = ""

    # Storage
    database_url: str = ""
    test_database_url: str = ""
    db_pool_min: int = 2
    db_pool_max: int = 10
    storage_backend: Literal["auto", "postgres", "memory"] = "auto"

    # LLM Providers
    llm_provider: Literal["groq", "openai_compat", "fake"] = "groq"
    groq_api_key: str = ""
    groq_base_url: str = "https://api.groq.com/openai/v1"
    groq_default_model: str = "llama-3.3-70b-versatile"
    groq_fast_model: str = "llama-3.1-8b-instant"
    openai_compat_api_key: str = ""
    openai_compat_base_url: str = ""
    openai_compat_model: str = ""
    default_prompt_version: str = "qualification_v2"
    default_rubric_version: str = "rubric_v1"
    llm_timeout_seconds: float = Field(default=15.0, ge=1.0, le=120.0)
    llm_max_repair_attempts: int = Field(default=2, ge=0, le=4)

    # Outbox / Execution
    outbox_poll_interval_seconds: float = Field(default=5.0, ge=0.5, le=60.0)
    outbox_max_attempts: int = Field(default=4, ge=1, le=10)
    outbox_stale_lock_seconds: int = Field(default=300, ge=30, le=3600)
    messaging_adapter: Literal["mock", "resend"] = "mock"
    resend_api_key: str = ""
    resend_from_email: str = "leads@example.com"
    calendar_adapter: Literal["mock", "calcom"] = "mock"
    calcom_api_key: str = ""

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def effective_storage_backend(self) -> Literal["postgres", "memory"]:
        if self.storage_backend == "auto":
            return "postgres" if self.database_url else "memory"
        return self.storage_backend

    @model_validator(mode="after")
    def _validate_security_posture(self) -> Settings:
        if self.demo_auth_bypass and self.app_env in {"staging", "production"}:
            raise ValueError(
                "DEMO_AUTH_BYPASS=true is strictly forbidden in staging/production"
            )
        if self.app_env in {"staging", "production"}:
            if not self.supabase_jwt_secret:
                raise ValueError("SUPABASE_JWT_SECRET is required in staging/production")
            if self.webhook_hmac_secret.startswith(("dev-hmac-secret", "change-me")):
                raise ValueError("Default WEBHOOK_HMAC_SECRET cannot be used in staging/production")
            if not self.database_url:
                raise ValueError("DATABASE_URL is required in staging/production")
            if self.llm_provider == "groq" and not self.groq_api_key:
                raise ValueError("GROQ_API_KEY is required when LLM_PROVIDER=groq")
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
