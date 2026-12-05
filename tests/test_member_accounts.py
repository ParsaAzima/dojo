from httpx import AsyncClient

from app.models.enums import Role


async def _member(client: AsyncClient, headers: dict, *, email: str | None) -> dict:
    payload = {
        "first_name": "Invited",
        "last_name": "Member",
        "phone": "09123334444",
    }
    if email is not None:
        payload["email"] = email
    response = await client.post("/api/v1/members", headers=headers, json=payload)
    assert response.status_code == 201, response.text
    return response.json()


async def _invite(client: AsyncClient, headers: dict, member_id: int) -> dict:
    return await client.post(f"/api/v1/members/{member_id}/invite", headers=headers)


async def test_invite_and_accept_flow(client: AsyncClient, admin_headers) -> None:
    member = await _member(client, admin_headers, email="invitee@example.com")

    invited = await _invite(client, admin_headers, member["id"])
    assert invited.status_code == 201, invited.text
    token = invited.json()["token"]

    # The account exists but cannot log in before acceptance.
    before = await client.post(
        "/api/v1/auth/login",
        json={"email": "invitee@example.com", "password": "whatever123"},
    )
    assert before.status_code == 401

    accepted = await client.post(
        "/api/v1/auth/accept-invite",
        json={"token": token, "password": "member-pass-123"},
    )
    assert accepted.status_code == 200, accepted.text
    access = accepted.json()["access_token"]

    me = await client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {access}"}
    )
    assert me.status_code == 200
    assert me.json()["role"] == "member"
    assert me.json()["member_id"] == member["id"]

    # The new password works and the invite is single-use.
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": "invitee@example.com", "password": "member-pass-123"},
    )
    assert login.status_code == 200

    reused = await client.post(
        "/api/v1/auth/accept-invite",
        json={"token": token, "password": "member-pass-456"},
    )
    assert reused.status_code == 400


async def test_invite_requires_email(client: AsyncClient, admin_headers) -> None:
    member = await _member(client, admin_headers, email=None)
    response = await _invite(client, admin_headers, member["id"])
    assert response.status_code == 400
    assert "email" in response.json()["detail"].lower()


async def test_inactive_member_cannot_be_invited(
    client: AsyncClient, admin_headers
) -> None:
    member = await _member(client, admin_headers, email="inactive@example.com")
    await client.delete(f"/api/v1/members/{member['id']}", headers=admin_headers)

    response = await _invite(client, admin_headers, member["id"])
    assert response.status_code == 400


async def test_reinvite_supersedes_the_previous_token(
    client: AsyncClient, admin_headers
) -> None:
    member = await _member(client, admin_headers, email="reinvite@example.com")

    first = (await _invite(client, admin_headers, member["id"])).json()["token"]
    second = (await _invite(client, admin_headers, member["id"])).json()["token"]
    assert first != second

    stale = await client.post(
        "/api/v1/auth/accept-invite",
        json={"token": first, "password": "member-pass-123"},
    )
    assert stale.status_code == 400

    fresh = await client.post(
        "/api/v1/auth/accept-invite",
        json={"token": second, "password": "member-pass-123"},
    )
    assert fresh.status_code == 200

    again = await _invite(client, admin_headers, member["id"])
    assert again.status_code == 409


async def test_invite_conflicts_with_staff_email(
    client: AsyncClient, admin_headers
) -> None:
    member = await _member(client, admin_headers, email="admin@test.com")
    response = await _invite(client, admin_headers, member["id"])
    assert response.status_code == 409


async def test_only_front_desk_can_invite(
    client: AsyncClient, admin_headers, make_staff
) -> None:
    member = await _member(client, admin_headers, email="guarded@example.com")
    trainer = await make_staff(Role.TRAINER)

    response = await _invite(client, trainer, member["id"])
    assert response.status_code == 403


async def test_member_role_cannot_be_created_as_staff(
    client: AsyncClient, admin_headers
) -> None:
    response = await client.post(
        "/api/v1/users",
        headers=admin_headers,
        json={
            "email": "sneaky@test.com",
            "full_name": "Sneaky Account",
            "password": "password123",
            "role": "member",
        },
    )
    assert response.status_code == 400
