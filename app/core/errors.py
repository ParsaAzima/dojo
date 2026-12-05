"""The stable error envelope returned by every failing API request."""

from typing import Any

ERROR_CODES = {
    400: "bad_request",
    401: "unauthorized",
    403: "forbidden",
    404: "not_found",
    409: "conflict",
    422: "validation_error",
    429: "too_many_requests",
    500: "internal_error",
    503: "service_unavailable",
}


def error_payload(status_code: int, message: Any, details: Any | None = None) -> dict[str, Any]:
    """Build ``{"detail": ..., "error": {"code", "message", "details"?}}``.

    ``detail`` stays for backwards compatibility with FastAPI clients; the
    machine-readable code lives under ``error.code``.
    """
    error: dict[str, Any] = {
        "code": ERROR_CODES.get(status_code, "error"),
        "message": message,
    }
    if details is not None:
        error["details"] = details
    return {"detail": message, "error": error}
