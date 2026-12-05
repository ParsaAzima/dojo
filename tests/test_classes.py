from datetime import UTC, datetime, timedelta

from httpx import AsyncClient


def _future(hours: int = 24) -> datetime:
    return (datetime.now(UTC) + timedelta(hours=hours)).replace(second=0, microsecond=0)


async def _create_class(
    client: AsyncClient,
    headers: dict,
    *,
    capacity: int = 10,
    starts_at: datetime | None = None,
    name: str = "BJJ Fundamentals",
) -> dict:
    start = starts_at or _future()
    response = await client.post(
        "/api/v1/classes",
        headers=headers,
        json={
            "name": name,
            "starts_at": start.isoformat(),
            "ends_at": (start + timedelta(hours=1)).isoformat(),
            "capacity": capacity,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _create_member(client: AsyncClient, headers: dict, phone: str) -> dict:
    response = await client.post(
        "/api/v1/members",
        headers=headers,
        json={"first_name": "Second", "last_name": "Member", "phone": phone},
    )
    assert response.status_code == 201, response.text
    return response.json()


async def test_create_class_and_validation(client: AsyncClient, admin_headers) -> None:
    session = await _create_class(client, admin_headers, capacity=5)
    assert session["capacity"] == 5
    assert session["booked_count"] == 0
    assert session["available_spots"] == 5

    invalid = await client.post(
        "/api/v1/classes",
        headers=admin_headers,
        json={
            "name": "Broken",
            "starts_at": _future().isoformat(),
            "ends_at": _future(hours=1).isoformat(),
            "capacity": 5,
        },
    )
    assert invalid.status_code == 422


async def test_booking_flow(client: AsyncClient, admin_headers, member: dict) -> None:
    session = await _create_class(client, admin_headers)

    booked = await client.post(
        f"/api/v1/classes/{session['id']}/bookings",
        headers=admin_headers,
        json={"member_id": member["id"]},
    )
    assert booked.status_code == 201
    booking = booked.json()
    assert booking["status"] == "booked"
    assert booking["member"]["full_name"] == "Test Member"

    duplicate = await client.post(
        f"/api/v1/classes/{session['id']}/bookings",
        headers=admin_headers,
        json={"member_id": member["id"]},
    )
    assert duplicate.status_code == 409

    detail = await client.get(f"/api/v1/classes/{session['id']}", headers=admin_headers)
    assert detail.json()["booked_count"] == 1
    assert detail.json()["available_spots"] == 9

    attended = await client.post(f"/api/v1/bookings/{booking['id']}/attend", headers=admin_headers)
    assert attended.status_code == 200
    assert attended.json()["status"] == "attended"

    cannot_cancel = await client.post(
        f"/api/v1/bookings/{booking['id']}/cancel", headers=admin_headers
    )
    assert cannot_cancel.status_code == 400


async def test_capacity_and_rebooking(client: AsyncClient, admin_headers, member: dict) -> None:
    session = await _create_class(client, admin_headers, capacity=1)
    second = await _create_member(client, admin_headers, "09120000002")

    first_booking = await client.post(
        f"/api/v1/classes/{session['id']}/bookings",
        headers=admin_headers,
        json={"member_id": member["id"]},
    )
    full = await client.post(
        f"/api/v1/classes/{session['id']}/bookings",
        headers=admin_headers,
        json={"member_id": second["id"]},
    )
    assert full.status_code == 409
    assert "full" in full.json()["detail"].lower()

    cancelled = await client.post(
        f"/api/v1/bookings/{first_booking.json()['id']}/cancel", headers=admin_headers
    )
    assert cancelled.status_code == 200

    rebooked = await client.post(
        f"/api/v1/classes/{session['id']}/bookings",
        headers=admin_headers,
        json={"member_id": member["id"]},
    )
    assert rebooked.status_code == 201
    assert rebooked.json()["id"] == first_booking.json()["id"]


async def test_class_cancellation_releases_bookings(
    client: AsyncClient, admin_headers, member: dict
) -> None:
    session = await _create_class(client, admin_headers)
    await client.post(
        f"/api/v1/classes/{session['id']}/bookings",
        headers=admin_headers,
        json={"member_id": member["id"]},
    )

    cancelled = await client.delete(f"/api/v1/classes/{session['id']}", headers=admin_headers)
    assert cancelled.status_code == 200
    assert cancelled.json()["is_cancelled"] is True

    bookings = await client.get(f"/api/v1/classes/{session['id']}/bookings", headers=admin_headers)
    statuses = {item["status"] for item in bookings.json()["items"]}
    assert statuses == {"cancelled"}

    cannot_book = await client.post(
        f"/api/v1/classes/{session['id']}/bookings",
        headers=admin_headers,
        json={"member_id": member["id"]},
    )
    assert cannot_book.status_code == 400


async def test_cannot_book_started_class(client: AsyncClient, admin_headers, member: dict) -> None:
    session = await _create_class(client, admin_headers, starts_at=_future(hours=-2))
    response = await client.post(
        f"/api/v1/classes/{session['id']}/bookings",
        headers=admin_headers,
        json={"member_id": member["id"]},
    )
    assert response.status_code == 400


async def test_capacity_cannot_drop_below_bookings(
    client: AsyncClient, admin_headers, member: dict
) -> None:
    session = await _create_class(client, admin_headers, capacity=2)
    second = await _create_member(client, admin_headers, "09120000003")
    for person in (member, second):
        booked = await client.post(
            f"/api/v1/classes/{session['id']}/bookings",
            headers=admin_headers,
            json={"member_id": person["id"]},
        )
        assert booked.status_code == 201

    too_small = await client.patch(
        f"/api/v1/classes/{session['id']}", headers=admin_headers, json={"capacity": 1}
    )
    assert too_small.status_code == 400

    allowed = await client.patch(
        f"/api/v1/classes/{session['id']}", headers=admin_headers, json={"capacity": 2}
    )
    assert allowed.status_code == 200


async def test_bookings_listing_filters(client: AsyncClient, admin_headers, member: dict) -> None:
    session = await _create_class(client, admin_headers)
    await client.post(
        f"/api/v1/classes/{session['id']}/bookings",
        headers=admin_headers,
        json={"member_id": member["id"]},
    )

    by_member = await client.get(
        f"/api/v1/bookings?member_id={member['id']}", headers=admin_headers
    )
    assert by_member.json()["total"] == 1

    by_session = await client.get(
        f"/api/v1/bookings?session_id={session['id']}", headers=admin_headers
    )
    assert by_session.json()["total"] == 1

    empty = await client.get("/api/v1/bookings?status=attended", headers=admin_headers)
    assert empty.json()["total"] == 0


async def test_class_bookings_listing_is_paginated(
    client: AsyncClient, admin_headers, member: dict
) -> None:
    now = datetime.now(UTC) + timedelta(days=1)
    session_response = await client.post(
        "/api/v1/classes",
        headers=admin_headers,
        json={
            "name": "Paged class",
            "starts_at": now.isoformat(),
            "ends_at": (now + timedelta(hours=1)).isoformat(),
            "capacity": 5,
        },
    )
    assert session_response.status_code == 201, session_response.text
    session_id = session_response.json()["id"]

    booked = await client.post(
        f"/api/v1/classes/{session_id}/bookings",
        headers=admin_headers,
        json={"member_id": member["id"]},
    )
    assert booked.status_code == 201, booked.text

    page = await client.get(
        f"/api/v1/classes/{session_id}/bookings?limit=1&skip=1",
        headers=admin_headers,
    )
    assert page.status_code == 200
    body = page.json()
    assert (body["total"], body["skip"], body["limit"]) == (1, 1, 1)
    assert body["items"] == []

    waitlist = await client.get(
        f"/api/v1/classes/{session_id}/waitlist?limit=1",
        headers=admin_headers,
    )
    assert waitlist.status_code == 200
    assert waitlist.json()["items"] == []
