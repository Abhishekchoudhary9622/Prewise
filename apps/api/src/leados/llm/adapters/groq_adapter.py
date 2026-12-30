"""Groq LLM adapter built on the OpenAI-compatible protocol."""

from __future__ import annotations

from leados.llm.adapters.openai_compat_adapter import OpenAICompatAdapter


class GroqAdapter(OpenAICompatAdapter):
    def __init__(
        self,
        *,
        api_key: str,
        base_url: str = "https://api.groq.com/openai/v1",
    ) -> None:
        super().__init__(
            provider_name="groq",
            api_key=api_key,
            base_url=base_url,
        )
