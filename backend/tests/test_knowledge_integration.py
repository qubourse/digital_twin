import uuid

import pytest
from httpx import ASGITransport, AsyncClient


@pytest.mark.asyncio
@pytest.mark.integration
async def test_ingest_text_and_list(integration_app):
    async with AsyncClient(
        transport=ASGITransport(app=integration_app),
        base_url="http://test",
    ) as client:
        r = await client.post(
            "/v1/knowledge/text",
            json={
                "title": "Note test",
                "content": "Contenu de connaissance pour le POC Digital Twin.",
            },
        )
        assert r.status_code == 200
        data = r.json()
        assert data["source_type"] == "text"
        assert data["title"] == "Note test"
        assert data["chunk_count"] >= 1
        item_id = uuid.UUID(data["id"])

        listed = await client.get("/v1/knowledge")
        assert listed.status_code == 200
        items = listed.json()
        match = next(i for i in items if uuid.UUID(i["id"]) == item_id)
        assert match["chunk_count"] >= 1


@pytest.mark.asyncio
@pytest.mark.integration
async def test_ingest_conversation(integration_app):
    async with AsyncClient(
        transport=ASGITransport(app=integration_app),
        base_url="http://test",
    ) as client:
        r = await client.post(
            "/v1/knowledge/conversation",
            json={
                "content": "Human: Question?\nAssistant: Réponse.",
            },
        )
        assert r.status_code == 200
        assert r.json()["source_type"] == "conversation"


@pytest.mark.asyncio
@pytest.mark.integration
async def test_ingest_file_txt(integration_app):
    async with AsyncClient(
        transport=ASGITransport(app=integration_app),
        base_url="http://test",
    ) as client:
        r = await client.post(
            "/v1/knowledge/file",
            files={"file": ("notes.txt", b"Ligne 1\nLigne 2", "text/plain")},
        )
        assert r.status_code == 200
        assert r.json()["source_type"] == "file"
        assert r.json()["chunk_count"] >= 1


@pytest.mark.asyncio
@pytest.mark.integration
async def test_delete_knowledge(integration_app):
    async with AsyncClient(
        transport=ASGITransport(app=integration_app),
        base_url="http://test",
    ) as client:
        r = await client.post(
            "/v1/knowledge/text",
            json={"title": "À supprimer", "content": "Contenu éphémère."},
        )
        assert r.status_code == 200
        item_id = r.json()["id"]

        deleted = await client.delete(f"/v1/knowledge/{item_id}")
        assert deleted.status_code == 204

        listed = await client.get("/v1/knowledge")
        assert not any(i["id"] == item_id for i in listed.json())


@pytest.mark.asyncio
@pytest.mark.integration
async def test_delete_unknown_knowledge_returns_404(integration_app):
    async with AsyncClient(
        transport=ASGITransport(app=integration_app),
        base_url="http://test",
    ) as client:
        r = await client.delete(f"/v1/knowledge/{uuid.uuid4()}")
        assert r.status_code == 404


@pytest.mark.asyncio
@pytest.mark.integration
async def test_ingest_empty_text_returns_400(integration_app):
    async with AsyncClient(
        transport=ASGITransport(app=integration_app),
        base_url="http://test",
    ) as client:
        r = await client.post(
            "/v1/knowledge/text",
            json={"content": "   "},
        )
        assert r.status_code == 400
