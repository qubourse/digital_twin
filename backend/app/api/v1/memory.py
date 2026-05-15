from typing import Annotated
from uuid import UUID

import structlog
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.memory import MemoryEntry, MemoryKind
from app.services.memory.store import create_memory

logger = structlog.get_logger(__name__)
router = APIRouter(prefix="/memory", tags=["memory"])


class MemoryCreateRequest(BaseModel):
    content: str = Field(..., min_length=1, max_length=4_000)
    kind: MemoryKind = Field(default=MemoryKind.fact)


class MemoryEntryResponse(BaseModel):
    id: UUID
    kind: MemoryKind
    content: str
    created_at: str
    updated_at: str


def _require_db(settings: Settings) -> None:
    if not settings.database_url:
        raise HTTPException(
            status_code=503,
            detail="Database not configured (set DATABASE_URL).",
        )


def _to_response(entry: MemoryEntry) -> MemoryEntryResponse:
    return MemoryEntryResponse(
        id=entry.id,
        kind=entry.kind,
        content=entry.content,
        created_at=entry.created_at.isoformat(),
        updated_at=entry.updated_at.isoformat(),
    )


def _value_error_to_http(exc: ValueError) -> HTTPException:
    return HTTPException(status_code=400, detail=str(exc))


@router.post("", response_model=MemoryEntryResponse, summary="Créer une entrée mémoire")
async def create_memory_entry(
    body: MemoryCreateRequest,
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> MemoryEntryResponse:
    _require_db(settings)
    try:
        async with session.begin():
            entry = await create_memory(
                session,
                content=body.content,
                kind=body.kind,
                settings=settings,
            )
    except ValueError as exc:
        raise _value_error_to_http(exc) from exc
    logger.info("memory.create", entry_id=str(entry.id), kind=entry.kind.value)
    return _to_response(entry)


@router.get("", response_model=list[MemoryEntryResponse], summary="Lister la mémoire")
async def list_memory_entries(
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[AsyncSession, Depends(get_db)],
    limit: int = 50,
) -> list[MemoryEntryResponse]:
    _require_db(settings)
    limit = min(max(limit, 1), 100)
    stmt = (
        select(MemoryEntry)
        .options(defer(MemoryEntry.embedding))
        .order_by(MemoryEntry.updated_at.desc())
        .limit(limit)
    )
    entries = (await session.execute(stmt)).scalars().all()
    logger.info("memory.list", count=len(entries), limit=limit)
    return [_to_response(e) for e in entries]


@router.delete(
    "/{entry_id}",
    status_code=204,
    summary="Supprimer une entrée",
)
async def delete_memory_entry(
    entry_id: UUID,
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> Response:
    _require_db(settings)
    async with session.begin():
        entry = await session.get(MemoryEntry, entry_id)
        if entry is None:
            raise HTTPException(status_code=404, detail="Entrée mémoire introuvable.")
        await session.delete(entry)
    logger.info("memory.delete", entry_id=str(entry_id))
    return Response(status_code=204)
