"""Unit tests for the log formatter - no HTTP needed."""
import json
import logging

from app.core.logging import JsonFormatter, request_id_var, setup_logging


def make_record(msg="hello %s", args=("world",), **extra) -> logging.LogRecord:
    record = logging.LogRecord("app.test", logging.INFO, __file__, 1, msg, args, None)
    for k, v in extra.items():
        setattr(record, k, v)
    return record


def test_json_formatter_basic_fields():
    data = json.loads(JsonFormatter().format(make_record()))
    assert data["level"] == "INFO"
    assert data["logger"] == "app.test"
    assert data["message"] == "hello world"
    assert data["ts"].endswith("+00:00")          # UTC timestamp


def test_json_formatter_includes_extra_fields():
    data = json.loads(JsonFormatter().format(make_record(status=404, path="/x", duration_ms=1.5)))
    assert data["status"] == 404 and data["path"] == "/x" and data["duration_ms"] == 1.5


def test_json_formatter_includes_stack_trace():
    try:
        raise ValueError("boom")
    except ValueError:
        import sys
        record = logging.LogRecord("app", logging.ERROR, __file__, 1, "failed", (), sys.exc_info())
    data = json.loads(JsonFormatter().format(record))
    assert "ValueError: boom" in data["exc_info"]


def capture_one(logger_name: str = "app.test") -> logging.LogRecord:
    """Log one line through the REAL logging machinery and return the record."""
    records: list[logging.LogRecord] = []

    class ListHandler(logging.Handler):
        def emit(self, record):
            records.append(record)

    logger = logging.getLogger(logger_name)
    handler = ListHandler()
    logger.addHandler(handler)
    try:
        logger.warning("something happened")
    finally:
        logger.removeHandler(handler)
    return records[0]


def test_every_record_gets_request_id_inside_a_request():
    setup_logging()
    token = request_id_var.set("req-123")
    try:
        assert capture_one().request_id == "req-123"
    finally:
        request_id_var.reset(token)


def test_request_id_outside_a_request_is_dash():
    setup_logging()
    assert capture_one().request_id == "-"
