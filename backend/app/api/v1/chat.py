import time
from typing import Annotated
from uuid import UUID

import httpx
import structlog
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_llm
from app.core.config import Settings, get_settings
from app.core.telemetry import get_tracer
from app.db.session import get_db
from app.models.conversation import Conversation
from app.models.message import Message, MessageRole
from app.services.chat.history import build_conversation_messages_for_llm
from app.services.knowledge.context import build_knowledge_system_message
from app.services.knowledge.retrieval import search_knowledge
from app.services.memory.context import build_memory_system_message
from app.services.memory.retrieval import search_memories
from app.models.usage import UsageOperation
from app.services.llm import LLMClient
from app.services.usage.recorder import record_usage_event

logger = structlog.get_logger(__name__)
tracer = get_tracer(__name__)

router = APIRouter()


def _join_system_parts(*parts: str | None) -> str | None:
    blocks = [p.strip() for p in parts if p and p.strip()]
    return "\n\n".join(blocks) if blocks else None


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=32_000)
    model: str | None = Field(
        default=None,
        description="Surcharge du modèle (sinon valeur OPENAI_MODEL ou défaut stub).",
    )
    conversation_id: UUID | None = Field(
        default=None,
        description="Conversation existante ; omis pour en créer une nouvelle.",
    )


class ChatResponse(BaseModel):
    reply: str
    mode: str = Field(description="stub | openai_compatible")
    conversation_id: UUID
    knowledge_chunks_used: int = Field(
        default=0,
        description="Chunks knowledge injectés dans le prompt.",
    )
    memory_entries_used: int = Field(
        default=0,
        description="Entrées mémoire long terme injectées dans le prompt.",
    )
    history_messages_used: int = Field(
        default=0,
        description="Messages user/assistant de la conversation envoyés au modèle.",
    )


@router.post("/chat", summary="Chat minimal (stub ou LLM si clé configurée)")
async def chat(
    body: ChatRequest,
    settings: Annotated[Settings, Depends(get_settings)],
    llm: Annotated[LLMClient, Depends(get_llm)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> ChatResponse:
    if not settings.database_url:
        raise HTTPException(
            status_code=503,
            detail="Database not configured (set DATABASE_URL).",
        )

    start = time.perf_counter()
    with tracer.start_as_current_span("chat.handle") as span:
        async with session.begin():
            if body.conversation_id is not None:
                conv = await session.get(Conversation, body.conversation_id)
                if conv is None:
                    raise HTTPException(status_code=404, detail="Conversation not found")
            else:
                conv = Conversation()
                session.add(conv)
                await session.flush()

            span.set_attribute("chat.conversation_id", str(conv.id))
            logger.info(
                "chat.request",
                conversation_id=str(conv.id),
                user_message_chars=len(body.message),
                model_override=body.model,
            )

            session.add(
                Message(
                    conversation_id=conv.id,
                    role=MessageRole.user,
                    content=body.message,
                )
            )
            await session.flush()

            db_messages = list(
                await session.scalars(
                    select(Message)
                    .where(Message.conversation_id == conv.id)
                    .order_by(Message.created_at)
                )
            )
            llm_messages = build_conversation_messages_for_llm(
                db_messages,
                enabled=settings.chat_history_enabled,
                max_messages=settings.chat_history_max_messages,
                max_chars=settings.chat_history_max_chars,
            )
            if not llm_messages or llm_messages[-1].get("role") != MessageRole.user.value:
                llm_messages = [{"role": MessageRole.user.value, "content": body.message}]

            knowledge_chunks_used = 0
            memory_entries_used = 0
            system_message: str | None = None

            memory_block: str | None = None
            if settings.chat_memory_enabled:
                retrieved_memory = await search_memories(
                    session,
                    body.message,
                    limit=settings.chat_memory_top_k,
                    settings=settings,
                )
                memory_entries_used = len(retrieved_memory)
                memory_block = build_memory_system_message(
                    retrieved_memory,
                    max_chars=settings.chat_memory_max_context_chars,
                )

            if settings.chat_knowledge_enabled:
                retrieved = await search_knowledge(
                    session,
                    body.message,
                    limit=settings.chat_knowledge_top_k,
                    settings=settings,
                )
                knowledge_chunks_used = len(retrieved)
                knowledge_block = build_knowledge_system_message(
                    retrieved,
                    max_chars=settings.chat_knowledge_max_context_chars,
                )
                system_message = _join_system_parts(memory_block, knowledge_block)
                logger.info(
                    "chat.prompt",
                    branch="knowledge",
                    conversation_id=str(conv.id),
                    knowledge_chunks=knowledge_chunks_used,
                    memory_entries=memory_entries_used,
                    system_chars=len(system_message or ""),
                )
            else:
                system_message = memory_block
                logger.info(
                    "chat.prompt",
                    branch="memory_only",
                    conversation_id=str(conv.id),
                    memory_entries=memory_entries_used,
                    system_chars=len(system_message or ""),
                )

            span.set_attribute("chat.knowledge_chunks", knowledge_chunks_used)
            span.set_attribute("chat.memory_entries", memory_entries_used)
            span.set_attribute("chat.history_messages", len(llm_messages))

            logger.info(
                "chat.history",
                conversation_id=str(conv.id),
                db_messages=len(db_messages),
                llm_messages=len(llm_messages),
                history_enabled=settings.chat_history_enabled,
            )

            llm_start = time.perf_counter()
            try:
                llm_result = await llm.complete(
                    messages=llm_messages,
                    model=body.model,
                    system_message=system_message,
                )
            except httpx.HTTPStatusError as exc:
                code = exc.response.status_code
                span.set_attribute("http.status_code", code)
                logger.warning(
                    "chat.llm_error",
                    conversation_id=str(conv.id),
                    http_status=code,
                    error_type="http_status",
                )
                if code == 429:
                    raise HTTPException(
                        status_code=429,
                        detail=(
                            "Quota ou limite du fournisseur LLM atteinte (HTTP 429). "
                            "Réessayez plus tard ou changez de modèle / compte."
                        ),
                    ) from exc
                if 500 <= code < 600:
                    raise HTTPException(
                        status_code=502,
                        detail="Le fournisseur LLM renvoie une erreur serveur.",
                    ) from exc
                raise HTTPException(
                    status_code=502,
                    detail=f"Erreur fournisseur LLM (HTTP {code}).",
                ) from exc
            except httpx.RequestError as exc:
                logger.warning(
                    "chat.llm_error",
                    conversation_id=str(conv.id),
                    error_type="request_error",
                    error=str(exc),
                )
                raise HTTPException(
                    status_code=503,
                    detail="Impossible de joindre le fournisseur LLM.",
                ) from exc

            llm_duration_ms = (time.perf_counter() - llm_start) * 1000
            await record_usage_event(
                session,
                operation=UsageOperation.chat_completion,
                provider=llm_result.provider,
                model=llm_result.model,
                usage=llm_result.usage.to_dict(),
                duration_ms=llm_duration_ms,
                metadata={"conversation_id": str(conv.id)},
            )
            reply = llm_result.reply
            session.add(
                Message(
                    conversation_id=conv.id,
                    role=MessageRole.assistant,
                    content=reply,
                )
            )

        mode = "openai_compatible" if settings.openai_api_key else "stub"
        duration_ms = (time.perf_counter() - start) * 1000
        span.set_attribute("chat.mode", mode)
        span.set_attribute("chat.duration_ms", duration_ms)
        span.set_attribute("chat.reply_chars", len(reply))
        logger.info(
            "chat.response",
            conversation_id=str(conv.id),
            mode=mode,
            knowledge_chunks=knowledge_chunks_used,
            memory_entries=memory_entries_used,
            history_messages=len(llm_messages),
            reply_chars=len(reply),
            duration_ms=round(duration_ms, 2),
        )
        return ChatResponse(
            reply=reply,
            mode=mode,
            conversation_id=conv.id,
            knowledge_chunks_used=knowledge_chunks_used,
            memory_entries_used=memory_entries_used,
            history_messages_used=len(llm_messages),
        )
