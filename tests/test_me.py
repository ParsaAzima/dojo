from httpx import AsyncClient


async def _member_with_account(
    client: AsyncClient,
    admin_headers: dict,
    *,
    email: str = "selfservice@example.com",
    phone: str = "09124445555",
) -> dict:
    """Create a member, invite them and accept the invitation."""
    created = await client.post(
        "/api/v1/members",
        headers=admin_headers,
        json={
            "first_name": "Self",
            "last_name": "Service",
            "phone": phone,
            "email": email,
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


async def _future_class(client: AsyncClient, headers: dict, *, capacity: int = 5) -> dict:
    from datetime import UTC, datetime, timedelta

    start = (datetime.now(UTC) + timedelta(days=1)).replace(second=0, microsecond=0)
    response = await client.post(
        "/api/v1/classes",
        headers=headers,
        json={
            "name": "Member Booking",
            "starts_at": start.isoformat(),
            "ends_at": (start + timedelta(hours=1)).isoformat(),
            "capacity": capacity,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


async def test_member_can_book_and_cancel_a_class(
    client: AsyncClient, admin_headers, plan: dict
) -> None:
    account = await _member_with_account(client, admin_headers)
    member, headers = account["member"], account["headers"]
    await client.post(
        "/api/v1/memberships",
        headers=admin_headers,
        json={"member_id": member["id"], "plan_id": plan["id"]},
    )
    session = await _future_class(client, admin_headers)

    booked = await client.post(
        "/api/v1/me/bookings", headers=headers, json={"session_id": session["id"]}
    )
    assert booked.status_code == 201, booked.text
    assert booked.json()["member_id"] == member["id"]
    assert booked.json()["status"] == "booked"

    duplicate = await client.post(
        "/api/v1/me/bookings", headers=headers, json={"session_id": session["id"]}
    )
    assert duplicate.status_code == 409

    cancelled = await client.post(
        f"/api/v1/me/bookings/{booked.json()['id']}/cancel", headers=headers
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"

    again = await client.post(
        f"/api/v1/me/bookings/{booked.json()['id']}/cancel", headers=headers
    )
    assert again.status_code == 400

    listing = await client.get("/api/v1/me/bookings", headers=headers)
    assert listing.json()["total"] == 1


async def test_booking_requires_an_active_membership(
    client: AsyncClient, admin_headers
) -> None:
    account = await _member_with_account(client, admin_headers)
    session = await _future_class(client, admin_headers)

    response = await client.post(
        "/api/v1/me/bookings",
        headers=account["headers"],
        json={"session_id": session["id"]},
    )
    assert response.status_code == 403
    assert "membership" in response.json()["detail"].lower()


async def test_cannot_book_a_full_class(
    client: AsyncClient, admin_headers, plan: dict
) -> None:
    first = await _member_with_account(client, admin_headers)
    second = await _member_with_account(
        client, admin_headers, email="second@example.com", phone="09125556666"
    )
    for account in (first, second):
        await client.post(
            "/api/v1/memberships",
            headers=admin_headers,
            json={"member_id": account["member"]["id"], "plan_id": plan["id"]},
        )

    session = await _future_class(client, admin_headers, capacity=1)
    await client.post(
        f"/api/v1/classes/{session['id']}/bookings",
        headers=admin_headers,
        json={"member_id": first["member"]["id"]},
    )

    response = await client.post(
        "/api/v1/me/bookings",
        headers=second["headers"],
        json={"session_id": session["id"]},
    )
    assert response.status_code == 409
    assert "full" in response.json()["detail"].lower()


async def test_cannot_cancel_someone_elses_booking(
    client: AsyncClient, admin_headers, plan: dict
) -> None:
    owner = await _member_with_account(client, admin_headers)
    other = await _member_with_account(
        client, admin_headers, email="other@example.com", phone="09126667777"
    )
    for account in (owner, other):
        await client.post(
            "/api/v1/memberships",
            headers=admin_headers,
            json={"member_id": account["member"]["id"], "plan_id": plan["id"]},
        )

    session = await _future_class(client, admin_headers)
    booking = await client.post(
        "/api/v1/me/bookings",
        headers=owner["headers"],
        json={"session_id": session["id"]},
    )

    response = await client.post(
        f"/api/v1/me/bookings/{booking.json()['id']}/cancel",
        headers=other["headers"],
    )
    assert response.status_code == 404


async def test_member_can_download_own_receipt(
    client: AsyncClient, admin_headers, plan: dict
) -> None:
    account = await _member_with_account(client, admin_headers)
    member = account["member"]

    payment = await client.post(
        "/api/v1/payments",
        headers=admin_headers,
        json={
            "member_id": member["id"],
            "amount": "50.00",
            "method": "cash",
            "status": "paid",
        },
    )
    payment_id = payment.json()["id"]

    receipt = await client.get(
        f"/api/v1/me/payments/{payment_id}/receipt", headers=account["headers"]
    )
    assert receipt.status_code == 200
    assert receipt.headers["content-type"].startswith("text/plain")
    assert f"receipt-{payment_id}.txt" in receipt.headers["content-disposition"]
    assert "50.00" in receipt.text
    assert "Self Service" in receipt.text

    other = await _member_with_account(
        client, admin_headers, email="receipt-other@example.com", phone="09127778888"
    )
    denied = await client.get(
        f"/api/v1/me/payments/{payment_id}/receipt", headers=other["headers"]
    )
    assert denied.status_code == 404
