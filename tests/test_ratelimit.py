from httpx import AsyncClient

from app.core.config import settings


async def test_auth_endpoints_are_rate_limited(
    client: AsyncClient, admin, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "rate_limit_auth_per_minute", 2)

    for _ in range(2):
        response = await client.post(
            "/api/v1/auth/login",
            json={"email": "admin@test.com", "password": "wrong-password"},
        )
        assert response.status_code == 401

    blocked = await client.post(
        "/api/v1/auth/login",
        json={"email": "admin@test.com", "password": "wrong-password"},
    )
    assert blocked.status_code == 429
    assert "Rate limit exceeded" in blocked.json()["detail"]
    assert int(blocked.headers["retry-after"]) > 0


async def test_write_endpoints_are_rate_limited(
    client: AsyncClient, admin_headers, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "rate_limit_writes_per_minute", 1)

    first = await client.post(
        "/api/v1/members",
        headers=admin_headers,
        json={"first_name": "First", "last_name": "Member", "phone": "09121110001"},
    )
    assert first.status_code == 201

    second = await client.post(
        "/api/v1/members",
        headers=admin_headers,
        json={"first_name": "Second", "last_name": "Member", "phone": "09121110002"},
    )
    assert second.status_code == 429


async def test_reads_are_not_rate_limited(client: AsyncClient, admin_headers) -> None:
    for _ in range(5):
        response = await client.get("/api/v1/members", headers=admin_headers)
        assert response.status_code == 200


async def test_rate_limiting_can_be_disabled(
    client: AsyncClient, admin, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "rate_limit_enabled", False)
    monkeypatch.setattr(settings, "login_max_attempts", 100)

    for _ in range(15):
        response = await client.post(
            "/api/v1/auth/login",
            json={"email": "admin@test.com", "password": "wrong-password"},
        )
        assert response.status_code == 401
