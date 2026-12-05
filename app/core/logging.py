"""Structured JSON logging with a per-request correlation id."""

import json
import logging
import sys
from contextvars import ContextVar
from datetime import UTC, datetime

REQUEST_ID: ContextVar[str] = ContextVar("request_id", default="-")

REQUEST_FIELDS = ("request_id", "method", "path", "status_code", "duration_ms", "client_ip")


class JsonFormatter(logging.Formatter):
    """Render each record as one JSON object, preserving request extras."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": datetime.now(UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": REQUEST_ID.get(),
        }
        for field in REQUEST_FIELDS:
            if hasattr(record, field):
                payload[field] = getattr(record, field)
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False, default=str)


def configure_logging(*, level: str = "INFO", json_output: bool = True) -> None:
    """Install a single stdout handler.

    Uvicorn's plain access log is disabled when JSON logging is on: the request
    middleware emits the structured equivalent with ids and timings.
    """
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        JsonFormatter()
        if json_output
        else logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    )

    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level.upper())

    if json_output:
        access = logging.getLogger("uvicorn.access")
        access.handlers.clear()
        access.disabled = True
