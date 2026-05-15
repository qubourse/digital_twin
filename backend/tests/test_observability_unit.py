import json
import logging
from io import StringIO

import pytest

from app.core.config import Settings
from app.core.logging_config import (
    _coerce_log_message_for_otel,
    _ensure_logrecord_complete,
    _sanitize_logrecord_for_otel,
    configure_logging,
    reset_logging_for_tests,
)
from app.core.telemetry import configure_telemetry, reset_telemetry_for_tests


@pytest.fixture(autouse=True)
def reset_observability():
    reset_logging_for_tests()
    reset_telemetry_for_tests()
    yield
    reset_logging_for_tests()
    reset_telemetry_for_tests()


def test_configure_logging_emits_json(clear_settings_cache):
    captured = StringIO()
    settings = Settings(log_level="INFO", otel_enabled=False)
    configure_logging(settings)

    app_logger = logging.getLogger("app")
    for handler in app_logger.handlers:
        if isinstance(handler, logging.StreamHandler):
            handler.stream = captured

    log = logging.getLogger("app.observability_test")
    log.info("ping")

    raw = captured.getvalue().strip()
    assert raw, "aucune ligne de log JSON produite"
    parsed = json.loads(raw.splitlines()[-1])
    assert parsed["message"] == "ping"
    assert "timestamp" in parsed
    assert parsed.get("service") == settings.otel_service_name
    assert parsed.get("env") == settings.app_env


def test_ensure_logrecord_complete_adds_missing_slots():
    record = logging.LogRecord(
        name="app.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="ping",
        args=(),
        exc_info=None,
    )
    del record.exc_info
    del record.exc_text

    _ensure_logrecord_complete(record)

    assert record.exc_info is None
    assert record.exc_text is None
    assert record.message == "ping"


def test_sanitize_logrecord_strips_none_extras():
    record = logging.makeLogRecord(
        {
            "name": "app.test",
            "levelno": logging.INFO,
            "levelname": "INFO",
            "pathname": __file__,
            "lineno": 1,
            "msg": "ping",
        }
    )
    record.optional_field = None
    record.kept = "yes"

    _sanitize_logrecord_for_otel(record)

    assert not hasattr(record, "optional_field")
    assert record.kept == "yes"


def test_coerce_log_message_dict_body():
    record = logging.makeLogRecord(
        {
            "name": "app.test",
            "levelno": logging.INFO,
            "levelname": "INFO",
            "pathname": __file__,
            "lineno": 1,
            "msg": {"event": "app.startup", "otel_endpoint": None},
        }
    )
    _coerce_log_message_for_otel(record)
    assert record.msg == "app.startup"


def test_sanitize_logrecord_for_otel_structlog_internals():
    record = logging.makeLogRecord(
        {
            "name": "app.test",
            "levelno": logging.INFO,
            "levelname": "INFO",
            "pathname": __file__,
            "lineno": 1,
            "msg": "ping",
        }
    )
    record._logger = logging.getLogger("app.test")  # type: ignore[attr-defined]
    record.conversation_id = "abc-123"
    record.bad = {"nested": True}

    _sanitize_logrecord_for_otel(record)

    assert not hasattr(record, "_logger")
    assert record.name == "app.test"
    assert record.exc_info is None
    assert record.conversation_id == "abc-123"
    assert not hasattr(record, "bad")


def test_configure_telemetry_noop_when_disabled(clear_settings_cache):
    settings = Settings(otel_enabled=False)
    configure_telemetry(settings)
    from opentelemetry import trace

    provider = trace.get_tracer_provider()
    assert provider.__class__.__name__ in (
        "ProxyTracerProvider",
        "NoOpTracerProvider",
        "TracerProvider",
    )
