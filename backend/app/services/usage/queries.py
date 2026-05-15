from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.usage import UsageEvent, UsageOperation


@dataclass(frozen=True)
class OperationBreakdown:
    operation: str
    cost_usd: float
    tokens: int
    count: int


@dataclass(frozen=True)
class UsageSummary:
    total_cost_usd: float
    total_tokens: int
    request_count: int
    avg_duration_ms: float
    by_operation: list[OperationBreakdown]


@dataclass(frozen=True)
class DailyUsagePoint:
    date: str
    cost_usd: float
    tokens: int
    count: int


def _float_cost(value: Decimal | float | int | None) -> float:
    if value is None:
        return 0.0
    return float(value)


def _base_filter(from_dt: datetime, to_dt: datetime):
    return UsageEvent.created_at >= from_dt, UsageEvent.created_at <= to_dt


async def fetch_usage_summary(
    session: AsyncSession,
    *,
    from_dt: datetime,
    to_dt: datetime,
) -> UsageSummary:
    filters = _base_filter(from_dt, to_dt)

    totals = await session.execute(
        select(
            func.coalesce(func.sum(UsageEvent.cost_usd), 0),
            func.coalesce(func.sum(UsageEvent.total_tokens), 0),
            func.count(UsageEvent.id),
            func.coalesce(func.avg(UsageEvent.duration_ms), 0),
        ).where(*filters)
    )
    total_cost, total_tokens, request_count, avg_duration = totals.one()

    op_rows = await session.execute(
        select(
            UsageEvent.operation,
            func.coalesce(func.sum(UsageEvent.cost_usd), 0),
            func.coalesce(func.sum(UsageEvent.total_tokens), 0),
            func.count(UsageEvent.id),
        )
        .where(*filters)
        .group_by(UsageEvent.operation)
        .order_by(func.sum(UsageEvent.cost_usd).desc())
    )
    by_operation = [
        OperationBreakdown(
            operation=row[0].value if isinstance(row[0], UsageOperation) else str(row[0]),
            cost_usd=_float_cost(row[1]),
            tokens=int(row[2] or 0),
            count=int(row[3] or 0),
        )
        for row in op_rows.all()
    ]

    return UsageSummary(
        total_cost_usd=_float_cost(total_cost),
        total_tokens=int(total_tokens or 0),
        request_count=int(request_count or 0),
        avg_duration_ms=float(avg_duration or 0),
        by_operation=by_operation,
    )


async def fetch_usage_daily(
    session: AsyncSession,
    *,
    from_dt: datetime,
    to_dt: datetime,
) -> list[DailyUsagePoint]:
    day = func.date_trunc("day", UsageEvent.created_at)
    rows = await session.execute(
        select(
            day,
            func.coalesce(func.sum(UsageEvent.cost_usd), 0),
            func.coalesce(func.sum(UsageEvent.total_tokens), 0),
            func.count(UsageEvent.id),
        )
        .where(*_base_filter(from_dt, to_dt))
        .group_by(day)
        .order_by(day)
    )
    points: list[DailyUsagePoint] = []
    for row in rows.all():
        dt = row[0]
        date_str = dt.date().isoformat() if hasattr(dt, "date") else str(dt)[:10]
        points.append(
            DailyUsagePoint(
                date=date_str,
                cost_usd=_float_cost(row[1]),
                tokens=int(row[2] or 0),
                count=int(row[3] or 0),
            )
        )
    return points


async def fetch_usage_events(
    session: AsyncSession,
    *,
    from_dt: datetime,
    to_dt: datetime,
    limit: int,
    offset: int,
) -> tuple[list[UsageEvent], int]:
    filters = _base_filter(from_dt, to_dt)
    total = await session.scalar(
        select(func.count(UsageEvent.id)).where(*filters)
    )
    rows = await session.scalars(
        select(UsageEvent)
        .where(*filters)
        .order_by(UsageEvent.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(rows.all()), int(total or 0)
