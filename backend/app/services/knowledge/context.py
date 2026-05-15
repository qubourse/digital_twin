from __future__ import annotations

from app.services.knowledge.retrieval import RetrievedChunk

_SYSTEM_PREFIX = (
    "Tu es l'assistant Digital Twin de l'utilisateur. "
    "Réponds en t'appuyant sur les extraits de connaissance ci-dessous lorsqu'ils sont pertinents. "
    "Si les extraits ne contiennent pas l'information demandée, indique-le clairement.\n\n"
    "## Connaissance disponible\n\n"
)


def build_knowledge_system_message(
    chunks: list[RetrievedChunk],
    *,
    max_chars: int,
) -> str | None:
    if not chunks:
        return None

    parts: list[str] = [_SYSTEM_PREFIX]
    used = len(parts[0])

    for index, chunk in enumerate(chunks, start=1):
        title = chunk.title or "Sans titre"
        header = f"### [{index}] {title} ({chunk.source_type})\n"
        block = f"{header}{chunk.content.strip()}\n\n"
        if used + len(block) > max_chars:
            remaining = max_chars - used - len(header) - 2
            if remaining > 80:
                block = f"{header}{chunk.content.strip()[:remaining]}…\n\n"
                parts.append(block)
            break
        parts.append(block)
        used += len(block)

    return "".join(parts).rstrip()
