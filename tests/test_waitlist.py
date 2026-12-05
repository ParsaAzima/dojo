from datetime import UTC, datetime, timedelta

from httpx import AsyncClient


def _future(hours: int = 24) -> datetime:
    return (datetime.now(UTC) + timedelta(hours=hours)).replace(second=0, microsecond=0)


async def _class(client: AsyncClient, headers: dict, capacity: int = 1) -> dict:
    start = _future()
    response = await client.post(
        "/api/v1/classes",
        headers=headers,
        json={
            "name": "Muay Thai",
            "starts_at": start.isoformat(),
            "ends_at": (start + timedelta(hours=1)).isoformat(),
            "capacity": capacity,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _member(client: AsyncClient, headers: dict, phone: str) -> dict:
    response = await client.post(
        "/api/v1/members",
        headers=headers,
        json={"first_name": "Waiting", "last_name": "Member", "phone": phone},
    )
    assert response.status_code == 201, response.text
    return response.json()


async def test_waitlist_only_when_the_class_is_full(
    client: AsyncClient, admin_headers, member: dict
) -> None:
    session = await _class(client, admin_headers, capacity=2)
    second = await _member(client, admin_headers, "09120000101")

    open_seat = await client.post(
        f"/api/v1/classes/{session['id']}/waitlist",
        headers=admin_headers,
        json={"member_id": member["id"]},
    )
    assert open_seat.status_code == 409
    assert "free seats" in open_seat.json()["detail"].lower()

    for person in (member, second):
        booked = await client.post(
            f"/api/v1/classes/{session['id']}/bookings",
            headers=admin_headers,
            json={"member_id": person["id"]},
        )
        assert booked.status_code == 201

    third = await _member(client, admin_headers, "09120000102")
    joined = await client.post(
        f"/api/v1/classes/{session['id']}/waitlist",
        headers=admin_headers,
        json={"member_id": third["id"]},
    )
    assert joined.status_code == 201, joined.text
    assert joined.json()["status"] == "waiting"
    assert joined.json()["member"]["id"] == third["id"]

    duplicate = await client.post(
        f"/api/v1/classes/{session['id']}/waitlist",
        headers=admin_headers,
        json={"member_id": third["id"]},
    )
    assert duplicate.status_code == 409

    listed = await client.get(
        f"/api/v1/classes/{session['id']}/waitlist", headers=admin_headers
    )
    assert [item["id"] for item in listed.json()] == [joined.json()["id"]]


async def test_cancelling_a_booking_promotes_the_waitlist(
    client: AsyncClient, admin_headers, member: dict
) -> None:
    session = await _class(client, admin_headers, capacity=1)
    second = await _member(client, admin_headers, "09120000103")

    booked = await client.post(
        f"/api/v1/classes/{session['id']}/bookings",
        headers=admin_headers,
        json={"member_id": member["id"]},
    )
    joined = await client.post(
        f"/api/v1/classes/{session['id']}/waitlist",
        headers=admin_headers,
        json={"member_id": second["id"]},
    )
    assert joined.status_code == 201

    cancelled = await client.post(
        f"/api/v1/bookings/{booked.json()['id']}/cancel", headers=admin_headers
    )
    assert cancelled.status_code == 200

    entries = await client.get(
        f"/api/v1/classes/{session['id']}/waitlist", headers=admin_headers
    )
    entry = entries.json()[0]
    assert entry["status"] == "promoted"
    assert entry["promoted_at"] is not None

    detail = await client.get(f"/api/v1/classes/{session['id']}", headers=admin_headers)
    assert detail.json()["booked_count"] == 1
    assert detail.json()["available_spots"] == 0

    bookings = await client.get(
        f"/api/v1/bookings?session_id={session['id']}&status=booked",
        headers=admin_headers,
    )
    assert [item["member_id"] for item in bookings.json()["items"]] == [second["id"]]


async def test_capacity_increase_promotes_the_waitlist(
    client: AsyncClient, admin_headers, member: dict
) -> None:
    session = await _class(client, admin_headers, capacity=1)
    second = await _member(client, admin_headers, "09120000104")

    await client.post(
        f"/api/v1/classes/{session['id']}/bookings",
        headers=admin_headers,
        json={"member_id": member["id"]},
    )
    joined = await client.post(
        f"/api/v1/classes/{session['id']}/waitlist",
        headers=admin_headers,
        json={"member_id": second["id"]},
    )
    assert joined.status_code == 201

    grown = await client.patch(
        f"/api/v1/classes/{session['id']}", headers=admin_headers, json={"capacity": 2}
    )
    assert grown.status_code == 200
    assert grown.json()["booked_count"] == 2

    entries = await client.get(
        f"/api/v1/classes/{session['id']}/waitlist", headers=admin_headers
    )
    assert entries.json()[0]["status"] == "promoted"


async def test_cancelled_class_drops_the_waitlist(
    client: AsyncClient, admin_headers, member: dict
) -> None:
    session = await _class(client, admin_headers, capacity=1)
    second = await _member(client, admin_headers, "09120000105")

    await client.post(
        f"/api/v1/classes/{session['id']}/bookings",
        headers=admin_headers,
        json={"member_id": member["id"]},
    )
    joined = await client.post(
        f"/api/v1/classes/{session['id']}/waitlist",
        headers=admin_headers,
        json={"member_id": second["id"]},
    )
    assert joined.status_code == 201

    await client.delete(f"/api/v1/classes/{session['id']}", headers=admin_headers)

    entries = await client.get(
        f"/api/v1/classes/{session['id']}/waitlist", headers=admin_headers
    )
    assert entries.json()[0]["status"] == "cancelled"


async def test_member_self_service_waitlist(
    client: AsyncClient, admin_headers, plan: dict
) -> None:
    holder = await client.post(
        "/api/v1/members",
        headers=admin_headers,
        json={
            "first_name": "Seat",
            "last_name": "Holder",
            "phone": "09120000106",
        },
    )
    assert holder.status_code == 201

    created = await client.post(
        "/api/v1/members",
        headers=admin_headers,
        json={
            "first_name": "Queue",
            "last_name": "Member",
            "phone": "09120000107",
            "email": "queue@example.com",
        },
    )
    waiting_member = created.json()
    await client.post(
        "/api/v1/memberships",
        headers=admin_headers,
        json={"member_id": waiting_member["id"], "plan_id": plan["id"]},
    )

    invited = await client.post(
        f"/api/v1/members/{waiting_member['id']}/invite", headers=admin_headers
    )
    accepted = await client.post(
        "/api/v1/auth/accept-invite",
        json={"token": invited.json()["token"], "password": "member-pass-123"},
    )
    member_headers = {"Authorization": f"Bearer {accepted.json()['access_token']}"}

    session = await _class(client, admin_headers, capacity=1)
    await client.post(
        f"/api/v1/classes/{session['id']}/bookings",
        headers=admin_headers,
        json={"member_id": holder.json()["id"]},
    )

    joined = await client.post(
        "/api/v1/me/waitlist",
        headers=member_headers,
        json={"session_id": session["id"]},
    )
    assert joined.status_code == 201, joined.text

    mine = await client.get("/api/v1/me/waitlist", headers=member_headers)
    assert mine.json()["total"] == 1

    left = await client.delete(
        f"/api/v1/me/waitlist/{joined.json()['id']}", headers=member_headers
    )
    assert left.status_code == 200
    assert left.json()["status"] == "cancelled"


async def test_waitlist_conflicts_with_existing_booking(
    client: AsyncClient, admin_headers, member: dict
) -> None:
    session = await _class(client, admin_headers, capacity=1)
    await client.post(
        f"/api/v1/classes/{session['id']}/bookings",
        headers=admin_headers,
        json={"member_id": member["id"]},
    )
    response = await client.post(
        f"/api/v1/classes/{session['id']}/waitlist",
        headers=admin_headers,
        json={"member_id": member["id"]},
    )
    assert response.status_code == 409
