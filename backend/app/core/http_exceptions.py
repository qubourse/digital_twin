"""Journalisation des réponses HTTP d'erreur (détail visible dans les logs Docker)."""

from __future__ import annotations

from typing import Any

import structlog
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

logger = structlog.get_logger(__name__)


def _client_host(request: Request) -> str | None:
    if request.client is None:
        return None
    return request.client.host


def register_http_exception_logging(app: FastAPI) -> None:
    @app.exception_handler(HTTPException)
    async def log_http_exception(request: Request, exc: HTTPException) -> JSONResponse:
        if exc.status_code >= 400:
            logger.warning(
                "http.exception",
                method=request.method,
                path=request.url.path,
                status_code=exc.status_code,
                detail=exc.detail,
                client=_client_host(request),
            )
        headers = exc.headers if exc.headers else None
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail},
            headers=headers,
        )

    @app.exception_handler(RequestValidationError)
    async def log_validation_exception(
        request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        errors: list[dict[str, Any]] = exc.errors()
        logger.warning(
            "http.validation_error",
            method=request.method,
            path=request.url.path,
            errors=errors,
            client=_client_host(request),
        )
        return JSONResponse(status_code=422, content={"detail": errors})
