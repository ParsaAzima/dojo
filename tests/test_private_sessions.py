from datetime import UTC, date, datetime, time, timedelta

from httpx import AsyncClient


async def _trainer(client: AsyncClient, headers: dict) -> dict:
    response = await client.post(
        "/api/v1/users",
        headers=headers,
        json={
            "email": f"trainer-{datetime.now(UTC).timestamp()}@test.com",
            "full_name": "Private Trainer",
            "password": "password123",
            "role": "trainer",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _next_weekday(weekday: int) -> date:
    today = datetime.now(UTC).date()
    return today + timedelta(days=(weekday - today.weekday()) % 7 or 7)


async def _availability(client: AsyncClient, headers: dict, trainer_id: int) -> dict:
    response = await client.post(
        f"/api/v1/trainers/{trainer_id}/availability",
        headers=headers,
        json={"weekday": 0, "start_time": "09:00:00", "end_time": "12:00:00"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _slot(day: date, hour: int, minutes: int = 0) -> dict:
    start = datetime.combine(day, time(hour, minutes))
    return {
        "starts_at": start.isoformat(),
        "ends_at": (start + timedelta(hours=1)).isoformat(),
    }


async def test_availability_and_private_session_flow(
    client: AsyncClient, admin_headers, member: dict
) -> None:
    trainer = await _trainer(client, admin_headers)
    slot = await _availability(client, admin_headers, trainer["id"])
    assert slot["trainer_id"] == trainer["id"]

    duplicate = await client.post(
        f"/api/v1/trainers/{trainer['id']}/availability",
        headers=admin_headers,
        json={"weekday": 0, "start_time": "09:00:00", "end_time": "11:00:00"},
    )
    assert duplicate.status_code == 409

    listed = await client.get(
        f"/api/v1/trainers/{trainer['id']}/availability", headers=admin_headers
    )
    assert len(listed.json()) == 1

    monday = _next_weekday(0)
    booked = await client.post(
        "/api/v1/private-sessions",
        headers=admin_headers,
        json={
            "trainer_id": trainer["id"],
            "member_id": member["id"],
            "price": "25.00",
            **_slot(monday, 10),
        },
    )
    assert booked.status_code == 201, booked.text
    body = booked.json()
    assert body["status"] == "scheduled"
    assert body["member"]["id"] == member["id"]
    session_id = body["id"]

    outside = await client.post(
        "/api/v1/private-sessions",
        headers=admin_headers,
        json={
            "trainer_id": trainer["id"],
            "member_id": member["id"],
            **_slot(monday, 13),
        },
    )
    assert outside.status_code == 400
    assert "available hours" in outside.json()["detail"].lower()

    overlap = await client.post(
        "/api/v1/private-sessions",
        headers=admin_headers,
        json={
            "trainer_id": trainer["id"],
            "member_id": member["id"],
            **_slot(monday, 10, 30),
        },
    )
    assert overlap.status_code == 409

    wrong_day = await client.post(
        "/api/v1/private-sessions",
        headers=admin_headers,
        json={
            "trainer_id": trainer["id"],
            "member_id": member["id"],
            **_slot(_next_weekday(1), 10),
        },
    )
    assert wrong_day.status_code == 400

    by_member = await client.get(
        f"/api/v1/private-sessions?member_id={member['id']}&status=scheduled",
        headers=admin_headers,
    )
    assert [item["id"] for item in by_member.json()["items"]] == [session_id]

    cancelled = await client.post(
        f"/api/v1/private-sessions/{session_id}/cancel", headers=admin_headers
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"

    again = await client.post(
        f"/api/v1/private-sessions/{session_id}/cancel", headers=admin_headers
    )
    assert again.status_code == 400

    # The cancelled slot is free again; a new session can complete normally.
    rebooked = await client.post(
        "/api/v1/private-sessions",
        headers=admin_headers,
        json={
            "trainer_id": trainer["id"],
            "member_id": member["id"],
            **_slot(monday, 10),
        },
    )
    assert rebooked.status_code == 201
    completed = await client.post(
        f"/api/v1/private-sessions/{rebooked.json()['id']}/complete",
        headers=admin_headers,
    )
    assert completed.status_code == 200
    assert completed.json()["status"] == "completed"

    removed = await client.delete(
        f"/api/v1/trainers/{trainer['id']}/availability/{slot['id']}",
        headers=admin_headers,
    )
    assert removed.status_code == 200
    assert removed.json()["is_active"] is False


async def test_private_session_validation(
    client: AsyncClient, admin_headers, member: dict, make_staff
) -> None:
    receptionist_headers = await make_staff()
    receptionist = await client.get("/api/v1/auth/me", headers=receptionist_headers)

    not_a_trainer = await client.post(
        f"/api/v1/trainers/{receptionist.json()['id']}/availability",
        headers=admin_headers,
        json={"weekday": 0, "start_time": "09:00:00", "end_time": "10:00:00"},
    )
    assert not_a_trainer.status_code == 400

    missing = await client.post(
        "/api/v1/private-sessions",
        headers=admin_headers,
        json={"trainer_id": 999, "member_id": member["id"], **_slot(_next_weekday(0), 9)},
    )
    assert missing.status_code == 404

    past = await client.post(
        "/api/v1/private-sessions",
        headers=admin_headers,
        json={
            "trainer_id": (await _trainer(client, admin_headers))["id"],
            "member_id": member["id"],
            "starts_at": (datetime.now(UTC) - timedelta(days=1)).isoformat(),
            "ends_at": (datetime.now(UTC) - timedelta(days=1, hours=-1)).isoformat(),
        },
    )
    assert past.status_code == 400
