from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import health
from app.api.v1 import router as v1_router
from app.core.config import get_settings
from app.core.http_exceptions import register_http_exception_logging
from app.core.logging_config import configure_logging
from app.core.telemetry import configure_telemetry, instrument_fastapi
from app.db.session import setup_database, teardown_database

logger = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    if settings.database_url:
        setup_database(app, settings.database_url)
        startup_kwargs: dict[str, object] = {
            "database": "configured",
            "otel_enabled": settings.otel_enabled,
            "otel_service": settings.otel_service_name,
        }
        if settings.otel_enabled:
            startup_kwargs["otel_endpoint"] = settings.otel_exporter_otlp_endpoint
        logger.info("app.startup", **startup_kwargs)
    else:
        startup_kwargs = {
            "database": "not_configured",
            "otel_enabled": settings.otel_enabled,
            "otel_service": settings.otel_service_name,
        }
        if settings.otel_enabled:
            startup_kwargs["otel_endpoint"] = settings.otel_exporter_otlp_endpoint
        logger.info("app.startup", **startup_kwargs)

    yield

    await teardown_database(app)
    logger.info("app.shutdown")


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings)
    configure_telemetry(settings)

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="POC API — Digital Twin Assistant (évolutif).",
        lifespan=lifespan,
    )

    instrument_fastapi(app, settings)
    register_http_exception_logging(app)

    _origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_origins or ["http://localhost:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health.router)
    app.include_router(v1_router, prefix="/v1")
    return app


app = create_app()
