"""Lightweight in-process rate limiting.

This protects a single-process deployment (the default for this project). If the
API is scaled to several workers or replicas, back these counters with a shared
store such as Redis instead.
"""

from collections import defaultdict, deque
from time import monotonic

from fastapi import Request, status
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.core.errors import error_payload

_AUTH_PATHS = {
    "/api/v1/auth/login",
    "/api/v1/auth/token",
    "/api/v1/auth/refresh",
    "/api/v1/auth/forgot-password",
    "/api/v1/auth/reset-password",
}
_WRITE_METHODS = {"POST", "PATCH", "PUT", "DELETE"}

# Bucket -> {key -> request timestamps}
_hits: dict[str, dict[str, deque[float]]] = defaultdict(dict)


def reset_rate_limits() -> None:
    """Clear all counters (used by tests and after a config change)."""
    _hits.clear()


def _bucket_for(method: str, path: str) -> tuple[str, int] | None:
    if not settings.rate_limit_enabled:
        return None
    if method == "POST" and path in _AUTH_PATHS:
        return "auth", settings.rate_limit_auth_per_minute
    if method in _WRITE_METHODS and path.startswith(settings.api_v1_prefix):
        return "write", settings.rate_limit_writes_per_minute
    return None


def _prune(bucket: str, key: str, now: float) -> deque[float]:
    per_key = _hits[bucket]
    hits = per_key.setdefault(key, deque())
    cutoff = now - 60.0
    while hits and hits[0] <= cutoff:
        hits.popleft()
    # Bound memory usage if many clients appear within the window.
    if len(per_key) > 5000:
        for stale in [k for k, v in per_key.items() if not v]:
            per_key.pop(stale, None)
    return hits


def check_rate_limit(request: Request) -> JSONResponse | None:
    bucket = _bucket_for(request.method, request.url.path)
    if bucket is None:
        return None

    name, limit = bucket
    client = request.client.host if request.client else "unknown"
    now = monotonic()
    hits = _prune(name, client, now)

    if len(hits) >= limit:
        retry_after = max(1, int(60 - (now - hits[0])) + 1)
        return JSONResponse(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            content=error_payload(
                status.HTTP_429_TOO_MANY_REQUESTS,
                "Rate limit exceeded. Please retry later.",
            ),
            headers={"Retry-After": str(retry_after)},
        )

    hits.append(now)
    return None
