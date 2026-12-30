"""Versioned per-model token pricing ledger (USD per 1M tokens).

Prices are stored as explicit constants so cost-per-lead evaluation is
reproducible and auditable. Update when provider pricing changes.
"""

from __future__ import annotations

PRICING_VERSION = "pricing_2026_q4"

# (input_usd_per_1m, output_usd_per_1m)
MODEL_PRICING_USD_PER_1M: dict[str, tuple[float, float]] = {
    # Groq active OpenAI gpt-oss tiers (published standard rates, Dec 2026)
    "openai/gpt-oss-120b": (0.33, 0.71),
    "openai/gpt-oss-20b": (0.17, 0.36),
    # Groq legacy production & fast tiers (retained for historical reports)
    "llama-3.3-70b-versatile": (0.59, 0.79),
    "llama-3.1-8b-instant": (0.05, 0.08),
    "mixtral-8x7b-32768": (0.24, 0.24),
    "gemma2-9b-it": (0.20, 0.20),
    # Common OpenAI-compatible comparison models
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
    # Deterministic fake adapter
    "fake-deterministic": (0.0, 0.0),
}

DEFAULT_FALLBACK_PRICING = (0.59, 0.79)


def estimate_cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    """Compute estimated USD cost rounded to 6 decimal places."""
    in_rate, out_rate = MODEL_PRICING_USD_PER_1M.get(model, DEFAULT_FALLBACK_PRICING)
    cost = (max(0, input_tokens) * in_rate + max(0, output_tokens) * out_rate) / 1_000_000
    return round(cost, 6)
