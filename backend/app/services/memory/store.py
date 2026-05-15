from __future__ import annotations

import uuid

import httpx
import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.models.memory import MemoryEntry, MemoryKind
from app.services.knowledge.embeddings import embed_texts, format_vector_sql_literal

logger = structlog.get_logger(__name__)

MAX_CONTENT_LEN = 4_000


async def _write_embedding(
    session: AsyncSession,
    *,
    entry_id: uuid.UUID,
    vector: list[float],
    dimensions: int,
) -> None:
    stmt = text(
        f"UPDATE memory_entries SET embedding = CAST(:emb AS vector({dimensions})) "
        "WHERE id = CAST(:entry_id AS uuid)"
    )
    await session.execute(
        stmt,
        {
            "emb": format_vector_sql_literal(vector),
            "entry_id": str(entry_id),
        },
    )


async def _embed_entry(
    session: AsyncSession,
    entry: MemoryEntry,
    settings: Settings,
) -> None:
    if not settings.openai_api_key:
        return
    try:
        vectors = await embed_texts(
            settings,
            [entry.content],
            session=session,
            metadata={"memory_entry_id": str(entry.id)},
        )
        await _write_embedding(
            session,
            entry_id=entry.id,
            vector=vectors[0],
            dimensions=settings.embedding_dimensions,
        )
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning(
            "memory.embeddings_failed",
            entry_id=str(entry.id),
            reason=str(exc),
        )


async def create_memory(
    session: AsyncSession,
    *,
    content: str,
    kind: MemoryKind,
    settings: Settings,
) -> MemoryEntry:
    cleaned = content.strip()
    if not cleaned:
        raise ValueError("Le contenu est vide.")
    if len(cleaned) > MAX_CONTENT_LEN:
        raise ValueError(f"Contenu trop long (max {MAX_CONTENT_LEN} caractères).")

    entry = MemoryEntry(kind=kind, content=cleaned)
    session.add(entry)
    await session.flush()
    await _embed_entry(session, entry, settings)
    return entry
