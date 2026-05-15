import pytest


@pytest.mark.asyncio
async def test_version(client_no_db):
    r = await client_no_db.get("/version")
    assert r.status_code == 200
    data = r.json()
    assert "version" in data
    assert "name" in data


@pytest.mark.asyncio
async def test_health_without_database_url(client_no_db):
    r = await client_no_db.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}
