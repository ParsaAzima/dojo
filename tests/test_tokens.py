from httpx import AsyncClient


async def _login(client: AsyncClient, admin) -> dict:
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": "admin@test.com", "password": "password123"},
    )
    assert response.status_code == 200, response.text
    return response.json()


async def test_login_returns_access_and_refresh_tokens(client: AsyncClient, admin) -> None:
    tokens = await _login(client, admin)
    assert tokens["access_token"]
    assert tokens["refresh_token"]
    assert tokens["expires_in"] == 30 * 60
    assert tokens["refresh_expires_in"] == 14 * 24 * 60 * 60


async def test_refresh_rotates_the_token(client: AsyncClient, admin) -> None:
    tokens = await _login(client, admin)
    old_refresh = tokens["refresh_token"]

    refreshed = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": old_refresh}
    )
    assert refreshed.status_code == 200
    pair = refreshed.json()
    assert pair["refresh_token"] != old_refresh

    me = await client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {pair['access_token']}"}
    )
    assert me.status_code == 200


async def test_reusing_a_rotated_refresh_token_revokes_the_family(
    client: AsyncClient, admin
) -> None:
    tokens = await _login(client, admin)
    old_refresh = tokens["refresh_token"]

    rotated = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": old_refresh}
    )
    assert rotated.status_code == 200
    new_refresh = rotated.json()["refresh_token"]

    reuse = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": old_refresh}
    )
    assert reuse.status_code == 401
    assert "already been used" in reuse.json()["detail"]

    # The reused token's family is revoked, so the rotated token cannot be used.
    after_reuse = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": new_refresh}
    )
    assert after_reuse.status_code == 401


async def test_refresh_rejects_invalid_and_wrong_type_tokens(
    client: AsyncClient, admin
) -> None:
    invalid = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": "not-a-real-token"}
    )
    assert invalid.status_code == 401

    tokens = await _login(client, admin)
    access_as_refresh = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["access_token"]}
    )
    assert access_as_refresh.status_code == 401


async def test_refresh_rejected_for_deactivated_user(
    client: AsyncClient, admin_headers
) -> None:
    created = await client.post(
        "/api/v1/users",
        headers=admin_headers,
        json={
            "email": "refresh-user@test.com",
            "full_name": "Refresh User",
            "password": "password123",
            "role": "receptionist",
        },
    )
    tokens = await client.post(
        "/api/v1/auth/login",
        json={"email": "refresh-user@test.com", "password": "password123"},
    )
    assert tokens.status_code == 200

    await client.patch(
        f"/api/v1/users/{created.json()['id']}",
        headers=admin_headers,
        json={"is_active": False},
    )

    refreshed = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": tokens.json()["refresh_token"]},
    )
    assert refreshed.status_code == 401


async def test_logout_invalidates_all_tokens(client: AsyncClient, admin) -> None:
    tokens = await _login(client, admin)
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}

    assert (await client.get("/api/v1/auth/me", headers=headers)).status_code == 200

    logout = await client.post("/api/v1/auth/logout", headers=headers)
    assert logout.status_code == 200

    assert (await client.get("/api/v1/auth/me", headers=headers)).status_code == 401

    refreshed = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert refreshed.status_code == 401

    # Logging in again issues tokens with the new token version.
    again = await _login(client, admin)
    new_headers = {"Authorization": f"Bearer {again['access_token']}"}
    assert (await client.get("/api/v1/auth/me", headers=new_headers)).status_code == 200
