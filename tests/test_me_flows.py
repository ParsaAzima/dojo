from datetime import UTC, datetime, timedelta

from httpx import AsyncClient


async def _member_headers(client: AsyncClient, admin_headers, member: dict) -> dict:
    response = await client.post(f"/api/v1/members/{member['id']}/invite", headers=admin_headers)
    assert response.status_code == 201, response.text
    accepted = await client.post(
        "/api/v1/auth/accept-invite",
        json={"token": response.json()["token"], "password": "member-pass-123"},
    )
    assert accepted.status_code == 200, accepted.text
    return {"Authorization": f"Bearer {accepted.json()['access_token']}"}


async def _class(client: AsyncClient, headers: dict, capacity: int = 5) -> dict:
    start = (datetime.now(UTC) + timedelta(days=1)).replace(second=0, microsecond=0)
    response = await client.post(
        "/api/v1/classes",
        headers=headers,
        json={
            "name": "Self Service",
            "starts_at": start.isoformat(),
            "ends_at": (start + timedelta(hours=1)).isoformat(),
            "capacity": capacity,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


async def test_self_service_requires_membership_and_lists_history(
    client: AsyncClient, admin_headers, member: dict, membership: dict
) -> None:
    headers = await _member_headers(client, admin_headers, member)

    profile = await client.get("/api/v1/me/profile", headers=headers)
    assert profile.status_code == 200
    assert profile.json()["id"] == member["id"]

    current = await client.get("/api/v1/me/membership", headers=headers)
    assert current.status_code == 200
    assert current.json()["id"] == membership["id"]

    for path in ("checkins", "payments", "bookings", "notifications", "waitlist"):
        listing = await client.get(f"/api/v1/me/{path}", headers=headers)
        assert listing.status_code == 200, path
        assert listing.json()["total"] == 0

    no_family = await client.get("/api/v1/me/family", headers=headers)
    assert no_family.status_code == 404

    session = await _class(client, admin_headers)
    booked = await client.post(
        "/api/v1/me/bookings", headers=headers, json={"session_id": session["id"]}
    )
    assert booked.status_code == 201, booked.text

    mine = await client.get("/api/v1/me/bookings", headers=headers)
    assert mine.json()["total"] == 1

    cancelled = await client.post(
        f"/api/v1/me/bookings/{booked.json()['id']}/cancel", headers=headers
    )
    assert cancelled.status_code == 200
    again = await client.post(f"/api/v1/me/bookings/{booked.json()['id']}/cancel", headers=headers)
    assert again.status_code == 400

    missing = await client.post("/api/v1/me/bookings/9999/cancel", headers=headers)
    assert missing.status_code == 404

    missing_session = await client.post(
        "/api/v1/me/bookings", headers=headers, json={"session_id": 9999}
    )
    assert missing_session.status_code == 404


async def test_self_service_without_membership_is_blocked(
    client: AsyncClient, admin_headers, member: dict
) -> None:
    headers = await _member_headers(client, admin_headers, member)

    assert (await client.get("/api/v1/me/membership", headers=headers)).status_code == 404

    session = await _class(client, admin_headers)
    blocked = await client.post(
        "/api/v1/me/bookings", headers=headers, json={"session_id": session["id"]}
    )
    assert blocked.status_code == 403

    waitlisted = await client.post(
        "/api/v1/me/waitlist", headers=headers, json={"session_id": session["id"]}
    )
    assert waitlisted.status_code == 403


async def test_waitlist_and_receipts(
    client: AsyncClient, admin_headers, member: dict, membership: dict
) -> None:
    headers = await _member_headers(client, admin_headers, member)
    holder = await client.post(
        "/api/v1/members",
        headers=admin_headers,
        json={
            "first_name": "Seat",
            "last_name": "Holder",
            "phone": "09128000001",
        },
    )
    session = await _class(client, admin_headers, capacity=1)
    await client.post(
        f"/api/v1/classes/{session['id']}/bookings",
        headers=admin_headers,
        json={"member_id": holder.json()["id"]},
    )

    joined = await client.post(
        "/api/v1/me/waitlist", headers=headers, json={"session_id": session["id"]}
    )
    assert joined.status_code == 201, joined.text

    left = await client.delete(f"/api/v1/me/waitlist/{joined.json()['id']}", headers=headers)
    assert left.status_code == 200
    again = await client.delete(f"/api/v1/me/waitlist/{joined.json()['id']}", headers=headers)
    assert again.status_code == 400
    missing = await client.delete("/api/v1/me/waitlist/9999", headers=headers)
    assert missing.status_code == 404

    payment = await client.post(
        "/api/v1/payments",
        headers=admin_headers,
        json={"member_id": member["id"], "amount": "20.00", "method": "cash"},
    )
    assert payment.status_code == 201

    receipt = await client.get(
        f"/api/v1/me/payments/{payment.json()['id']}/receipt", headers=headers
    )
    assert receipt.status_code == 200
    assert "Payment receipt" in receipt.text

    pdf = await client.get(
        f"/api/v1/me/payments/{payment.json()['id']}/receipt.pdf", headers=headers
    )
    assert pdf.status_code == 200
    assert pdf.headers["content-type"] == "application/pdf"

    foreign = await client.get("/api/v1/me/payments/9999/receipt", headers=headers)
    assert foreign.status_code == 404
    foreign_pdf = await client.get("/api/v1/me/payments/9999/receipt.pdf", headers=headers)
    assert foreign_pdf.status_code == 404

    checked_in = await client.post(
        "/api/v1/checkins",
        headers=admin_headers,
        json={"member_id": member["id"]},
    )
    assert checked_in.status_code == 201
    visits = await client.get("/api/v1/me/checkins", headers=headers)
    assert visits.json()["total"] == 1
    inbox = await client.get("/api/v1/me/notifications", headers=headers)
    assert inbox.json()["total"] >= 1
