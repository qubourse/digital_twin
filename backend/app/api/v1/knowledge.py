from typing import Annotated
from uuid import UUID

import httpx
import structlog
from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field, HttpUrl
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer, selectinload

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.knowledge import KnowledgeChunk, KnowledgeItem, KnowledgeSourceType
from app.services.knowledge.extractors import (
    extract_file_text,
    extract_plain_text,
    fetch_url_text,
    image_to_data_url,
    normalize_conversation,
)
from app.services.knowledge.ingestion import ingest_text
from app.services.vision import describe_image

logger = structlog.get_logger(__name__)
router = APIRouter(prefix="/knowledge", tags=["knowledge"])

_IMAGE_MIME = {
    "image/jpeg",
    "image/png",
    "image/gif",
    "image/webp",
}


class KnowledgeIngestResponse(BaseModel):
    id: UUID
    source_type: KnowledgeSourceType
    title: str | None
    source_uri: str | None
    chunk_count: int
    content_preview: str


class KnowledgeItemSummary(BaseModel):
    id: UUID
    source_type: KnowledgeSourceType
    title: str | None
    source_uri: str | None
    content_preview: str | None
    chunk_count: int
    created_at: str


class TextIngestRequest(BaseModel):
    content: str = Field(..., min_length=1, max_length=500_000)
    title: str | None = Field(default=None, max_length=512)


class ConversationIngestRequest(BaseModel):
    content: str = Field(..., min_length=1, max_length=500_000)
    title: str | None = Field(default=None, max_length=512)


class UrlIngestRequest(BaseModel):
    url: HttpUrl
    title: str | None = Field(default=None, max_length=512)


def _require_db(settings: Settings) -> None:
    if not settings.database_url:
        raise HTTPException(
            status_code=503,
            detail="Database not configured (set DATABASE_URL).",
        )


def _check_upload_size(data: bytes, settings: Settings) -> None:
    if len(data) > settings.knowledge_max_upload_bytes:
        max_mb = settings.knowledge_max_upload_bytes // (1024 * 1024)
        raise HTTPException(
            status_code=413,
            detail=f"Fichier trop volumineux (max {max_mb} Mo).",
        )


def _value_error_to_http(exc: ValueError) -> HTTPException:
    return HTTPException(status_code=400, detail=str(exc))


def _log_ingest(
    source_type: KnowledgeSourceType,
    result,
    *,
    title: str | None = None,
    content_bytes: int | None = None,
) -> None:
    logger.info(
        "knowledge.ingest",
        source_type=source_type.value,
        item_id=str(result.item_id),
        chunk_count=result.chunk_count,
        title=title,
        content_bytes=content_bytes,
    )


@router.post("/text", response_model=KnowledgeIngestResponse, summary="Ajouter du texte")
async def ingest_from_text(
    body: TextIngestRequest,
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> KnowledgeIngestResponse:
    _require_db(settings)
    text = extract_plain_text(body.content)
    try:
        async with session.begin():
            result = await ingest_text(
                session,
                source_type=KnowledgeSourceType.text,
                text=text,
                title=body.title,
                settings=settings,
            )
    except ValueError as exc:
        raise _value_error_to_http(exc) from exc
    _log_ingest(KnowledgeSourceType.text, result, title=body.title, content_bytes=len(text))
    return _to_response(result, KnowledgeSourceType.text, body.title, None)


@router.post(
    "/conversation",
    response_model=KnowledgeIngestResponse,
    summary="Ajouter une conversation collée",
)
async def ingest_from_conversation(
    body: ConversationIngestRequest,
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> KnowledgeIngestResponse:
    _require_db(settings)
    text = normalize_conversation(body.content)
    try:
        async with session.begin():
            result = await ingest_text(
                session,
                source_type=KnowledgeSourceType.conversation,
                text=text,
                title=body.title,
                settings=settings,
            )
    except ValueError as exc:
        raise _value_error_to_http(exc) from exc
    _log_ingest(
        KnowledgeSourceType.conversation,
        result,
        title=body.title,
        content_bytes=len(text),
    )
    return _to_response(result, KnowledgeSourceType.conversation, body.title, None)


@router.post("/file", response_model=KnowledgeIngestResponse, summary="Ajouter un fichier")
async def ingest_from_file(
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[AsyncSession, Depends(get_db)],
    file: UploadFile = File(...),
    title: str | None = Form(default=None),
) -> KnowledgeIngestResponse:
    _require_db(settings)
    data = await file.read()
    _check_upload_size(data, settings)
    filename = file.filename or "document"
    try:
        text = extract_file_text(data, filename=filename, mime_type=file.content_type)
    except ValueError as exc:
        raise _value_error_to_http(exc) from exc

    try:
        async with session.begin():
            result = await ingest_text(
                session,
                source_type=KnowledgeSourceType.file,
                text=text,
                title=title or filename,
                source_uri=filename,
                mime_type=file.content_type,
                settings=settings,
            )
    except ValueError as exc:
        raise _value_error_to_http(exc) from exc
    _log_ingest(
        KnowledgeSourceType.file,
        result,
        title=title or filename,
        content_bytes=len(data),
    )
    return _to_response(
        result,
        KnowledgeSourceType.file,
        title or filename,
        filename,
    )


@router.post("/image", response_model=KnowledgeIngestResponse, summary="Ajouter une image")
async def ingest_from_image(
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[AsyncSession, Depends(get_db)],
    file: UploadFile = File(...),
    title: str | None = Form(default=None),
    prompt: str | None = Form(default=None),
) -> KnowledgeIngestResponse:
    _require_db(settings)
    data = await file.read()
    _check_upload_size(data, settings)
    mime = file.content_type or "application/octet-stream"
    if mime not in _IMAGE_MIME:
        raise HTTPException(
            status_code=400,
            detail="Format image non supporté (jpeg, png, gif, webp).",
        )

    data_url = image_to_data_url(data, mime)
    filename = file.filename or "image"
    try:
        async with session.begin():
            text = await describe_image(
                settings=settings,
                image_data_url=data_url,
                prompt=prompt,
                session=session,
                metadata={"source": "knowledge_image", "filename": filename},
            )
            if not text:
                raise HTTPException(
                    status_code=502,
                    detail="Le modèle n'a renvoyé aucun contenu pour cette image.",
                )
            result = await ingest_text(
                session,
                source_type=KnowledgeSourceType.image,
                text=text,
                title=title or filename,
                source_uri=filename,
                mime_type=mime,
                settings=settings,
            )
    except ValueError as exc:
        raise _value_error_to_http(exc) from exc
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Erreur du modèle vision (HTTP {exc.response.status_code}).",
        ) from exc
    except httpx.RequestError as exc:
        raise HTTPException(
            status_code=503,
            detail="Impossible de joindre le fournisseur LLM pour l'image.",
        ) from exc
    _log_ingest(
        KnowledgeSourceType.image,
        result,
        title=title or filename,
        content_bytes=len(data),
    )
    return _to_response(
        result,
        KnowledgeSourceType.image,
        title or filename,
        filename,
    )


@router.post("/url", response_model=KnowledgeIngestResponse, summary="Ajouter un site web")
async def ingest_from_url(
    body: UrlIngestRequest,
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> KnowledgeIngestResponse:
    _require_db(settings)
    url_str = str(body.url)
    logger.info(
        "knowledge.url.request",
        url=url_str,
        title=body.title,
    )
    try:
        text, final_url = await fetch_url_text(url_str)
    except ValueError as exc:
        logger.warning(
            "knowledge.url.fetch_failed",
            url=url_str,
            reason=str(exc),
        )
        raise _value_error_to_http(exc) from exc
    except httpx.HTTPStatusError as exc:
        logger.warning(
            "knowledge.url.http_error",
            url=url_str,
            status_code=exc.response.status_code,
            final_url=str(exc.response.url) if exc.response.url else None,
        )
        raise HTTPException(
            status_code=502,
            detail=f"Impossible de récupérer l'URL (HTTP {exc.response.status_code}).",
        ) from exc
    except httpx.RequestError as exc:
        logger.warning(
            "knowledge.url.network_error",
            url=url_str,
            error_type=type(exc).__name__,
            reason=str(exc) or type(exc).__name__,
        )
        raise HTTPException(
            status_code=503,
            detail="Impossible de joindre l'URL fournie.",
        ) from exc

    page_title = body.title or final_url
    logger.info(
        "knowledge.url.fetched",
        url=url_str,
        final_url=final_url,
        text_chars=len(text),
    )
    try:
        async with session.begin():
            result = await ingest_text(
                session,
                source_type=KnowledgeSourceType.url,
                text=text,
                title=page_title,
                source_uri=final_url,
                mime_type="text/html",
                settings=settings,
            )
    except ValueError as exc:
        logger.warning(
            "knowledge.url.ingest_failed",
            url=url_str,
            final_url=final_url,
            reason=str(exc),
        )
        raise _value_error_to_http(exc) from exc
    _log_ingest(
        KnowledgeSourceType.url,
        result,
        title=page_title,
        content_bytes=len(text),
    )
    return _to_response(result, KnowledgeSourceType.url, page_title, final_url)


@router.get("", response_model=list[KnowledgeItemSummary], summary="Lister les connaissances")
async def list_knowledge(
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[AsyncSession, Depends(get_db)],
    limit: int = 50,
) -> list[KnowledgeItemSummary]:
    _require_db(settings)
    limit = min(max(limit, 1), 100)

    stmt = (
        select(KnowledgeItem)
        .options(
            selectinload(KnowledgeItem.chunks).defer(KnowledgeChunk.embedding),
        )
        .order_by(KnowledgeItem.created_at.desc())
        .limit(limit)
    )
    items = (await session.execute(stmt)).scalars().all()
    logger.info("knowledge.list", count=len(items), limit=limit)
    return [
        KnowledgeItemSummary(
            id=item.id,
            source_type=item.source_type,
            title=item.title,
            source_uri=item.source_uri,
            content_preview=item.content_preview,
            chunk_count=len(item.chunks),
            created_at=item.created_at.isoformat(),
        )
        for item in items
    ]


@router.delete(
    "/{item_id}",
    status_code=204,
    summary="Supprimer une entrée",
)
async def delete_knowledge(
    item_id: UUID,
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> Response:
    _require_db(settings)
    async with session.begin():
        item = await session.get(KnowledgeItem, item_id)
        if item is None:
            raise HTTPException(status_code=404, detail="Connaissance introuvable.")
        await session.delete(item)
    logger.info("knowledge.delete", item_id=str(item_id))
    return Response(status_code=204)


def _to_response(
    result,
    source_type: KnowledgeSourceType,
    title: str | None,
    source_uri: str | None,
) -> KnowledgeIngestResponse:
    return KnowledgeIngestResponse(
        id=result.item_id,
        source_type=source_type,
        title=title,
        source_uri=source_uri,
        chunk_count=result.chunk_count,
        content_preview=result.content_preview,
    )
