"""Provider-independent LLM abstraction protocol and response DTOs."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Generic, Protocol, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


@dataclass(frozen=True)
class StructuredLLMResult(Generic[T]):
    parsed: T | None
    raw_text: str
    provider: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: int = 0
    cost_usd: float = 0.0
    parse_error: str | None = None
    metadata: dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class TextLLMResult:
    text: str
    provider: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: int = 0
    cost_usd: float = 0.0


class LLMProvider(Protocol):
    """Strict interface implemented by Groq, OpenAI-compatible, and Fake adapters.

    No LLM adapter is allowed to accept DB connections or tool bindings for state mutation.
    """

    provider_name: str

    async def generate_structured(
        self,
        *,
        model: str,
        system_prompt: str,
        user_content: str,
        response_schema: type[T],
        temperature: float = 0.0,
        timeout_s: float = 15.0,
    ) -> StructuredLLMResult[T]: ...

    async def generate_text(
        self,
        *,
        model: str,
        system_prompt: str,
        user_content: str,
        temperature: float = 0.2,
        max_tokens: int = 350,
        timeout_s: float = 15.0,
    ) -> TextLLMResult: ...
