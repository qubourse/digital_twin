from __future__ import annotations

import time
import uuid
from dataclasses import dataclass

import httpx
from sqlalchemy import bindparam, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer

from app.core.config import Settings
from app.core.telemetry import get_tracer
from app.models.memory import MemoryEntry
from app.services.knowledge.embeddings import embed_query_vector, format_vector_sql_literal
from app.services.knowledge.retrieval import extract_query_tokens, score_chunk_content

import structlog

logger = structlog.get_logger(__name__)
tracer = get_tracer(__name__)


@dataclass(frozen=True)
class RetrievedMemory:
    entry_id: uuid.UUID
    kind: str
    content: str
    score: float


async def _search_lexical(
    session: AsyncSession,
    query: str,
    *,
    limit: int,
    candidate_limit: int,
) -> list[RetrievedMemory]:
    tokens = extract_query_tokens(query)
    if not tokens:
        return []

    conditions = [MemoryEntry.content.ilike(f"%{token}%") for token in tokens]
    stmt = (
        select(MemoryEntry)
        .where(or_(*conditions))
        .order_by(MemoryEntry.updated_at.desc())
        .limit(candidate_limit)
    )
    rows = (await session.execute(stmt)).scalars().all()

    scored: list[RetrievedMemory] = []
    for entry in rows:
        score_i = score_chunk_content(entry.content, tokens)
        if score_i <= 0:
            continue
        scored.append(
            RetrievedMemory(
                entry_id=entry.id,
                kind=entry.kind.value,
                content=entry.content,
                score=float(score_i),
            )
        )

    scored.sort(key=lambda m: (-m.score, m.entry_id))
    return scored[:limit]


async def _search_vector(
    session: AsyncSession,
    settings: Settings,
    query: str,
    *,
    limit: int,
) -> list[RetrievedMemory]:
    qvec = await embed_query_vector(
        settings,
        query,
        session=session,
        metadata={"source": "memory_retrieval"},
    )
    q_lit = format_vector_sql_literal(qvec)
    dim = int(settings.embedding_dimensions)
    order = text(f"memory_entries.embedding <=> CAST(:qv AS vector({dim}))").bindparams(
        bindparam("qv", q_lit)
    )

    stmt = (
        select(MemoryEntry)
        .options(defer(MemoryEntry.embedding))
        .where(MemoryEntry.embedding.isnot(None))
        .order_by(order)
        .limit(limit)
    )
    rows = (await session.execute(stmt)).scalars().all()

    out: list[RetrievedMemory] = []
    for rank, entry in enumerate(rows):
        sim = 1.0 / (1.0 + rank * 0.05)
        out.append(
            RetrievedMemory(
                entry_id=entry.id,
                kind=entry.kind.value,
                content=entry.content,
                score=sim,
            )
        )
    return out


async def search_memories(
    session: AsyncSession,
    query: str,
    *,
    limit: int = 3,
    candidate_limit: int = 30,
    settings: Settings | None = None,
) -> list[RetrievedMemory]:
    start = time.perf_counter()
    with tracer.start_as_current_span("memory.search") as span:
        span.set_attribute("search.top_k", limit)
        vector_enabled = (
            settings is not None
            and bool(settings.openai_api_key)
            and settings.chat_memory_vector_enabled
        )
        span.set_attribute("search.vector_enabled", vector_enabled)
        fallback_lexical = False

        use_vector = vector_enabled
        if use_vector:
            try:
                vector_hits = await _search_vector(session, settings, query, limit=limit)
                if vector_hits:
                    duration_ms = (time.perf_counter() - start) * 1000
                    span.set_attribute("search.results_count", len(vector_hits))
                    span.set_attribute("search.fallback_lexical", False)
                    logger.info(
                        "memory.search",
                        mode="vector",
                        results_count=len(vector_hits),
                        duration_ms=round(duration_ms, 2),
                    )
                    return vector_hits
            except (httpx.HTTPError, ValueError) as exc:
                fallback_lexical = True
                logger.warning(
                    "memory.search_fallback",
                    reason=str(exc),
                    mode="lexical",
                )

        results = await _search_lexical(
            session, query, limit=limit, candidate_limit=candidate_limit
        )
        duration_ms = (time.perf_counter() - start) * 1000
        span.set_attribute("search.results_count", len(results))
        span.set_attribute("search.fallback_lexical", fallback_lexical)
        logger.info(
            "memory.search",
            mode="lexical",
            results_count=len(results),
            fallback_lexical=fallback_lexical,
            duration_ms=round(duration_ms, 2),
        )
        return results
