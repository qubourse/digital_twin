from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.usage import UsageEvent, UsageOperation
from app.services.usage.pricing import estimate_cost_usd


def parse_usage_dict(usage: dict[str, Any] | None) -> tuple[int, int, int]:
    if not usage:
        return 0, 0, 0
    prompt = int(usage.get("prompt_tokens") or 0)
    completion = int(usage.get("completion_tokens") or 0)
    total = int(usage.get("total_tokens") or (prompt + completion))
    return prompt, completion, total


async def record_usage_event(
    session: AsyncSession,
    *,
    operation: UsageOperation,
    provider: str,
    model: str,
    usage: dict[str, Any] | None,
    duration_ms: float,
    metadata: dict[str, Any] | None = None,
) -> UsageEvent:
    prompt_tokens, completion_tokens, total_tokens = parse_usage_dict(usage)
    cost_usd = estimate_cost_usd(
        model=model,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        operation=operation,
    )
    event = UsageEvent(
        operation=operation,
        provider=provider,
        model=model,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=total_tokens,
        cost_usd=cost_usd,
        duration_ms=round(duration_ms, 2),
        metadata_=metadata,
    )
    session.add(event)
    return event
