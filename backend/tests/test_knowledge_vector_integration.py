import pytest
from httpx import ASGITransport, AsyncClient


@pytest.mark.asyncio
@pytest.mark.integration
async def test_vector_search_ranks_semantic_a_first(integration_app, monkeypatch):
    """Embeddings mockés : la requête proche de SEMANTIC_AAA doit classer ce chunk en premier."""

    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-vector")
    from app.core.config import get_settings

    get_settings.cache_clear()

    async def fake_embed(settings, texts: list[str]) -> list[list[float]]:
        dim = settings.embedding_dimensions
        vectors: list[list[float]] = []
        for t in texts:
            v = [0.0] * dim
            if "SEMANTIC_AAA" in t:
                v[0] = 1.0
            elif "SEMANTIC_BBB" in t:
                v[1] = 1.0
            else:
                v[2] = 0.01
            vectors.append(v)
        return vectors

    monkeypatch.setattr("app.services.knowledge.embeddings.embed_texts", fake_embed)
    monkeypatch.setattr("app.services.knowledge.ingestion.embed_texts", fake_embed)

    async with AsyncClient(
        transport=ASGITransport(app=integration_app),
        base_url="http://test",
    ) as client:
        r1 = await client.post(
            "/v1/knowledge/text",
            json={
                "title": "Doc A",
                "content": "Introduction générale sur le sujet.\n\nSEMANTIC_AAA est le concept principal de cette note.",
            },
        )
        assert r1.status_code == 200, r1.text
        r2 = await client.post(
            "/v1/knowledge/text",
            json={
                "title": "Doc B",
                "content": "Autre introduction.\n\nSEMANTIC_BBB décrit un cas différent.",
            },
        )
        assert r2.status_code == 200, r2.text

    from app.services.knowledge.retrieval import search_knowledge

    settings = get_settings()
    maker = integration_app.state.session_maker
    async with maker() as session:
        hits = await search_knowledge(
            session,
            "Explique SEMANTIC_AAA en détail",
            limit=5,
            settings=settings,
        )

    assert hits, "aucun chunk retourné"
    assert "SEMANTIC_AAA" in hits[0].content
    assert hits[0].score > 0
