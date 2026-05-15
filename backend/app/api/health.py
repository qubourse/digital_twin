import structlog
from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import text

from app.core.config import get_settings

logger = structlog.get_logger(__name__)
router = APIRouter(tags=["system"])


@router.get("/health", summary="Santé du service")
async def health(request: Request) -> dict[str, str]:
    settings = get_settings()
    if not settings.database_url:
        return {"status": "ok"}

    engine = getattr(request.app.state, "engine", None)
    if engine is None:
        return {"status": "ok"}

    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
    except Exception as exc:
        logger.error("health.db_unavailable", error=str(exc))
        raise HTTPException(
            status_code=503,
            detail={"status": "error", "db": "unreachable"},
        ) from exc
    return {"status": "ok", "db": "ok"}


@router.get("/version", summary="Version de l’API")
async def version() -> dict[str, str]:
    settings = get_settings()
    return {"version": settings.app_version, "name": settings.app_name}
