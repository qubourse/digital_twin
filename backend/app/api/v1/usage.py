from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.services.usage.queries import (
    fetch_usage_daily,
    fetch_usage_events,
    fetch_usage_summary,
)

router = APIRouter(prefix="/usage", tags=["usage"])


def _require_db(settings: Settings) -> None:
    if not settings.database_url:
        raise HTTPException(
            status_code=503,
            detail="Database not configured (set DATABASE_URL).",
        )


def _default_range() -> tuple[datetime, datetime]:
    to_dt = datetime.now(UTC)
    from_dt = to_dt - timedelta(days=30)
    return from_dt, to_dt


class OperationBreakdownResponse(BaseModel):
    operation: str
    cost_usd: float
    tokens: int
    count: int


class UsageSummaryResponse(BaseModel):
    total_cost_usd: float
    total_tokens: int
    request_count: int
    avg_duration_ms: float
    by_operation: list[OperationBreakdownResponse]
    from_: str = Field(alias="from")
    to: str

    model_config = {"populate_by_name": True}


class DailyUsagePointResponse(BaseModel):
    date: str
    cost_usd: float
    tokens: int
    count: int


class UsageEventResponse(BaseModel):
    id: UUID
    operation: str
    model: str
    total_tokens: int
    cost_usd: float
    duration_ms: float
    created_at: str


class UsageEventsListResponse(BaseModel):
    items: list[UsageEventResponse]
    total: int
    limit: int
    offset: int


@router.get("/summary", response_model=UsageSummaryResponse)
async def usage_summary(
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[AsyncSession, Depends(get_db)],
    from_dt: datetime | None = Query(default=None, alias="from"),
    to_dt: datetime | None = Query(default=None, alias="to"),
) -> UsageSummaryResponse:
    _require_db(settings)
    default_from, default_to = _default_range()
    start = from_dt if from_dt is not None else default_from
    end = to_dt if to_dt is not None else default_to
    if start.tzinfo is None:
        start = start.replace(tzinfo=UTC)
    if end.tzinfo is None:
        end = end.replace(tzinfo=UTC)

    summary = await fetch_usage_summary(session, from_dt=start, to_dt=end)
    return UsageSummaryResponse(
        total_cost_usd=summary.total_cost_usd,
        total_tokens=summary.total_tokens,
        request_count=summary.request_count,
        avg_duration_ms=round(summary.avg_duration_ms, 2),
        by_operation=[
            OperationBreakdownResponse(
                operation=o.operation,
                cost_usd=o.cost_usd,
                tokens=o.tokens,
                count=o.count,
            )
            for o in summary.by_operation
        ],
        from_=start.isoformat(),
        to=end.isoformat(),
    )


@router.get("/daily", response_model=list[DailyUsagePointResponse])
async def usage_daily(
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[AsyncSession, Depends(get_db)],
    from_dt: datetime | None = Query(default=None, alias="from"),
    to_dt: datetime | None = Query(default=None, alias="to"),
) -> list[DailyUsagePointResponse]:
    _require_db(settings)
    default_from, default_to = _default_range()
    start = from_dt if from_dt is not None else default_from
    end = to_dt if to_dt is not None else default_to
    if start.tzinfo is None:
        start = start.replace(tzinfo=UTC)
    if end.tzinfo is None:
        end = end.replace(tzinfo=UTC)

    points = await fetch_usage_daily(session, from_dt=start, to_dt=end)
    return [
        DailyUsagePointResponse(
            date=p.date,
            cost_usd=p.cost_usd,
            tokens=p.tokens,
            count=p.count,
        )
        for p in points
    ]


@router.get("/events", response_model=UsageEventsListResponse)
async def usage_events(
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[AsyncSession, Depends(get_db)],
    from_dt: datetime | None = Query(default=None, alias="from"),
    to_dt: datetime | None = Query(default=None, alias="to"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> UsageEventsListResponse:
    _require_db(settings)
    default_from, default_to = _default_range()
    start = from_dt if from_dt is not None else default_from
    end = to_dt if to_dt is not None else default_to
    if start.tzinfo is None:
        start = start.replace(tzinfo=UTC)
    if end.tzinfo is None:
        end = end.replace(tzinfo=UTC)

    events, total = await fetch_usage_events(
        session, from_dt=start, to_dt=end, limit=limit, offset=offset
    )
    return UsageEventsListResponse(
        items=[
            UsageEventResponse(
                id=e.id,
                operation=e.operation.value,
                model=e.model,
                total_tokens=e.total_tokens,
                cost_usd=float(e.cost_usd),
                duration_ms=e.duration_ms,
                created_at=e.created_at.isoformat(),
            )
            for e in events
        ],
        total=total,
        limit=limit,
        offset=offset,
    )
