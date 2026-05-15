"""Construction de l'historique conversationnel pour le LLM."""

from __future__ import annotations

from app.models.message import Message, MessageRole


def messages_to_llm_format(messages: list[Message]) -> list[dict[str, str]]:
    return [{"role": m.role.value, "content": m.content} for m in messages]


def trim_conversation_messages(
    messages: list[dict[str, str]],
    *,
    max_messages: int,
    max_chars: int,
) -> list[dict[str, str]]:
    """Conserve les messages les plus récents, dans les limites configurées."""
    if not messages:
        return []

    trimmed = messages[-max_messages:] if max_messages > 0 else messages[:]

    while trimmed:
        total = sum(len(m.get("content") or "") for m in trimmed)
        if total <= max_chars:
            break
        trimmed = trimmed[1:]

    return trimmed


def build_conversation_messages_for_llm(
    db_messages: list[Message],
    *,
    enabled: bool,
    max_messages: int,
    max_chars: int,
) -> list[dict[str, str]]:
    """Historique user/assistant ordonné, prêt pour l'API chat completions."""
    formatted = messages_to_llm_format(db_messages)
    if not enabled or len(formatted) <= 1:
        if not formatted:
            return []
        last = formatted[-1]
        if last.get("role") == MessageRole.user.value:
            return [last]
        return formatted[-1:]

    return trim_conversation_messages(
        formatted,
        max_messages=max_messages,
        max_chars=max_chars,
    )
