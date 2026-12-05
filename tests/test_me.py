from httpx import AsyncClient


async def _member_with_account(client: AsyncClient, admin_headers: dict) -> dict:
    """Create a member, invite them and accept the invitation."""
    created = await client.post(
        "/api/v1/members",
        headers=admin_headers,
        json={
            "first_name": "Self",
            "last_name": "Service",
            "phone": "09124445555",
            "email": "selfservice@example.com",
        },
    )
    assert created.status_code == 201, created.text
    member = created.json()

    invited = await client.post(
        f"/api/v1/members/{member['id']}/invite", headers=admin_headers
    )
    accepted = await client.post(
        "/api/v1/auth/accept-invite",
        json={"token": invited.json()["token"], "password": "member-pass-123"},
    )
    assert accepted.status_code == 200, accepted.text
    headers = {"Authorization": f"Bearer {accepted.json()['access_token']}"}
    return {"member": member, "headers": headers}


async def test_profile_and_membership(
    client: AsyncClient, admin_headers, plan: dict
) -> None:
    account = await _member_with_account(client, admin_headers)
    member, headers = account["member"], account["headers"]

    profile = await client.get("/api/v1/me/profile", headers=headers)
    assert profile.status_code == 200
    assert profile.json()["id"] == member["id"]
    assert profile.json()["full_name"] == "Self Service"

    empty = await client.get("/api/v1/me/membership", headers=headers)
    assert empty.status_code == 404

    await client.post(
        "/api/v1/memberships",
        headers=admin_headers,
        json={"member_id": member["id"], "plan_id": plan["id"]},
    )

    membership = await client.get("/api/v1/me/membership", headers=headers)
    assert membership.status_code == 200
    assert membership.json()["member_id"] == member["id"]
    assert membership.json()["status"] == "active"


async def test_my_history_endpoints(
    client: AsyncClient, admin_headers, plan: dict
) -> None:
    account = await _member_with_account(client, admin_headers)
    member, headers = account["member"], account["headers"]

    membership = await client.post(
        "/api/v1/memberships",
        headers=admin_headers,
        json={"member_id": member["id"], "plan_id": plan["id"]},
    )
    await client.post(
        "/api/v1/payments",
        headers=admin_headers,
        json={
            "member_id": member["id"],
            "membership_id": membership.json()["id"],
            "amount": "50.00",
            "method": "cash",
            "status": "paid",
        },
    )
    await client.post(
        "/api/v1/checkins", headers=admin_headers, json={"member_id": member["id"]}
    )

    checkins = await client.get("/api/v1/me/checkins", headers=headers)
    assert checkins.status_code == 200
    assert checkins.json()["total"] == 1

    payments = await client.get("/api/v1/me/payments", headers=headers)
    assert payments.status_code == 200
    assert payments.json()["total"] == 1
    assert payments.json()["items"][0]["member_id"] == member["id"]

    bookings = await client.get("/api/v1/me/bookings", headers=headers)
    assert bookings.status_code == 200
    assert bookings.json()["total"] == 0


async def test_members_cannot_use_staff_endpoints(
    client: AsyncClient, admin_headers
) -> None:
    account = await _member_with_account(client, admin_headers)
    headers = account["headers"]

    assert (await client.get("/api/v1/members", headers=headers)).status_code == 403
    assert (await client.get("/api/v1/payments", headers=headers)).status_code == 403
    assert (
        await client.get("/api/v1/audit-logs", headers=headers)
    ).status_code == 403
    assert (
        await client.get("/api/v1/dashboard/summary", headers=headers)
    ).status_code == 403
    assert (await client.get("/api/v1/users", headers=headers)).status_code == 403


async def test_staff_cannot_use_member_endpoints(
    client: AsyncClient, admin_headers
) -> None:
    response = await client.get("/api/v1/me/profile", headers=admin_headers)
    assert response.status_code == 403
    assert "member accounts" in response.json()["detail"]
