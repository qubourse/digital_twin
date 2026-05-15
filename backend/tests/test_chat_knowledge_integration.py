import pytest
from httpx import ASGITransport, AsyncClient

_UNIQUE = "MarqueurKnowledgeChatXYZ789"


@pytest.mark.asyncio
@pytest.mark.integration
async def test_chat_injects_matching_knowledge(integration_app):
    async with AsyncClient(
        transport=ASGITransport(app=integration_app),
        base_url="http://test",
    ) as client:
        ingest = await client.post(
            "/v1/knowledge/text",
            json={
                "title": "Fiche test chat",
                "content": f"Information importante : {_UNIQUE} pour le jumeau numérique.",
            },
        )
        assert ingest.status_code == 200

        chat = await client.post(
            "/v1/chat",
            json={"message": f"Que contient la fiche sur {_UNIQUE} ?"},
        )
        assert chat.status_code == 200
        data = chat.json()
        assert data["knowledge_chunks_used"] >= 1
        assert _UNIQUE in data["reply"]


@pytest.mark.asyncio
@pytest.mark.integration
async def test_chat_without_matching_knowledge_uses_zero_chunks(integration_app):
    async with AsyncClient(
        transport=ASGITransport(app=integration_app),
        base_url="http://test",
    ) as client:
        chat = await client.post(
            "/v1/chat",
            json={"message": "Bonjour sans mot rare zzzqqqwwweee"},
        )
        assert chat.status_code == 200
        data = chat.json()
        assert data["knowledge_chunks_used"] == 0
        assert "Contexte knowledge injecté" not in data["reply"]
