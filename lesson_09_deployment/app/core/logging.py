"""
Logging setup.

* Development:  readable text lines
    2026-12-10 23:10:01 INFO    [3f2a…] app.access: GET /api/v1/items -> 200 (4.1 ms)
* Production (LOG_JSON=true): ONE JSON object per line
    {"ts": "...", "level": "INFO", "logger": "app.access", "message": "...",
     "request_id": "3f2a…", "method": "GET", "path": "/api/v1/items", "status": 200, ...}
  Log platforms (Datadog, ELK, Loki, CloudWatch) can then SEARCH and FILTER by
  any field: "show me all 500s for request_id=3f2a…".

The request_id of the current request is added to EVERY log line automatically
(via a ContextVar set by the middleware), so you can find all logs of one request.
"""
import json
import logging
import sys
from contextvars import ContextVar
from datetime import datetime, timezone

# The request id of the request currently being handled (set by the middleware).
# ContextVar = like a global variable, but separate for every concurrent request.
request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)

# Attributes every LogRecord has - everything else was passed via `extra=`.
_STANDARD_ATTRS = set(vars(logging.LogRecord("", 0, "", 0, "", (), None))) | {"message", "asctime", "taskName"}


_default_record_factory = logging.getLogRecordFactory()


def _record_factory(*args, **kwargs) -> logging.LogRecord:
    """
    Runs for EVERY log record, at creation time -> every handler (console, file,
    log shipper, pytest's caplog) sees `record.request_id`.
    (A logging.Filter on one handler would only help THAT handler.)
    """
    record = _default_record_factory(*args, **kwargs)
    record.request_id = request_id_var.get() or "-"
    return record


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        data = {
            "ts": datetime.fromtimestamp(record.created, timezone.utc).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        # add every `extra={...}` field (method, path, status, duration_ms, request_id...)
        for key, value in record.__dict__.items():
            if key not in _STANDARD_ATTRS and key not in data:
                data[key] = value
        if record.exc_info:
            data["exc_info"] = self.formatException(record.exc_info)   # stack trace
        return json.dumps(data, default=str)


TEXT_FORMAT = "%(asctime)s %(levelname)-7s [%(request_id)s] %(name)s: %(message)s"


def setup_logging(level: str = "INFO", json_logs: bool = False) -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.name = "app"
    handler.setFormatter(JsonFormatter() if json_logs else logging.Formatter(TEXT_FORMAT))

    logging.setLogRecordFactory(_record_factory)

    root = logging.getLogger()
    # replace only OUR handler (keeps handlers added by pytest etc.)
    root.handlers = [h for h in root.handlers if h.name != "app"] + [handler]
    root.setLevel(level.upper())

    # Let uvicorn's own logs use our format...
    for name in ("uvicorn", "uvicorn.error"):
        logging.getLogger(name).handlers.clear()
        logging.getLogger(name).propagate = True
    # ...and silence uvicorn's access log: our middleware writes a better one
    # (with request_id + duration).
    logging.getLogger("uvicorn.access").handlers.clear()
    logging.getLogger("uvicorn.access").propagate = False
    # httpx logs every outgoing request at INFO - too noisy
    logging.getLogger("httpx").setLevel(logging.WARNING)
