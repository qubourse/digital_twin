from __future__ import annotations

import re
import time
import uuid
from dataclasses import dataclass

import httpx
from sqlalchemy import bindparam, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer, selectinload

from app.core.config import Settings
from app.core.telemetry import get_tracer
from app.models.knowledge import KnowledgeChunk, KnowledgeItem
from app.services.knowledge.embeddings import embed_query_vector, format_vector_sql_literal

import structlog

logger = structlog.get_logger(__name__)
tracer = get_tracer(__name__)

_TOKEN_RE = re.compile(r"[a-zA-Z0-9àâäéèêëïîôùûüçÀÂÄÉÈÊËÏÎÔÙÛÜÇ]+", re.UNICODE)
_MIN_TOKEN_LEN = 3
_MAX_TOKENS = 12


@dataclass(frozen=True)
class RetrievedChunk:
    chunk_id: uuid.UUID
    item_id: uuid.UUID
    title: str | None
    source_type: str
    content: str
    score: float


def extract_query_tokens(query: str) -> list[str]:
    seen: set[str] = set()
    tokens: list[str] = []
    for match in _TOKEN_RE.finditer(query):
        token = match.group(0).lower()
        if len(token) < _MIN_TOKEN_LEN or token in seen:
            continue
        seen.add(token)
        tokens.append(token)
        if len(tokens) >= _MAX_TOKENS:
            break
    return tokens


def score_chunk_content(content: str, tokens: list[str]) -> int:
    if not tokens:
        return 0
    lowered = content.lower()
    return sum(lowered.count(token) for token in tokens)


async def _search_lexical(
    session: AsyncSession,
    query: str,
    *,
    limit: int,
    candidate_limit: int,
) -> list[RetrievedChunk]:
    tokens = extract_query_tokens(query)
    if not tokens:
        return []

    conditions = [KnowledgeChunk.content.ilike(f"%{token}%") for token in tokens]
    stmt = (
        select(KnowledgeChunk)
        .join(KnowledgeItem)
        .options(selectinload(KnowledgeChunk.item))
        .where(or_(*conditions))
        .limit(candidate_limit)
    )
    result = await session.execute(stmt)
    rows = result.scalars().all()

    scored: list[RetrievedChunk] = []
    for chunk in rows:
        score_i = score_chunk_content(chunk.content, tokens)
        if score_i <= 0:
            continue
        item = chunk.item
        scored.append(
            RetrievedChunk(
                chunk_id=chunk.id,
                item_id=item.id,
                title=item.title,
                source_type=item.source_type.value,
                content=chunk.content,
                score=float(score_i),
            )
        )

    scored.sort(key=lambda c: (-c.score, c.item_id, c.chunk_id))
    return scored[:limit]


async def _search_vector(
    session: AsyncSession,
    settings: Settings,
    query: str,
    *,
    limit: int,
) -> list[RetrievedChunk]:
    qvec = await embed_query_vector(
        settings,
        query,
        session=session,
        metadata={"source": "knowledge_retrieval"},
    )
    q_lit = format_vector_sql_literal(qvec)
    dim = int(settings.embedding_dimensions)
    order = text(
        f"knowledge_chunks.embedding <=> CAST(:qv AS vector({dim}))"
    ).bindparams(bindparam("qv", q_lit))

    stmt = (
        select(KnowledgeChunk)
        .join(KnowledgeItem)
        .options(selectinload(KnowledgeChunk.item), defer(KnowledgeChunk.embedding))
        .where(KnowledgeChunk.embedding.isnot(None))
        .order_by(order)
        .limit(limit)
    )
    result = await session.execute(stmt)
    rows = result.scalars().all()

    out: list[RetrievedChunk] = []
    for rank, chunk in enumerate(rows):
        item = chunk.item
        sim = 1.0 / (1.0 + rank * 0.05)
        out.append(
            RetrievedChunk(
                chunk_id=chunk.id,
                item_id=item.id,
                title=item.title,
                source_type=item.source_type.value,
                content=chunk.content,
                score=sim,
            )
        )
    return out


async def search_knowledge(
    session: AsyncSession,
    query: str,
    *,
    limit: int = 5,
    candidate_limit: int = 50,
    settings: Settings | None = None,
) -> list[RetrievedChunk]:
    start = time.perf_counter()
    with tracer.start_as_current_span("knowledge.search") as span:
        span.set_attribute("search.top_k", limit)
        vector_enabled = (
            settings is not None
            and bool(settings.openai_api_key)
            and settings.chat_knowledge_vector_enabled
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
                        "knowledge.search",
                        mode="vector",
                        results_count=len(vector_hits),
                        duration_ms=round(duration_ms, 2),
                    )
                    return vector_hits
            except (httpx.HTTPError, ValueError) as exc:
                fallback_lexical = True
                logger.warning(
                    "knowledge.search_fallback",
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
            "knowledge.search",
            mode="lexical",
            results_count=len(results),
            fallback_lexical=fallback_lexical,
            duration_ms=round(duration_ms, 2),
        )
        return results
