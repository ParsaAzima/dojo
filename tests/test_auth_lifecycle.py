from httpx import AsyncClient

from app.models.enums import TokenPurpose
from app.services.accounts import issue_token


async def _staff(client: AsyncClient, headers: dict, email: str) -> dict:
    response = await client.post(
        "/api/v1/users",
        headers=headers,
        json={
            "email": email,
            "full_name": "Lifecycle User",
            "password": "password123",
            "role": "receptionist",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _member(client: AsyncClient, headers: dict, phone: str, email: str | None) -> dict:
    payload = {"first_name": "Lifecycle", "last_name": "Member", "phone": phone}
    if email:
        payload["email"] = email
    response = await client.post("/api/v1/members", headers=headers, json=payload)
    assert response.status_code == 201, response.text
    return response.json()


async def test_disabled_account_cannot_log_in(client: AsyncClient, admin_headers) -> None:
    user = await _staff(client, admin_headers, "disabled@test.com")
    patched = await client.patch(
        f"/api/v1/users/{user['id']}", headers=admin_headers, json={"is_active": False}
    )
    assert patched.status_code == 200

    login = await client.post(
        "/api/v1/auth/login",
        json={"email": "disabled@test.com", "password": "password123"},
    )
    assert login.status_code == 403
    assert "disabled" in login.json()["detail"].lower()


async def test_refresh_rotation_and_reuse_detection(client: AsyncClient, admin) -> None:
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": "admin@test.com", "password": "password123"},
    )
    assert login.status_code == 200
    first = login.json()

    refreshed = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": first["refresh_token"]}
    )
    assert refreshed.status_code == 200, refreshed.text
    second = refreshed.json()
    assert second["refresh_token"] != first["refresh_token"]

    reused = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": first["refresh_token"]}
    )
    assert reused.status_code == 401
    assert "already been used" in reused.json()["detail"]

    # Reuse revokes the whole token family, including the newest refresh token.
    family = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": second["refresh_token"]}
    )
    assert family.status_code == 401

    garbage = await client.post("/api/v1/auth/refresh", json={"refresh_token": "x" * 32})
    assert garbage.status_code == 401


async def test_logout_and_change_password_revoke_sessions(
    client: AsyncClient, admin_headers, admin
) -> None:
    wrong = await client.post(
        "/api/v1/auth/change-password",
        headers=admin_headers,
        json={"current_password": "wrong-pass", "new_password": "brand-new-pass"},
    )
    assert wrong.status_code == 400

    same = await client.post(
        "/api/v1/auth/change-password",
        headers=admin_headers,
        json={"current_password": "password123", "new_password": "password123"},
    )
    assert same.status_code == 422

    changed = await client.post(
        "/api/v1/auth/change-password",
        headers=admin_headers,
        json={"current_password": "password123", "new_password": "brand-new-pass"},
    )
    assert changed.status_code == 200

    stale = await client.get("/api/v1/auth/me", headers=admin_headers)
    assert stale.status_code == 401

    login = await client.post(
        "/api/v1/auth/login",
        json={"email": "admin@test.com", "password": "brand-new-pass"},
    )
    assert login.status_code == 200
    fresh_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    logged_out = await client.post("/api/v1/auth/logout", headers=fresh_headers)
    assert logged_out.status_code == 200
    assert (await client.get("/api/v1/auth/me", headers=fresh_headers)).status_code == 401


async def test_password_reset_flow(client: AsyncClient, admin) -> None:
    unknown = await client.post("/api/v1/auth/forgot-password", json={"email": "nobody@test.com"})
    assert unknown.status_code == 202
    assert unknown.json()["reset_token"] is None

    asked = await client.post("/api/v1/auth/forgot-password", json={"email": "admin@test.com"})
    assert asked.status_code == 202
    token = asked.json()["reset_token"]
    assert token
    assert asked.json()["expires_at"]

    rejected = await client.post(
        "/api/v1/auth/reset-password",
        json={"token": "z" * 30, "new_password": "reset-pass-123"},
    )
    assert rejected.status_code == 400

    reset = await client.post(
        "/api/v1/auth/reset-password",
        json={"token": token, "new_password": "reset-pass-123"},
    )
    assert reset.status_code == 200

    reused = await client.post(
        "/api/v1/auth/reset-password",
        json={"token": token, "new_password": "reset-pass-456"},
    )
    assert reused.status_code == 400

    login = await client.post(
        "/api/v1/auth/login",
        json={"email": "admin@test.com", "password": "reset-pass-123"},
    )
    assert login.status_code == 200


async def test_invitation_flow(client: AsyncClient, admin_headers, session_factory) -> None:
    no_email = await _member(client, admin_headers, "09127000001", None)
    missing = await client.post(f"/api/v1/members/{no_email['id']}/invite", headers=admin_headers)
    assert missing.status_code == 400

    duplicate_email = await _member(client, admin_headers, "09127000002", "admin@test.com")
    conflict = await client.post(
        f"/api/v1/members/{duplicate_email['id']}/invite", headers=admin_headers
    )
    assert conflict.status_code == 409

    member = await _member(client, admin_headers, "09127000003", "lifecycle@example.com")
    first = await client.post(f"/api/v1/members/{member['id']}/invite", headers=admin_headers)
    assert first.status_code == 201
    again = await client.post(f"/api/v1/members/{member['id']}/invite", headers=admin_headers)
    assert again.status_code == 201

    invalid = await client.post(
        "/api/v1/auth/accept-invite",
        json={"token": "q" * 30, "password": "member-pass-123"},
    )
    assert invalid.status_code == 400

    # A newer invite supersedes the previous link.
    stale_link = await client.post(
        "/api/v1/auth/accept-invite",
        json={"token": first.json()["token"], "password": "member-pass-123"},
    )
    assert stale_link.status_code == 400

    accepted = await client.post(
        "/api/v1/auth/accept-invite",
        json={"token": again.json()["token"], "password": "member-pass-123"},
    )
    assert accepted.status_code == 200, accepted.text

    # Re-inviting an active member is blocked by the account service.
    active = await client.post(f"/api/v1/members/{member['id']}/invite", headers=admin_headers)
    assert active.status_code == 409

    # A second invite token (created directly) is rejected for an active account.
    member_user = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {accepted.json()['access_token']}"},
    )
    assert member_user.status_code == 200
    async with session_factory() as session:
        from app.models.user import User

        user = await session.get(User, member_user.json()["id"])
        token, _ = await issue_token(session, user, TokenPurpose.INVITE, 1)
    already_active = await client.post(
        "/api/v1/auth/accept-invite",
        json={"token": token, "password": "member-pass-999"},
    )
    assert already_active.status_code == 409

    # Invite tokens only work for member accounts.
    staff = await _staff(client, admin_headers, "invite-staff@test.com")
    async with session_factory() as session:
        from app.models.user import User

        staff_user = await session.get(User, staff["id"])
        staff_token, _ = await issue_token(session, staff_user, TokenPurpose.INVITE, 1)
    wrong_role = await client.post(
        "/api/v1/auth/accept-invite",
        json={"token": staff_token, "password": "member-pass-123"},
    )
    assert wrong_role.status_code == 400

    inactive_member = await _member(client, admin_headers, "09127000004", "inactive@example.com")
    await client.delete(f"/api/v1/members/{inactive_member['id']}", headers=admin_headers)
    blocked = await client.post(
        f"/api/v1/members/{inactive_member['id']}/invite", headers=admin_headers
    )
    assert blocked.status_code == 400
