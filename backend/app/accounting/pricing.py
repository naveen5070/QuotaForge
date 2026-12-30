"""Exact Decimal-based token cost calculation in integer micro-dollars (1 USD = 1,000,000 micros)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal

from app.models import ModelCatalog, ModelPricingVersion
from app.providers.base import NormalizedUsage

_ONE_MILLION = Decimal("1000000")


@dataclass(frozen=True)
class CostBreakdown:
    input_cost_micros: int
    cached_cost_micros: int
    output_cost_micros: int
    reasoning_cost_micros: int
    total_cost_micros: int


def _tokens_to_micros(tokens: int, cost_per_million_micros: int, rounding: str) -> int:
    if tokens <= 0 or cost_per_million_micros <= 0:
        return 0
    exact = (Decimal(tokens) * Decimal(cost_per_million_micros)) / _ONE_MILLION
    return int(exact.quantize(Decimal("1"), rounding=rounding))


def estimate_reservation_micros(
    *,
    estimated_input_tokens: int,
    max_output_tokens: int,
    model: ModelCatalog,
    pricing: ModelPricingVersion,
) -> int:
    """Compute a conservative upper-bound reservation in micro-dollars."""
    input_micros = _tokens_to_micros(
        estimated_input_tokens, pricing.input_cost_per_million_micros, ROUND_CEILING
    )
    output_micros = _tokens_to_micros(
        max_output_tokens, pricing.output_cost_per_million_micros, ROUND_CEILING
    )
    reasoning_micros = 0
    if model.supports_reasoning_tokens:
        rate = pricing.reasoning_cost_per_million_micros or pricing.output_cost_per_million_micros
        reasoning_micros = _tokens_to_micros(max_output_tokens, rate, ROUND_CEILING)

    total = input_micros + output_micros + reasoning_micros
    if total == 0 and (
        pricing.input_cost_per_million_micros > 0 or pricing.output_cost_per_million_micros > 0
    ):
        return 1
    return total


def calculate_actual_cost_micros(
    usage: NormalizedUsage,
    pricing: ModelPricingVersion,
) -> CostBreakdown | None:
    """Calculate exact cost breakdown from provider usage metadata.

    Returns None when provider usage metadata is unavailable (never fabricates usage).
    """
    if (
        not usage.usage_metadata_available
        or usage.input_tokens is None
        or usage.output_tokens is None
    ):
        return None

    cached = max(0, min(usage.cached_tokens, usage.input_tokens))
    non_cached_input = max(0, usage.input_tokens - cached)

    input_micros = _tokens_to_micros(
        non_cached_input, pricing.input_cost_per_million_micros, ROUND_HALF_UP
    )
    cached_micros = _tokens_to_micros(
        cached, pricing.cached_input_cost_per_million_micros, ROUND_HALF_UP
    )
    output_micros = _tokens_to_micros(
        usage.output_tokens, pricing.output_cost_per_million_micros, ROUND_HALF_UP
    )
    reasoning_rate = (
        pricing.reasoning_cost_per_million_micros or pricing.output_cost_per_million_micros
    )
    reasoning_micros = _tokens_to_micros(usage.reasoning_tokens, reasoning_rate, ROUND_HALF_UP)

    total = input_micros + cached_micros + output_micros + reasoning_micros
    return CostBreakdown(
        input_cost_micros=input_micros,
        cached_cost_micros=cached_micros,
        output_cost_micros=output_micros,
        reasoning_cost_micros=reasoning_micros,
        total_cost_micros=total,
    )
