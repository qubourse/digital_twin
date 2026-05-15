from __future__ import annotations

from app.services.memory.retrieval import RetrievedMemory

_KIND_LABELS = {
    "preference": "Préférence",
    "fact": "Fait",
    "instruction": "Instruction",
}

_SYSTEM_PREFIX = (
    "Tu es l'assistant Digital Twin de l'utilisateur. "
    "Les éléments ci-dessous proviennent de sa **mémoire long terme** "
    "(préférences, faits stables, consignes). Applique-les lorsqu'elles sont pertinentes.\n\n"
    "## Mémoire long terme\n\n"
)


def build_memory_system_message(
    memories: list[RetrievedMemory],
    *,
    max_chars: int,
) -> str | None:
    if not memories:
        return None

    parts: list[str] = [_SYSTEM_PREFIX]
    used = len(parts[0])

    for index, mem in enumerate(memories, start=1):
        label = _KIND_LABELS.get(mem.kind, mem.kind)
        header = f"### [{index}] {label}\n"
        block = f"{header}{mem.content.strip()}\n\n"
        if used + len(block) > max_chars:
            remaining = max_chars - used - len(header) - 2
            if remaining > 80:
                block = f"{header}{mem.content.strip()[:remaining]}…\n\n"
                parts.append(block)
            break
        parts.append(block)
        used += len(block)

    return "".join(parts).rstrip()
