from httpx import AsyncClient

from app.core.config import settings


async def _login(client: AsyncClient, email: str, password: str):
    return await client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    )


async def test_failed_attempts_lock_the_account(
    client: AsyncClient, admin, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "login_max_attempts", 3)

    for _ in range(3):
        response = await _login(client, "admin@test.com", "wrong-password")
        assert response.status_code == 401

    locked = await _login(client, "admin@test.com", "password123")
    assert locked.status_code == 429
    assert "Too many failed login attempts" in locked.json()["detail"]
    assert int(locked.headers["retry-after"]) > 0

    # Even the right password stays blocked while the account is locked.
    again = await _login(client, "admin@test.com", "password123")
    assert again.status_code == 429


async def test_successful_login_clears_failures(
    client: AsyncClient, admin, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "login_max_attempts", 3)

    for _ in range(2):
        assert (
            await _login(client, "admin@test.com", "wrong-password")
        ).status_code == 401

    assert (await _login(client, "admin@test.com", "password123")).status_code == 200

    # Counter was reset, so another two failures do not lock the account.
    for _ in range(2):
        assert (
            await _login(client, "admin@test.com", "wrong-password")
        ).status_code == 401
    assert (await _login(client, "admin@test.com", "password123")).status_code == 200


async def test_ip_is_throttled_across_emails(client: AsyncClient, admin, monkeypatch) -> None:
    monkeypatch.setattr(settings, "login_max_attempts", 3)

    for index in range(3):
        response = await _login(client, f"nobody{index}@test.com", "wrong-password")
        assert response.status_code == 401

    blocked = await _login(client, "admin@test.com", "password123")
    assert blocked.status_code == 429


async def test_x_forwarded_for_does_not_bypass_email_lock(
    client: AsyncClient, admin, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "login_max_attempts", 2)

    for _ in range(2):
        await _login(client, "admin@test.com", "wrong-password")

    response = await client.post(
        "/api/v1/auth/login",
        json={"email": "admin@test.com", "password": "password123"},
        headers={"X-Forwarded-For": "203.0.113.9"},
    )
    assert response.status_code == 429
