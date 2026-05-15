import time
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.models.usage import UsageOperation
from app.services.usage.recorder import record_usage_event

_IMAGE_PROMPT = (
    "Extrais tout le texte visible de cette image et décris brièvement son contenu "
    "pertinent pour une base de connaissances personnelle. "
    "Réponds en français, de façon structurée."
)


async def describe_image(
    *,
    settings: Settings,
    image_data_url: str,
    prompt: str | None = None,
    model: str | None = None,
    session: AsyncSession | None = None,
    metadata: dict[str, Any] | None = None,
) -> str:
    if not settings.openai_api_key:
        raise ValueError(
            "OPENAI_API_KEY requis pour analyser une image "
            "(modèle compatible vision OpenAI)."
        )

    use_model = model or settings.openai_model
    user_prompt = prompt.strip() if prompt and prompt.strip() else _IMAGE_PROMPT
    payload = {
        "model": use_model,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": user_prompt},
                    {"type": "image_url", "image_url": {"url": image_data_url}},
                ],
            }
        ],
    }
    headers = {
        "Authorization": f"Bearer {settings.openai_api_key}",
        "Content-Type": "application/json",
    }
    url = f"{settings.openai_base_url.rstrip('/')}/chat/completions"
    start = time.perf_counter()
    async with httpx.AsyncClient(timeout=120.0) as client:
        response = await client.post(url, json=payload, headers=headers)
        response.raise_for_status()
        data = response.json()

    duration_ms = (time.perf_counter() - start) * 1000
    if session is not None:
        await record_usage_event(
            session,
            operation=UsageOperation.vision,
            provider="openai_compatible",
            model=use_model,
            usage=data.get("usage"),
            duration_ms=duration_ms,
            metadata=metadata,
        )

    choices = data.get("choices") or []
    if not choices:
        return ""
    message = choices[0].get("message") or {}
    return str(message.get("content") or "").strip()
