from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from app.models.usage import UsageEvent, UsageOperation
from app.services.usage.recorder import record_usage_event


@pytest.mark.asyncio
@pytest.mark.integration
async def test_usage_summary_and_events(integration_app):
    maker = integration_app.state.session_maker
    async with maker() as session:
        async with session.begin():
            await record_usage_event(
                session,
                operation=UsageOperation.chat_completion,
                provider="openai_compatible",
                model="gpt-4o-mini",
                usage={
                    "prompt_tokens": 100,
                    "completion_tokens": 50,
                    "total_tokens": 150,
                },
                duration_ms=120.5,
                metadata={"conversation_id": str(uuid4())},
            )
            await record_usage_event(
                session,
                operation=UsageOperation.embedding,
                provider="openai_compatible",
                model="text-embedding-3-small",
                usage={"prompt_tokens": 200, "total_tokens": 200},
                duration_ms=45.0,
                metadata={"batch_size": 2},
            )

    now = datetime.now(UTC)
    from_iso = (now - timedelta(days=1)).isoformat()
    to_iso = (now + timedelta(minutes=1)).isoformat()

    async with AsyncClient(
        transport=ASGITransport(app=integration_app),
        base_url="http://test",
    ) as client:
        summary = await client.get(
            "/v1/usage/summary",
            params={"from": from_iso, "to": to_iso},
        )
        assert summary.status_code == 200, summary.text
        data = summary.json()
        assert data["request_count"] == 2
        assert data["total_tokens"] == 350
        assert data["total_cost_usd"] > 0
        assert len(data["by_operation"]) == 2

        daily = await client.get(
            "/v1/usage/daily",
            params={"from": from_iso, "to": to_iso},
        )
        assert daily.status_code == 200, daily.text
        assert len(daily.json()) >= 1

        events = await client.get(
            "/v1/usage/events",
            params={"from": from_iso, "to": to_iso, "limit": 10},
        )
        assert events.status_code == 200, events.text
        body = events.json()
        assert body["total"] == 2
        assert len(body["items"]) == 2
        assert body["items"][0]["operation"] in (
            "chat_completion",
            "embedding",
        )


@pytest.mark.asyncio
async def test_usage_endpoints_require_db(client_no_db):
    r = await client_no_db.get("/v1/usage/summary")
    assert r.status_code == 503
