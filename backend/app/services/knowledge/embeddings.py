from __future__ import annotations

import time
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.models.usage import UsageOperation
from app.services.knowledge.constants import EMBEDDING_DIMENSIONS, EMBEDDING_INPUT_BATCH_SIZE
from app.services.usage.recorder import record_usage_event


def format_vector_sql_literal(values: list[float]) -> str:
    """Représentation texte PostgreSQL pour CAST(... AS vector(N))."""
    return "[" + ",".join(str(float(x)) for x in values) + "]"


def _embeddings_url(settings: Settings) -> str:
    return f"{settings.openai_base_url.rstrip('/')}/embeddings"


def _embedding_request_body(settings: Settings, inputs: list[str]) -> dict[str, Any]:
    body: dict[str, Any] = {
        "model": settings.openai_embedding_model,
        "input": inputs,
    }
    if settings.openai_embedding_model.startswith("text-embedding-3"):
        body["dimensions"] = settings.embedding_dimensions
    return body


async def embed_texts(
    settings: Settings,
    texts: list[str],
    *,
    session: AsyncSession | None = None,
    metadata: dict[str, Any] | None = None,
) -> list[list[float]]:
    """Calcule les embeddings pour une liste de textes (ordre conservé)."""
    if not settings.openai_api_key:
        raise ValueError("OPENAI_API_KEY est requis pour les embeddings.")
    if not texts:
        return []
    if settings.embedding_dimensions != EMBEDDING_DIMENSIONS:
        raise ValueError(
            f"EMBEDDING_DIMENSIONS ({settings.embedding_dimensions}) ne correspond pas "
            f"au schéma PostgreSQL ({EMBEDDING_DIMENSIONS})."
        )

    url = _embeddings_url(settings)
    headers = {
        "Authorization": f"Bearer {settings.openai_api_key}",
        "Content-Type": "application/json",
    }
    result: list[list[float]] = []
    model = settings.openai_embedding_model

    async with httpx.AsyncClient(timeout=120.0) as client:
        for start in range(0, len(texts), EMBEDDING_INPUT_BATCH_SIZE):
            batch = texts[start : start + EMBEDDING_INPUT_BATCH_SIZE]
            batch_start = time.perf_counter()
            response = await client.post(
                url,
                headers=headers,
                json=_embedding_request_body(settings, batch),
            )
            response.raise_for_status()
            payload = response.json()
            duration_ms = (time.perf_counter() - batch_start) * 1000

            if session is not None:
                batch_meta = dict(metadata or {})
                batch_meta["batch_size"] = len(batch)
                await record_usage_event(
                    session,
                    operation=UsageOperation.embedding,
                    provider="openai_compatible",
                    model=model,
                    usage=payload.get("usage"),
                    duration_ms=duration_ms,
                    metadata=batch_meta,
                )

            data = payload.get("data") or []
            ordered = sorted(data, key=lambda x: x.get("index", 0))
            if len(ordered) != len(batch):
                raise ValueError(
                    f"Réponse embeddings incomplète: {len(ordered)} vecteurs pour {len(batch)} entrées."
                )
            for item in ordered:
                vec = item.get("embedding")
                if not isinstance(vec, list):
                    raise ValueError("Format d'embedding inattendu dans la réponse API.")
                if len(vec) != settings.embedding_dimensions:
                    raise ValueError(
                        f"Dimension d'embedding inattendue: {len(vec)} "
                        f"(attendu {settings.embedding_dimensions})."
                    )
                result.append(vec)

    return result


async def embed_query_vector(
    settings: Settings,
    query: str,
    *,
    session: AsyncSession | None = None,
    metadata: dict[str, Any] | None = None,
) -> list[float]:
    """Embedding d'une requête utilisateur (un seul vecteur)."""
    vectors = await embed_texts(settings, [query], session=session, metadata=metadata)
    return vectors[0]
