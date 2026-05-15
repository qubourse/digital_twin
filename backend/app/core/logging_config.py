"""Logs structurés JSON (stderr) + export OTLP optionnel via le collector."""

from __future__ import annotations

import logging
import sys
from typing import Any

import structlog
from opentelemetry import trace
from opentelemetry._logs import set_logger_provider
from opentelemetry.exporter.otlp.proto.grpc._log_exporter import OTLPLogExporter
from opentelemetry.sdk._logs import LoggerProvider, LoggingHandler
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.resources import DEPLOYMENT_ENVIRONMENT, SERVICE_NAME, Resource

from app.core.config import Settings
from app.core.telemetry import _grpc_endpoint

_configured = False


def reset_logging_for_tests() -> None:
    """Réinitialise la config pour les tests (évite le cache global)."""
    global _configured
    _configured = False
    logging.getLogger("app").handlers.clear()


def _parse_level(name: str) -> int:
    level = getattr(logging, name.upper(), None)
    if isinstance(level, int):
        return level
    return logging.INFO


def _add_service_context(
    settings: Settings,
) -> structlog.types.Processor:
    def processor(
        _logger: logging.Logger,
        _method_name: str,
        event_dict: dict[str, Any],
    ) -> dict[str, Any]:
        event_dict.setdefault("service", settings.otel_service_name)
        event_dict.setdefault("env", settings.app_env)
        return event_dict

    return processor


def _add_otel_context(
    _logger: logging.Logger,
    _method_name: str,
    event_dict: dict[str, Any],
) -> dict[str, Any]:
    span = trace.get_current_span()
    ctx = span.get_span_context()
    if ctx.is_valid:
        event_dict["trace_id"] = format(ctx.trace_id, "032x")
        event_dict["span_id"] = format(ctx.span_id, "016x")
    return event_dict


_OTEL_LOG_ATTR_TYPES = (bool, str, bytes, int, float)
# Python 3.12+ : LogRecord n’expose plus __slots__ sur la classe.
_LOGRECORD_STANDARD_KEYS = frozenset(
    {
        "name",
        "msg",
        "args",
        "levelname",
        "levelno",
        "pathname",
        "filename",
        "module",
        "exc_info",
        "exc_text",
        "stack_info",
        "lineno",
        "funcName",
        "created",
        "msecs",
        "relativeCreated",
        "thread",
        "threadName",
        "processName",
        "process",
        "taskName",
        "message",
    }
)


def _is_otel_serializable(value: object) -> bool:
    if isinstance(value, _OTEL_LOG_ATTR_TYPES):
        return True
    if isinstance(value, (list, tuple)):
        return all(isinstance(item, _OTEL_LOG_ATTR_TYPES) for item in value)
    return False


def _set_logrecord_slot(record: logging.LogRecord, name: str, default: object) -> None:
    """Définit un slot manquant ; hasattr() est peu fiable sur les LogRecord makeLogRecord."""
    try:
        getattr(record, name)
    except AttributeError:
        setattr(record, name, default)


def _ensure_logrecord_complete(record: logging.LogRecord) -> None:
    """structlog peut laisser des LogRecord incomplets ; OTEL exige tous les slots."""
    _set_logrecord_slot(record, "args", ())
    _set_logrecord_slot(record, "exc_info", None)
    _set_logrecord_slot(record, "exc_text", None)
    _set_logrecord_slot(record, "stack_info", None)
    try:
        getattr(record, "message")
    except AttributeError:
        try:
            record.message = record.getMessage()
        except Exception:
            record.message = str(getattr(record, "msg", ""))


def _coerce_log_message_for_otel(record: logging.LogRecord) -> None:
    """OTLP n’accepte pas un corps dict contenant des None (structlog)."""
    msg = record.msg
    if isinstance(msg, dict):
        event = msg.get("event") or msg.get("message") or ""
        record.msg = str(event)
    elif msg is not None and not isinstance(msg, str):
        record.msg = str(msg)
    try:
        record.message = record.getMessage()
    except Exception:
        record.message = str(record.msg)


def _sanitize_logrecord_for_otel(record: logging.LogRecord) -> None:
    _ensure_logrecord_complete(record)
    _coerce_log_message_for_otel(record)
    for key in list(record.__dict__):
        if key.startswith("_"):
            delattr(record, key)
            continue
        if key in _LOGRECORD_STANDARD_KEYS:
            continue
        value = record.__dict__[key]
        if value is None or not _is_otel_serializable(value):
            delattr(record, key)


class _SafeOtelLoggingHandler(LoggingHandler):
    """LoggingHandler OTEL compatible avec les LogRecord partiels de structlog."""

    def emit(self, record: logging.LogRecord) -> None:
        try:
            # Ne pas muter le record partagé : le StreamHandler structlog passe après.
            otel_record = logging.makeLogRecord(record.__dict__)
            _sanitize_logrecord_for_otel(otel_record)
            super().emit(otel_record)
        except Exception:
            self.handleError(record)


def _attach_otlp_log_handler(
    app_logger: logging.Logger,
    settings: Settings,
    level: int,
) -> None:
    resource = Resource.create(
        {
            SERVICE_NAME: settings.otel_service_name,
            DEPLOYMENT_ENVIRONMENT: settings.app_env,
        }
    )
    logger_provider = LoggerProvider(resource=resource)
    set_logger_provider(logger_provider)
    exporter = OTLPLogExporter(
        endpoint=_grpc_endpoint(settings.otel_exporter_otlp_endpoint),
        insecure=True,
    )
    logger_provider.add_log_record_processor(BatchLogRecordProcessor(exporter))
    otlp_handler = _SafeOtelLoggingHandler(level=level, logger_provider=logger_provider)
    app_logger.addHandler(otlp_handler)


def configure_logging(settings: Settings) -> None:
    global _configured
    if _configured:
        return

    level = _parse_level(settings.log_level)
    service_processor = _add_service_context(settings)

    shared_processors: list[structlog.types.Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.ExtraAdder(),
        structlog.processors.TimeStamper(fmt="iso", key="timestamp"),
        service_processor,
        _add_otel_context,
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.UnicodeDecoder(),
    ]

    structlog.configure(
        processors=[
            *shared_processors,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

    formatter = structlog.stdlib.ProcessorFormatter(
        foreign_pre_chain=shared_processors,
        processors=[
            structlog.processors.EventRenamer("message"),
            structlog.processors.JSONRenderer(),
        ],
    )
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(formatter)

    app_logger = logging.getLogger("app")
    app_logger.handlers.clear()
    app_logger.setLevel(level)
    app_logger.propagate = False

    # OTLP avant le StreamHandler : structlog/ProcessorFormatter peut altérer le record.
    if settings.otel_enabled:
        _attach_otlp_log_handler(app_logger, settings, level)
    app_logger.addHandler(handler)

    _configured = True
