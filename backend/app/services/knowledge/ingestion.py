from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

import httpx
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.telemetry import get_tracer
from app.models.knowledge import KnowledgeChunk, KnowledgeItem, KnowledgeSourceType
from app.services.knowledge.chunking import chunk_text
from app.services.knowledge.embeddings import embed_texts, format_vector_sql_literal

import structlog

logger = structlog.get_logger(__name__)
tracer = get_tracer(__name__)


@dataclass(frozen=True)
class IngestionResult:
    item_id: UUID
    chunk_count: int
    content_preview: str


def make_preview(text: str, max_len: int = 400) -> str:
    compact = " ".join(text.split())
    if len(compact) <= max_len:
        return compact
    return compact[: max_len - 1] + "…"


async def _write_embeddings_raw_sql(
    session: AsyncSession,
    *,
    item_id: UUID,
    vectors: list[list[float]],
    dimensions: int,
) -> None:
    stmt = text(
        f"UPDATE knowledge_chunks SET embedding = CAST(:emb AS vector({dimensions})) "
        "WHERE knowledge_item_id = CAST(:item_id AS uuid) AND chunk_index = :idx"
    )
    for idx, vec in enumerate(vectors):
        await session.execute(
            stmt,
            {
                "emb": format_vector_sql_literal(vec),
                "item_id": str(item_id),
                "idx": idx,
            },
        )


async def ingest_text(
    session: AsyncSession,
    *,
    source_type: KnowledgeSourceType,
    text: str,
    title: str | None = None,
    source_uri: str | None = None,
    mime_type: str | None = None,
    settings: Settings | None = None,
) -> IngestionResult:
    with tracer.start_as_current_span("knowledge.ingest") as span:
        span.set_attribute("ingest.source_type", source_type.value)
        cleaned = text.strip()
        if not cleaned:
            raise ValueError("Le contenu est vide après extraction.")

        chunks = chunk_text(cleaned)
        span.set_attribute("ingest.chunk_count", len(chunks))
        item = KnowledgeItem(
            source_type=source_type,
            title=title,
            source_uri=source_uri,
            mime_type=mime_type,
            content_preview=make_preview(cleaned),
        )
        session.add(item)
        await session.flush()

        for index, content in enumerate(chunks):
            session.add(
                KnowledgeChunk(
                    knowledge_item_id=item.id,
                    chunk_index=index,
                    content=content,
                )
            )
        await session.flush()

        if settings and settings.openai_api_key:
            try:
                vectors = await embed_texts(
                    settings,
                    chunks,
                    session=session,
                    metadata={"knowledge_item_id": str(item.id)},
                )
                await _write_embeddings_raw_sql(
                    session,
                    item_id=item.id,
                    vectors=vectors,
                    dimensions=settings.embedding_dimensions,
                )
            except (httpx.HTTPError, ValueError) as exc:
                logger.warning(
                    "ingest.embeddings_failed",
                    item_id=str(item.id),
                    reason=str(exc),
                )

        logger.info(
            "ingest.chunks_created",
            item_id=str(item.id),
            source_type=source_type.value,
            chunk_count=len(chunks),
            title=title,
        )
        return IngestionResult(
            item_id=item.id,
            chunk_count=len(chunks),
            content_preview=item.content_preview or "",
        )
