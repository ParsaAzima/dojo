from datetime import date, datetime, time, timedelta

from httpx import AsyncClient

from app.core.utils import club_today


def _at(day: date, hour: int = 10) -> datetime:
    return datetime.combine(day, time(hour=hour))


async def _member(client: AsyncClient, headers: dict, *, phone: str) -> dict:
    response = await client.post(
        "/api/v1/members",
        headers=headers,
        json={"first_name": "Range", "last_name": "Member", "phone": phone},
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _plan(client: AsyncClient, headers: dict) -> dict:
    response = await client.post(
        "/api/v1/plans",
        headers=headers,
        json={"name": "Range Plan", "duration_days": 30, "price": "50.00"},
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _payment(
    client: AsyncClient,
    headers: dict,
    *,
    member_id: int,
    amount: str,
    paid_at: datetime,
) -> dict:
    response = await client.post(
        "/api/v1/payments",
        headers=headers,
        json={
            "member_id": member_id,
            "amount": amount,
            "method": "cash",
            "status": "paid",
            "paid_at": paid_at.isoformat(),
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


async def test_dashboard_range_compares_with_the_previous_period(
    client: AsyncClient, admin_headers
) -> None:
    today = club_today()
    member = await _member(client, admin_headers, phone="09126000061")
    plan = await _plan(client, admin_headers)
    membership = await client.post(
        "/api/v1/memberships",
        headers=admin_headers,
        json={"member_id": member["id"], "plan_id": plan["id"]},
    )
    assert membership.status_code == 201, membership.text

    await _payment(
        client,
        admin_headers,
        member_id=member["id"],
        amount="50.00",
        paid_at=_at(today),
    )
    await _payment(
        client,
        admin_headers,
        member_id=member["id"],
        amount="20.00",
        paid_at=_at(today - timedelta(days=10)),
    )
    checkin = await client.post(
        "/api/v1/checkins", headers=admin_headers, json={"member_id": member["id"]}
    )
    assert checkin.status_code == 201, checkin.text

    response = await client.get(
        f"/api/v1/dashboard/summary?date_from={today - timedelta(days=6)}&date_to={today}",
        headers=admin_headers,
    )
    assert response.status_code == 200, response.text
    period = response.json()["period"]
    assert period["current"]["revenue"] == "50.00"
    assert period["current"]["payments"] == 1
    assert period["current"]["checkins"] == 1
    assert period["previous"]["revenue"] == "20.00"
    assert period["revenue_change_percent"] == 150.0
    assert period["checkins_change_percent"] is None


async def test_dashboard_rejects_inverted_ranges(client: AsyncClient, admin_headers) -> None:
    today = club_today()
    response = await client.get(
        f"/api/v1/dashboard/summary?date_from={today}&date_to={today - timedelta(days=1)}",
        headers=admin_headers,
    )
    assert response.status_code == 400
