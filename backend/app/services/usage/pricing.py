from __future__ import annotations

from dataclasses import dataclass

import structlog

from app.models.usage import UsageOperation

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class ModelRates:
    input_per_million: float
    output_per_million: float = 0.0


# Tarifs indicatifs USD / 1M tokens (OpenAI, mars 2025 — à ajuster si besoin).
_DEFAULT_RATES: dict[str, ModelRates] = {
    "gpt-4o-mini": ModelRates(input_per_million=0.15, output_per_million=0.60),
    "gpt-4o": ModelRates(input_per_million=2.50, output_per_million=10.00),
    "gpt-4.1-mini": ModelRates(input_per_million=0.40, output_per_million=1.60),
    "text-embedding-3-small": ModelRates(input_per_million=0.02),
    "text-embedding-3-large": ModelRates(input_per_million=0.13),
}


def _lookup_rates(model: str) -> ModelRates | None:
    key = model.strip().lower()
    if key in _DEFAULT_RATES:
        return _DEFAULT_RATES[key]
    for prefix, rates in _DEFAULT_RATES.items():
        if key.startswith(prefix):
            return rates
    return None


def estimate_cost_usd(
    *,
    model: str,
    prompt_tokens: int,
    completion_tokens: int,
    operation: UsageOperation,
) -> float:
    rates = _lookup_rates(model)
    if rates is None:
        logger.warning("usage.unknown_model_pricing", model=model, operation=operation.value)
        return 0.0

    prompt = max(0, prompt_tokens)
    completion = max(0, completion_tokens)

    if operation == UsageOperation.embedding:
        total = prompt + completion
        return round(total * rates.input_per_million / 1_000_000, 6)

    cost = prompt * rates.input_per_million / 1_000_000
    if rates.output_per_million:
        cost += completion * rates.output_per_million / 1_000_000
    return round(cost, 6)
