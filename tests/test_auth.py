from httpx import AsyncClient

from app.models.enums import Role


async def test_root_and_health(client: AsyncClient) -> None:
    root = await client.get("/")
    assert root.status_code == 200
    assert root.json()["name"] == "dojo"

    health = await client.get("/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok"}


async def test_protected_endpoint_requires_token(client: AsyncClient) -> None:
    response = await client.get("/api/v1/members")
    assert response.status_code == 401


async def test_login_and_me(client: AsyncClient, admin) -> None:
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": "admin@test.com", "password": "password123"},
    )
    assert login.status_code == 200
    body = login.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] > 0

    me = await client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"}
    )
    assert me.status_code == 200
    assert me.json()["email"] == "admin@test.com"
    assert me.json()["role"] == "admin"


async def test_login_with_wrong_password(client: AsyncClient, admin) -> None:
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": "admin@test.com", "password": "wrong-password"},
    )
    assert response.status_code == 401


async def test_oauth2_form_login(client: AsyncClient, admin) -> None:
    response = await client.post(
        "/api/v1/auth/token",
        data={"username": "admin@test.com", "password": "password123"},
    )
    assert response.status_code == 200
    assert "access_token" in response.json()


async def test_role_protection(client: AsyncClient, make_staff) -> None:
    receptionist = await make_staff(Role.RECEPTIONIST)

    denied = await client.post(
        "/api/v1/users",
        headers=receptionist,
        json={
            "email": "new-staff@test.com",
            "full_name": "New Staff",
            "password": "password123",
            "role": "trainer",
        },
    )
    assert denied.status_code == 403


async def test_admin_manages_staff_users(client: AsyncClient, admin_headers) -> None:
    created = await client.post(
        "/api/v1/users",
        headers=admin_headers,
        json={
            "email": "coach@test.com",
            "full_name": "Coach Test",
            "password": "password123",
            "role": "trainer",
        },
    )
    assert created.status_code == 201
    user = created.json()
    assert user["role"] == "trainer"

    duplicate = await client.post(
        "/api/v1/users",
        headers=admin_headers,
        json={
            "email": "coach@test.com",
            "full_name": "Coach Again",
            "password": "password123",
        },
    )
    assert duplicate.status_code == 409

    deactivated = await client.patch(
        f"/api/v1/users/{user['id']}", headers=admin_headers, json={"is_active": False}
    )
    assert deactivated.status_code == 200
    assert deactivated.json()["is_active"] is False

    login = await client.post(
        "/api/v1/auth/login",
        json={"email": "coach@test.com", "password": "password123"},
    )
    assert login.status_code == 403

    listing = await client.get("/api/v1/users?search=coach", headers=admin_headers)
    assert listing.status_code == 200
    assert listing.json()["total"] == 1


async def test_admin_cannot_deactivate_self(client: AsyncClient, admin_headers, admin) -> None:
    response = await client.patch(
        f"/api/v1/users/{admin.id}", headers=admin_headers, json={"is_active": False}
    )
    assert response.status_code == 400
