import uuid

import pytest
from httpx import ASGITransport, AsyncClient


@pytest.mark.asyncio
@pytest.mark.integration
async def test_chat_creates_conversation_and_messages(integration_app):
    async with AsyncClient(
        transport=ASGITransport(app=integration_app),
        base_url="http://test",
    ) as client:
        r = await client.post("/v1/chat", json={"message": "Bonjour test"})
        assert r.status_code == 200
        data = r.json()
        assert data["mode"] in ("stub", "openai_compatible")
        assert "reply" in data
        cid = uuid.UUID(data["conversation_id"])

        r2 = await client.post(
            "/v1/chat",
            json={"message": "Suite", "conversation_id": str(cid)},
        )
        assert r2.status_code == 200
        assert uuid.UUID(r2.json()["conversation_id"]) == cid


@pytest.mark.asyncio
@pytest.mark.integration
async def test_chat_unknown_conversation_returns_404(integration_app):
    async with AsyncClient(
        transport=ASGITransport(app=integration_app),
        base_url="http://test",
    ) as client:
        fake_id = str(uuid.uuid4())
        r = await client.post(
            "/v1/chat",
            json={"message": "Hi", "conversation_id": fake_id},
        )
        assert r.status_code == 404


@pytest.mark.asyncio
@pytest.mark.integration
async def test_chat_persists_rows(integration_app, postgres_url):
    from sqlalchemy import select
    from sqlalchemy.ext.asyncio import create_async_engine

    from app.models.conversation import Conversation
    from app.models.message import Message, MessageRole

    engine = create_async_engine(postgres_url)
    async with AsyncClient(
        transport=ASGITransport(app=integration_app),
        base_url="http://test",
    ) as client:
        r = await client.post("/v1/chat", json={"message": "Row count check"})
        assert r.status_code == 200
        cid = uuid.UUID(r.json()["conversation_id"])

    async with engine.connect() as conn:
        conv = (
            await conn.execute(select(Conversation.id).where(Conversation.id == cid))
        ).scalar_one_or_none()
        assert conv == cid
        res = await conn.execute(
            select(Message.role).where(Message.conversation_id == cid)
        )
        roles = {row[0] for row in res.all()}
        assert len(roles) == 2
        assert roles == {MessageRole.user, MessageRole.assistant}

    await engine.dispose()
