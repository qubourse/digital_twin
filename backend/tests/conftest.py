import os

import pytest
from asgi_lifespan import LifespanManager

from app.core.logging_config import reset_logging_for_tests
from app.core.telemetry import reset_telemetry_for_tests


@pytest.fixture(autouse=True)
def disable_otel(monkeypatch):
    monkeypatch.setenv("OTEL_ENABLED", "false")
    reset_logging_for_tests()
    reset_telemetry_for_tests()


def _postgres_url() -> str | None:
    url = os.environ.get("TEST_DATABASE_URL") or os.environ.get("DATABASE_URL")
    if not url or not url.startswith("postgresql"):
        return None
    return url


@pytest.fixture
def clear_settings_cache():
    from app.core.config import get_settings

    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
async def client_no_db(monkeypatch, clear_settings_cache):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("TEST_DATABASE_URL", raising=False)
    from app.main import create_app

    app = create_app()
    from httpx import ASGITransport, AsyncClient

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


@pytest.fixture
def postgres_url():
    url = _postgres_url()
    if url is None:
        pytest.skip("Requires TEST_DATABASE_URL or DATABASE_URL (postgresql+asyncpg)")
    return url


@pytest.fixture
async def integration_app(postgres_url, monkeypatch, clear_settings_cache):
    monkeypatch.setenv("DATABASE_URL", postgres_url)
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine

    from app.db.base import Base
    from app.db.session import teardown_database
    from app.main import create_app
    from app.models import (  # noqa: F401
        Conversation,
        KnowledgeChunk,
        KnowledgeItem,
        MemoryEntry,
        Message,
        UsageEvent,
    )

    engine = create_async_engine(postgres_url)
    async with engine.begin() as conn:
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    app = create_app()
    try:
        async with LifespanManager(app):
            yield app
    finally:
        await teardown_database(app)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
        await engine.dispose()
