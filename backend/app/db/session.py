from collections.abc import AsyncGenerator

from fastapi import HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine


def setup_database(app: object, database_url: str) -> None:
    engine = create_async_engine(
        database_url,
        pool_pre_ping=True,
    )
    app.state.engine = engine
    app.state.session_maker = async_sessionmaker(
        engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )


async def teardown_database(app: object) -> None:
    engine = getattr(app.state, "engine", None)
    if engine is not None:
        await engine.dispose()
        app.state.engine = None
        app.state.session_maker = None


async def get_db(request: Request) -> AsyncGenerator[AsyncSession, None]:
    maker = getattr(request.app.state, "session_maker", None)
    if maker is None:
        raise HTTPException(
            status_code=503,
            detail="Database not configured (set DATABASE_URL).",
        )
    async with maker() as session:
        yield session
