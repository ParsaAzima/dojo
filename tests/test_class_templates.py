from datetime import date, datetime, time, timedelta

from httpx import AsyncClient


def _next_weekday_start() -> tuple[int, date]:
    """A weekday that is not today, starting today, so sessions are in the future."""
    today = date.today()
    return (today.weekday() + 1) % 7, today


async def _create_template(client: AsyncClient, headers: dict, **overrides) -> dict:
    weekday, starts_on = _next_weekday_start()
    payload = {
        "name": "Kids Karate",
        "weekday": weekday,
        "start_time": "18:00:00",
        "duration_minutes": 60,
        "capacity": 8,
        "starts_on": starts_on.isoformat(),
    }
    payload.update(overrides)
    response = await client.post(
        "/api/v1/class-templates", headers=headers, json=payload
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _sessions(client: AsyncClient, headers: dict, name: str) -> list[dict]:
    response = await client.get("/api/v1/classes?limit=200", headers=headers)
    assert response.status_code == 200, response.text
    return [item for item in response.json()["items"] if item["name"] == name]


async def test_template_creation_generates_weekly_sessions(
    client: AsyncClient, admin_headers
) -> None:
    template = await _create_template(client, admin_headers)
    assert template["is_active"] is True
    assert template["last_generated_on"] is not None

    sessions = await _sessions(client, admin_headers, "Kids Karate")
    assert len(sessions) == 4
    for session in sessions:
        start = datetime.fromisoformat(session["starts_at"])
        end = datetime.fromisoformat(session["ends_at"])
        assert end - start == timedelta(minutes=60)
        assert start.date().weekday() == template["weekday"]
        assert start.time() == time(18, 0)
        assert session["capacity"] == 8


async def test_generate_is_idempotent_and_stops_at_horizon(
    client: AsyncClient, admin_headers
) -> None:
    template = await _create_template(client, admin_headers)

    repeat = await client.post(
        f"/api/v1/class-templates/{template['id']}/generate", headers=admin_headers
    )
    assert repeat.status_code == 200
    assert repeat.json()["created"] == 0

    horizon = date.today() + timedelta(weeks=8)
    extended = await client.post(
        f"/api/v1/class-templates/{template['id']}/generate?until={horizon.isoformat()}",
        headers=admin_headers,
    )
    assert extended.status_code == 200
    assert extended.json()["created"] == 4

    sessions = await _sessions(client, admin_headers, "Kids Karate")
    assert len(sessions) == 8
    assert len({item["starts_at"] for item in sessions}) == 8


async def test_deactivated_template_stops_generating(
    client: AsyncClient, admin_headers
) -> None:
    template = await _create_template(client, admin_headers)
    deactivated = await client.delete(
        f"/api/v1/class-templates/{template['id']}", headers=admin_headers
    )
    assert deactivated.status_code == 200
    assert deactivated.json()["is_active"] is False

    blocked = await client.post(
        f"/api/v1/class-templates/{template['id']}/generate", headers=admin_headers
    )
    assert blocked.status_code == 400

    inactive = await client.get(
        "/api/v1/class-templates?is_active=false", headers=admin_headers
    )
    assert inactive.json()["total"] == 1


async def test_template_validation_and_permissions(
    client: AsyncClient, admin_headers, make_staff
) -> None:
    invalid = await client.post(
        "/api/v1/class-templates",
        headers=admin_headers,
        json={
            "name": "Broken",
            "weekday": 9,
            "start_time": "18:00:00",
            "capacity": 8,
        },
    )
    assert invalid.status_code == 422

    template = await _create_template(client, admin_headers)
    untily = await client.post(
        f"/api/v1/class-templates/{template['id']}/generate?until=2020-01-01",
        headers=admin_headers,
    )
    assert untily.status_code == 200
    assert untily.json()["created"] == 0

    receptionist = await make_staff()
    forbidden = await client.post(
        "/api/v1/class-templates",
        headers=receptionist,
        json={
            "name": "Reception Class",
            "weekday": 0,
            "start_time": "10:00:00",
            "capacity": 5,
        },
    )
    assert forbidden.status_code == 403

    readable = await client.get("/api/v1/class-templates", headers=receptionist)
    assert readable.status_code == 200
