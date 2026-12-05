from httpx import AsyncClient


async def _login(client: AsyncClient, password: str) -> dict:
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": "admin@test.com", "password": password},
    )
    return response


async def test_change_password_signs_out_every_session(
    client: AsyncClient, admin
) -> None:
    tokens = (await _login(client, "password123")).json()
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}

    wrong = await client.post(
        "/api/v1/auth/change-password",
        headers=headers,
        json={
            "current_password": "not-my-password",
            "new_password": "new-password-123",
        },
    )
    assert wrong.status_code == 400

    changed = await client.post(
        "/api/v1/auth/change-password",
        headers=headers,
        json={
            "current_password": "password123",
            "new_password": "new-password-123",
        },
    )
    assert changed.status_code == 200

    assert (await client.get("/api/v1/auth/me", headers=headers)).status_code == 401

    refreshed = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert refreshed.status_code == 401

    assert (await _login(client, "password123")).status_code == 401

    relogin = await _login(client, "new-password-123")
    assert relogin.status_code == 200
    new_headers = {"Authorization": f"Bearer {relogin.json()['access_token']}"}
    assert (await client.get("/api/v1/auth/me", headers=new_headers)).status_code == 200


async def test_new_password_must_differ(client: AsyncClient, admin_headers) -> None:
    response = await client.post(
        "/api/v1/auth/change-password",
        headers=admin_headers,
        json={"current_password": "password123", "new_password": "password123"},
    )
    assert response.status_code == 422


async def test_new_password_length_is_enforced(client: AsyncClient, admin_headers) -> None:
    response = await client.post(
        "/api/v1/auth/change-password",
        headers=admin_headers,
        json={"current_password": "password123", "new_password": "short"},
    )
    assert response.status_code == 422
