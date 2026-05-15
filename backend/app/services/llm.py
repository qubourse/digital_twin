import time
from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

import httpx
import structlog

from app.core.telemetry import get_tracer

logger = structlog.get_logger(__name__)
tracer = get_tracer(__name__)


@dataclass(frozen=True)
class TokenUsage:
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int

    def to_dict(self) -> dict[str, int]:
        return {
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens,
        }


@dataclass(frozen=True)
class LLMResult:
    reply: str
    usage: TokenUsage
    model: str
    provider: str


def _estimate_tokens_from_text(*parts: str) -> TokenUsage:
    total_chars = sum(len(p) for p in parts if p)
    estimated = max(1, total_chars // 4) if total_chars else 0
    return TokenUsage(
        prompt_tokens=estimated,
        completion_tokens=0,
        total_tokens=estimated,
    )


def _usage_from_api(data: dict[str, Any]) -> TokenUsage:
    usage = data.get("usage") or {}
    prompt = int(usage.get("prompt_tokens") or 0)
    completion = int(usage.get("completion_tokens") or 0)
    total = int(usage.get("total_tokens") or (prompt + completion))
    return TokenUsage(
        prompt_tokens=prompt,
        completion_tokens=completion,
        total_tokens=total,
    )


@runtime_checkable
class LLMClient(Protocol):
    async def complete(
        self,
        *,
        messages: list[dict[str, str]],
        model: str | None = None,
        system_message: str | None = None,
    ) -> LLMResult:
        """Réponse du modèle à partir d'un fil user/assistant (dernier message = user)."""
        ...


class StubLLM:
    async def complete(
        self,
        *,
        messages: list[dict[str, str]],
        model: str | None = None,
        system_message: str | None = None,
    ) -> LLMResult:
        use_model = model or "stub"
        with tracer.start_as_current_span("llm.complete") as span:
            span.set_attribute("llm.provider", "stub")
            span.set_attribute("llm.model", use_model)
            span.set_attribute("llm.message_count", len(messages))
            start = time.perf_counter()
            logger.info(
                "llm.request",
                provider="stub",
                model=use_model,
                message_count=len(messages),
            )
            if not messages:
                usage = TokenUsage(0, 0, 0)
                return LLMResult(
                    reply="[stub] Aucun message.",
                    usage=usage,
                    model=use_model,
                    provider="stub",
                )

            last = messages[-1]
            user_text = last.get("content") or ""
            prior = messages[:-1]

            parts = [
                "[stub] Réponse simulée. "
                "Configurez OPENAI_API_KEY pour appeler un modèle compatible OpenAI. "
                f"Message reçu : {user_text[:500]!r}"
            ]
            if prior:
                parts.append(
                    f"Historique conversation : {len(prior)} message(s) précédent(s) transmis au modèle."
                )
            if system_message:
                parts.append(
                    f"Contexte injecté ({len(system_message)} car.) : "
                    f"{system_message[:1200]!r}"
                )
            reply = " ".join(parts)
            duration_ms = (time.perf_counter() - start) * 1000
            span.set_attribute("llm.duration_ms", duration_ms)
            usage = _estimate_tokens_from_text(
                user_text,
                system_message or "",
                reply,
            )
            span.set_attribute("llm.total_tokens", usage.total_tokens)
            logger.info(
                "llm.response",
                provider="stub",
                model=use_model,
                duration_ms=round(duration_ms, 2),
                reply_chars=len(reply),
                total_tokens=usage.total_tokens,
            )
            return LLMResult(
                reply=reply,
                usage=usage,
                model=use_model,
                provider="stub",
            )


class OpenAICompatibleLLM:
    def __init__(
        self,
        *,
        api_key: str,
        base_url: str,
        default_model: str,
    ) -> None:
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._default_model = default_model

    async def complete(
        self,
        *,
        messages: list[dict[str, str]],
        model: str | None = None,
        system_message: str | None = None,
    ) -> LLMResult:
        use_model = model or self._default_model
        with tracer.start_as_current_span("llm.complete") as span:
            span.set_attribute("llm.provider", "openai_compatible")
            span.set_attribute("llm.model", use_model)
            span.set_attribute("llm.message_count", len(messages))
            start = time.perf_counter()
            logger.info(
                "llm.request",
                provider="openai_compatible",
                model=use_model,
                message_count=len(messages),
                has_system_message=bool(system_message),
            )
            if not messages:
                return LLMResult(
                    reply="",
                    usage=TokenUsage(0, 0, 0),
                    model=use_model,
                    provider="openai_compatible",
                )

            payload_messages: list[dict[str, str]] = []
            if system_message:
                payload_messages.append({"role": "system", "content": system_message})
            payload_messages.extend(messages)

            payload = {
                "model": use_model,
                "messages": payload_messages,
            }
            headers = {
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
            }
            url = f"{self._base_url}/chat/completions"
            try:
                async with httpx.AsyncClient(timeout=120.0) as client:
                    response = await client.post(url, json=payload, headers=headers)
                    response.raise_for_status()
                    data = response.json()
            except Exception as exc:
                duration_ms = (time.perf_counter() - start) * 1000
                span.record_exception(exc)
                span.set_attribute("llm.duration_ms", duration_ms)
                logger.warning(
                    "llm.error",
                    provider="openai_compatible",
                    model=use_model,
                    duration_ms=round(duration_ms, 2),
                    error=str(exc),
                )
                raise

            choices = data.get("choices") or []
            if not choices:
                reply = ""
            else:
                message = choices[0].get("message") or {}
                reply = str(message.get("content") or "")

            usage = _usage_from_api(data)
            duration_ms = (time.perf_counter() - start) * 1000
            span.set_attribute("llm.duration_ms", duration_ms)
            span.set_attribute("llm.reply_chars", len(reply))
            span.set_attribute("llm.total_tokens", usage.total_tokens)
            logger.info(
                "llm.response",
                provider="openai_compatible",
                model=use_model,
                duration_ms=round(duration_ms, 2),
                reply_chars=len(reply),
                prompt_tokens=usage.prompt_tokens,
                completion_tokens=usage.completion_tokens,
                total_tokens=usage.total_tokens,
            )
            return LLMResult(
                reply=reply,
                usage=usage,
                model=use_model,
                provider="openai_compatible",
            )


def build_llm_client(
    *,
    openai_api_key: str | None,
    openai_base_url: str,
    openai_model: str,
) -> LLMClient:
    if openai_api_key:
        return OpenAICompatibleLLM(
            api_key=openai_api_key,
            base_url=openai_base_url,
            default_model=openai_model,
        )
    return StubLLM()
