from httpx import AsyncClient

from app.core.config import settings


async def _request_reset(client: AsyncClient, email: str) -> dict:
    response = await client.post(
        "/api/v1/auth/forgot-password", json={"email": email}
    )
    assert response.status_code == 202, response.text
    return response.json()


async def test_reset_flow_replaces_the_password(client: AsyncClient, admin) -> None:
    body = await _request_reset(client, "admin@test.com")
    assert body["reset_token"]
    assert body["expires_at"]

    reset = await client.post(
        "/api/v1/auth/reset-password",
        json={"token": body["reset_token"], "new_password": "brand-new-pass-1"},
    )
    assert reset.status_code == 200

    old = await client.post(
        "/api/v1/auth/login",
        json={"email": "admin@test.com", "password": "password123"},
    )
    assert old.status_code == 401

    new = await client.post(
        "/api/v1/auth/login",
        json={"email": "admin@test.com", "password": "brand-new-pass-1"},
    )
    assert new.status_code == 200

    reused = await client.post(
        "/api/v1/auth/reset-password",
        json={"token": body["reset_token"], "new_password": "another-pass-2"},
    )
    assert reused.status_code == 400


async def test_unknown_email_gets_a_generic_response(
    client: AsyncClient, admin
) -> None:
    body = await _request_reset(client, "nobody@test.com")
    assert body["reset_token"] is None
    assert body["expires_at"] is None
    assert "if an account exists" in body["detail"].lower()


async def test_reset_token_is_hidden_in_production(
    client: AsyncClient, admin, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "env", "production")
    body = await _request_reset(client, "admin@test.com")
    assert body["reset_token"] is None

    # The token still exists server-side, so a made-up token is rejected.
    response = await client.post(
        "/api/v1/auth/reset-password",
        json={"token": "x" * 43, "new_password": "brand-new-pass-1"},
    )
    assert response.status_code == 400


async def test_reset_signs_out_existing_sessions(
    client: AsyncClient, admin
) -> None:
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": "admin@test.com", "password": "password123"},
    )
    old_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    body = await _request_reset(client, "admin@test.com")
    await client.post(
        "/api/v1/auth/reset-password",
        json={"token": body["reset_token"], "new_password": "brand-new-pass-1"},
    )

    assert (await client.get("/api/v1/auth/me", headers=old_headers)).status_code == 401


async def test_directly_disabled_account_keeps_its_state(
    client: AsyncClient, admin, admin_headers
) -> None:
    created = await client.post(
        "/api/v1/users",
        headers=admin_headers,
        json={
            "email": "disabled@test.com",
            "full_name": "Disabled User",
            "password": "password123",
            "role": "receptionist",
        },
    )
    await client.patch(
        f"/api/v1/users/{created.json()['id']}",
        headers=admin_headers,
        json={"is_active": False},
    )

    body = await _request_reset(client, "disabled@test.com")
    assert body["reset_token"] is None
