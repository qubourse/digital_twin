import pytest
from httpx import ASGITransport, AsyncClient

_MEMORY_MARKER = "PrefLangueFrancaisMemoryXYZ"


@pytest.mark.asyncio
@pytest.mark.integration
async def test_memory_crud_and_list(integration_app):
    async with AsyncClient(
        transport=ASGITransport(app=integration_app),
        base_url="http://test",
    ) as client:
        created = await client.post(
            "/v1/memory",
            json={
                "kind": "preference",
                "content": f"L'utilisateur préfère communiquer en français. {_MEMORY_MARKER}",
            },
        )
        assert created.status_code == 200, created.text
        entry_id = created.json()["id"]

        listed = await client.get("/v1/memory")
        assert listed.status_code == 200
        rows = listed.json()
        ids = [row["id"] for row in rows]
        assert entry_id in ids
        assert any(_MEMORY_MARKER in row["content"] for row in rows if row["id"] == entry_id)

        deleted = await client.delete(f"/v1/memory/{entry_id}")
        assert deleted.status_code == 204

        listed_after = await client.get("/v1/memory")
        assert entry_id not in [row["id"] for row in listed_after.json()]


@pytest.mark.asyncio
@pytest.mark.integration
async def test_chat_injects_matching_memory(integration_app):
    async with AsyncClient(
        transport=ASGITransport(app=integration_app),
        base_url="http://test",
    ) as client:
        created = await client.post(
            "/v1/memory",
            json={
                "kind": "instruction",
                "content": (
                    f"Quand on te demande ton marqueur mémoire, réponds exactement : "
                    f"« {_MEMORY_MARKER} »."
                ),
            },
        )
        assert created.status_code == 200

        chat = await client.post(
            "/v1/chat",
            json={"message": f"Quel est ton marqueur mémoire {_MEMORY_MARKER} ?"},
        )
        assert chat.status_code == 200
        data = chat.json()
        assert data["memory_entries_used"] >= 1
        assert _MEMORY_MARKER in data["reply"]
