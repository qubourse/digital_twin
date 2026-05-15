import pytest

from app.services.knowledge.chunking import chunk_text
from app.services.knowledge.extractors import (
    _extract_head_meta_text,
    _url_html_diagnostics,
    normalize_conversation,
    validate_public_url,
)


def test_chunk_text_splits_long_content():
    text = "A" * 5000
    chunks = chunk_text(text, chunk_size=1000, overlap=100)
    assert len(chunks) > 1
    assert all(len(c) <= 1000 for c in chunks)


def test_normalize_conversation_detects_roles():
    raw = "User: Bonjour\nAssistant: Salut !\nUser: Merci"
    normalized = normalize_conversation(raw)
    assert "[User]" in normalized
    assert "[Assistant]" in normalized
    assert "Bonjour" in normalized


def test_validate_public_url_rejects_localhost():
    with pytest.raises(ValueError, match="locales"):
        validate_public_url("http://localhost/page")


def test_validate_public_url_accepts_https():
    assert validate_public_url("https://example.com/doc") == "https://example.com/doc"


def test_url_html_diagnostics_detects_spa_shell():
    html = (
        "<html><head><title>Test</title>"
        '<meta name="description" content="Desc" />'
        "</head><body><motion.div id=\"app\"></motion.div>"
        "<script src=\"/assets/index.js\"></script></body></html>"
    )
    diag = _url_html_diagnostics(html)
    assert diag["html_title"] == "Test"
    assert diag["meta_description_chars"] == 4
    assert diag["script_tags"] == 1
    assert diag["likely_spa"] is True
