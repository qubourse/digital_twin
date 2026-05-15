import uuid

from app.services.knowledge.retrieval import extract_query_tokens, score_chunk_content
from app.services.memory.context import build_memory_system_message
from app.services.memory.retrieval import RetrievedMemory


def test_memory_lexical_scoring_prefers_more_token_overlap():
    tokens = extract_query_tokens("préférence langue française")
    score_a = score_chunk_content(
        "L'utilisateur préfère la langue française pour tous les échanges.",
        tokens,
    )
    score_b = score_chunk_content(
        "Note sans rapport sur la météo à Paris.",
        tokens,
    )
    assert score_a > score_b


def test_build_memory_system_message_includes_content():
    mem = RetrievedMemory(
        entry_id=uuid.UUID("00000000-0000-4000-8000-000000000002"),
        kind="preference",
        content="Répondre en français.",
        score=1.0,
    )
    msg = build_memory_system_message([mem], max_chars=2000)
    assert msg is not None
    assert "Répondre en français" in msg
    assert "Préférence" in msg


def test_retrieved_memory_dataclass():
    mem = RetrievedMemory(
        entry_id=uuid.UUID("00000000-0000-4000-8000-000000000001"),
        kind="preference",
        content="test",
        score=1.0,
    )
    assert mem.kind == "preference"
