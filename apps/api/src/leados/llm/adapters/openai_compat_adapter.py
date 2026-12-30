"""OpenAI-compatible HTTP adapter (used by Groq and swappable comparison providers)."""

from __future__ import annotations

import json
import re
import time
from typing import TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from leados.followup.retry import PermanentDeliveryError, TransientDeliveryError
from leados.llm.base import StructuredLLMResult, TextLLMResult
from leados.observability.pricing import estimate_cost_usd

T = TypeVar("T", bound=BaseModel)

JSON_FENCE_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL | re.I)


def extract_json_object(raw_text: str) -> str:
    text = (raw_text or "").strip()
    fence = JSON_FENCE_RE.search(text)
    if fence:
        return fence.group(1).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        return text[start : end + 1]
    return text


class OpenAICompatAdapter:
    """Provider-independent adapter speaking OpenAI-compatible /chat/completions."""

    def __init__(
        self,
        *,
        provider_name: str,
        api_key: str,
        base_url: str,
    ) -> None:
        self.provider_name = provider_name
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")

    async def _post_chat(
        self,
        payload: dict[str, object],
        *,
        timeout_s: float,
    ) -> dict[str, object]:
        if not self._api_key:
            raise PermanentDeliveryError(f"Missing API key for provider={self.provider_name}")

        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        url = f"{self._base_url}/chat/completions"

        try:
            async with httpx.AsyncClient(timeout=timeout_s) as client:
                resp = await client.post(url, headers=headers, json=payload)
        except (httpx.TimeoutException, httpx.ConnectError, httpx.NetworkError) as exc:
            raise TransientDeliveryError(f"{self.provider_name} network/timeout: {exc}") from exc

        if resp.status_code in (429, 500, 502, 503, 504):
            raise TransientDeliveryError(
                f"{self.provider_name} transient HTTP {resp.status_code}: {resp.text[:250]}"
            )
        if resp.status_code >= 400:
            raise PermanentDeliveryError(
                f"{self.provider_name} HTTP {resp.status_code}: {resp.text[:250]}"
            )
        return resp.json()  # type: ignore[no-any-return]

    async def generate_structured(
        self,
        *,
        model: str,
        system_prompt: str,
        user_content: str,
        response_schema: type[T],
        temperature: float = 0.0,
        timeout_s: float = 15.0,
    ) -> StructuredLLMResult[T]:
        schema_json = json.dumps(response_schema.model_json_schema(), separators=(",", ":"))
        full_system = (
            f"{system_prompt}\n\n"
            f"JSON_SCHEMA:\n{schema_json}\n"
            "Respond strictly with a single JSON object adhering to JSON_SCHEMA."
        )
        payload: dict[str, object] = {
            "model": model,
            "messages": [
                {"role": "system", "content": full_system},
                {"role": "user", "content": user_content},
            ],
            "temperature": temperature,
            "response_format": {"type": "json_object"},
        }

        t0 = time.perf_counter()
        data = await self._post_chat(payload, timeout_s=timeout_s)
        latency_ms = int((time.perf_counter() - t0) * 1000)

        choices = data.get("choices") or []
        raw_content = ""
        if isinstance(choices, list) and choices:
            msg = choices[0].get("message", {}) if isinstance(choices[0], dict) else {}
            raw_content = str(msg.get("content") or "")

        usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
        in_tok = int(usage.get("prompt_tokens") or 0)
        out_tok = int(usage.get("completion_tokens") or 0)
        cost = estimate_cost_usd(model, in_tok, out_tok)

        cleaned_json = extract_json_object(raw_content)
        try:
            parsed = response_schema.model_validate_json(cleaned_json)
            return StructuredLLMResult(
                parsed=parsed,
                raw_text=raw_content,
                provider=self.provider_name,
                model=model,
                input_tokens=in_tok,
                output_tokens=out_tok,
                latency_ms=latency_ms,
                cost_usd=cost,
            )
        except (ValidationError, ValueError) as exc:
            return StructuredLLMResult(
                parsed=None,
                raw_text=raw_content,
                provider=self.provider_name,
                model=model,
                input_tokens=in_tok,
                output_tokens=out_tok,
                latency_ms=latency_ms,
                cost_usd=cost,
                parse_error=str(exc)[:400],
            )

    async def generate_text(
        self,
        *,
        model: str,
        system_prompt: str,
        user_content: str,
        temperature: float = 0.2,
        max_tokens: int = 350,
        timeout_s: float = 15.0,
    ) -> TextLLMResult:
        payload: dict[str, object] = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content},
            ],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        t0 = time.perf_counter()
        data = await self._post_chat(payload, timeout_s=timeout_s)
        latency_ms = int((time.perf_counter() - t0) * 1000)

        choices = data.get("choices") or []
        text = ""
        if isinstance(choices, list) and choices:
            msg = choices[0].get("message", {}) if isinstance(choices[0], dict) else {}
            text = str(msg.get("content") or "").strip()

        usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
        in_tok = int(usage.get("prompt_tokens") or 0)
        out_tok = int(usage.get("completion_tokens") or 0)
        cost = estimate_cost_usd(model, in_tok, out_tok)

        return TextLLMResult(
            text=text,
            provider=self.provider_name,
            model=model,
            input_tokens=in_tok,
            output_tokens=out_tok,
            latency_ms=latency_ms,
            cost_usd=cost,
        )
