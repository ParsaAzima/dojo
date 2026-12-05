import json
import logging

from httpx import AsyncClient

from app.core.logging import JsonFormatter, configure_logging


async def test_request_ids_are_accepted_and_generated(client: AsyncClient) -> None:
    echoed = await client.get("/", headers={"X-Request-ID": "trace-abc-123"})
    assert echoed.status_code == 200
    assert echoed.headers["x-request-id"] == "trace-abc-123"

    generated = await client.get("/")
    request_id = generated.headers["x-request-id"]
    assert len(request_id) == 32
    assert int(request_id, 16) >= 0


async def test_requests_are_logged_with_request_context(
    client: AsyncClient, caplog
) -> None:
    with caplog.at_level(logging.INFO, logger="app.request"):
        await client.get("/", headers={"X-Request-ID": "ctx-1"})

    records = [record for record in caplog.records if record.name == "app.request"]
    assert records
    record = records[-1]
    assert record.request_id == "ctx-1"
    assert record.method == "GET"
    assert record.path == "/"
    assert record.status_code == 200
    assert record.duration_ms >= 0


def test_json_formatter_renders_request_fields() -> None:
    log_record = logging.LogRecord(
        name="app.request",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="request",
        args=(),
        exc_info=None,
    )
    log_record.request_id = "abc"
    log_record.method = "POST"
    log_record.path = "/api/v1/payments"
    log_record.status_code = 201
    log_record.duration_ms = 12.5

    payload = json.loads(JsonFormatter().format(log_record))
    assert payload["level"] == "INFO"
    assert payload["message"] == "request"
    assert payload["request_id"] == "abc"
    assert payload["method"] == "POST"
    assert payload["path"] == "/api/v1/payments"
    assert payload["status_code"] == 201
    assert payload["duration_ms"] == 12.5
    assert payload["timestamp"]


def test_configure_logging_installs_a_single_handler() -> None:
    configure_logging(level="WARNING", json_output=True)
    root = logging.getLogger()
    assert len(root.handlers) == 1
    assert root.level == logging.WARNING
    assert isinstance(root.handlers[0].formatter, JsonFormatter)

    # Restore the suite-friendly defaults.
    configure_logging(level="INFO", json_output=True)
