from app.services.knowledge.context import build_knowledge_system_message
from app.services.knowledge.retrieval import (
    RetrievedChunk,
    extract_query_tokens,
    score_chunk_content,
)


def test_extract_query_tokens_dedupes_and_skips_short():
    tokens = extract_query_tokens("Le POC Digital Twin et poc")
    assert "poc" in tokens
    assert "digital" in tokens
    assert "twin" in tokens
    assert "le" not in tokens


def test_score_chunk_content_counts_matches():
    score = score_chunk_content(
        "Le POC Digital Twin stocke des connaissances.",
        ["poc", "digital"],
    )
    assert score >= 2


def test_build_knowledge_system_message_empty():
    assert build_knowledge_system_message([], max_chars=1000) is None


def test_build_knowledge_system_message_includes_content():
    chunks = [
        RetrievedChunk(
            chunk_id=__import__("uuid").uuid4(),
            item_id=__import__("uuid").uuid4(),
            title="Note",
            source_type="text",
            content="SecretXYZUNIQUE",
            score=3.0,
        )
    ]
    msg = build_knowledge_system_message(chunks, max_chars=5000)
    assert msg is not None
    assert "SecretXYZUNIQUE" in msg
    assert "Note" in msg
