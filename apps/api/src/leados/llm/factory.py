"""Factory selecting LLM adapter from settings/config cleanly."""

from __future__ import annotations

from leados.config import Settings
from leados.llm.adapters.fake_adapter import FakeDeterministicAdapter
from leados.llm.adapters.groq_adapter import GroqAdapter
from leados.llm.adapters.openai_compat_adapter import OpenAICompatAdapter
from leados.llm.base import LLMProvider


def build_llm_provider(settings: Settings, *, provider_override: str | None = None) -> tuple[LLMProvider, str]:
    choice = (provider_override or settings.llm_provider).lower()
    if choice == "groq":
        if settings.groq_api_key:
            return (
                GroqAdapter(api_key=settings.groq_api_key, base_url=settings.groq_base_url),
                settings.groq_default_model,
            )
        # Honest fallback when running locally without a Groq key configured
        return FakeDeterministicAdapter(), "fake-deterministic"
    if choice == "openai_compat":
        return (
            OpenAICompatAdapter(
                provider_name="openai_compat",
                api_key=settings.openai_compat_api_key,
                base_url=settings.openai_compat_base_url,
            ),
            settings.openai_compat_model or "gpt-4o-mini",
        )
    return FakeDeterministicAdapter(), "fake-deterministic"
