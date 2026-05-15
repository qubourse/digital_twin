"""OpenTelemetry : traces OTLP vers le collector, instrumentations auto."""

from __future__ import annotations

import os

import structlog
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from opentelemetry.sdk.resources import DEPLOYMENT_ENVIRONMENT, SERVICE_NAME, Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.sdk.trace.sampling import ParentBasedTraceIdRatio

from app.core.config import Settings

_configured = False
_instrumented_libs = False


def reset_telemetry_for_tests() -> None:
    global _configured, _instrumented_libs
    _configured = False
    _instrumented_libs = False


def _grpc_endpoint(endpoint: str) -> str:
    for prefix in ("https://", "http://"):
        if endpoint.startswith(prefix):
            return endpoint[len(prefix) :]
    return endpoint


def configure_telemetry(settings: Settings) -> None:
    """Initialise le TracerProvider et les instrumentations httpx / SQLAlchemy."""
    global _configured, _instrumented_libs
    if not settings.otel_enabled or _configured:
        return

    resource = Resource.create(
        {
            SERVICE_NAME: settings.otel_service_name,
            DEPLOYMENT_ENVIRONMENT: settings.app_env,
        }
    )
    sampler = ParentBasedTraceIdRatio(settings.otel_traces_sampler_arg)
    provider = TracerProvider(resource=resource, sampler=sampler)
    exporter = OTLPSpanExporter(
        endpoint=_grpc_endpoint(settings.otel_exporter_otlp_endpoint),
        insecure=True,
    )
    provider.add_span_processor(BatchSpanProcessor(exporter))
    trace.set_tracer_provider(provider)
    _configured = True

    if not _instrumented_libs:
        HTTPXClientInstrumentor().instrument()
        SQLAlchemyInstrumentor().instrument()
        _instrumented_libs = True


def instrument_fastapi(app, settings: Settings) -> None:
    if settings.otel_enabled:
        FastAPIInstrumentor.instrument_app(
            app,
            excluded_urls="/health,/version",
        )


def get_tracer(name: str) -> trace.Tracer:
    return trace.get_tracer(name)
