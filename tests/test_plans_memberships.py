from datetime import date, timedelta

from httpx import AsyncClient

from app.core.utils import utc_today


async def _create_member(client: AsyncClient, headers: dict, phone: str) -> dict:
    response = await client.post(
        "/api/v1/members",
        headers=headers,
        json={"first_name": "Extra", "last_name": "Member", "phone": phone},
    )
    assert response.status_code == 201, response.text
    return response.json()


async def test_plan_management(client: AsyncClient, admin_headers, plan: dict) -> None:
    assert plan["name"] == "Monthly"
    duplicate = await client.post(
        "/api/v1/plans",
        headers=admin_headers,
        json={"name": "Monthly", "duration_days": 30, "price": "10.00"},
    )
    assert duplicate.status_code == 409

    patched = await client.patch(
        f"/api/v1/plans/{plan['id']}", headers=admin_headers, json={"price": "60.00"}
    )
    assert patched.status_code == 200
    assert patched.json()["price"] == "60.00"

    deactivated = await client.delete(
        f"/api/v1/plans/{plan['id']}", headers=admin_headers
    )
    assert deactivated.status_code == 200
    assert deactivated.json()["is_active"] is False


async def test_membership_dates_and_relations(
    client: AsyncClient, admin_headers, membership: dict, plan: dict
) -> None:
    start = date.fromisoformat(membership["start_date"])
    end = date.fromisoformat(membership["end_date"])
    assert start == utc_today()
    assert end == start + timedelta(days=plan["duration_days"])
    assert membership["status"] == "active"
    assert membership["plan"]["id"] == plan["id"]
    assert membership["member"]["full_name"] == "Test Member"
    assert membership["price_paid"] == "50.00"


async def test_overlapping_membership_rejected(
    client: AsyncClient, admin_headers, membership: dict, member: dict, plan: dict
) -> None:
    response = await client.post(
        "/api/v1/memberships",
        headers=admin_headers,
        json={"member_id": member["id"], "plan_id": plan["id"]},
    )
    assert response.status_code == 409
    assert "overlapping" in response.json()["detail"]


async def test_cancel_then_resubscribe(
    client: AsyncClient, admin_headers, membership: dict, member: dict, plan: dict
) -> None:
    cancelled = await client.post(
        f"/api/v1/memberships/{membership['id']}/cancel", headers=admin_headers
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"

    again = await client.post(
        f"/api/v1/memberships/{membership['id']}/cancel", headers=admin_headers
    )
    assert again.status_code == 400

    renewed = await client.post(
        "/api/v1/memberships",
        headers=admin_headers,
        json={"member_id": member["id"], "plan_id": plan["id"]},
    )
    assert renewed.status_code == 201


async def test_price_override(client: AsyncClient, admin_headers, member: dict, plan: dict) -> None:
    response = await client.post(
        "/api/v1/memberships",
        headers=admin_headers,
        json={"member_id": member["id"], "plan_id": plan["id"], "price_paid": "20.00"},
    )
    assert response.status_code == 201
    assert response.json()["price_paid"] == "20.00"


async def test_stale_memberships_are_expired(
    client: AsyncClient, admin_headers, member: dict
) -> None:
    short_plan = await client.post(
        "/api/v1/plans",
        headers=admin_headers,
        json={"name": "Two Days", "duration_days": 2, "price": "5.00"},
    )
    plan_id = short_plan.json()["id"]
    start = utc_today() - timedelta(days=10)
    created = await client.post(
        "/api/v1/memberships",
        headers=admin_headers,
        json={
            "member_id": member["id"],
            "plan_id": plan_id,
            "start_date": start.isoformat(),
        },
    )
    assert created.status_code == 201

    listing = await client.get(
        f"/api/v1/memberships?member_id={member['id']}&status=expired",
        headers=admin_headers,
    )
    assert listing.status_code == 200
    assert listing.json()["total"] == 1


async def test_cannot_sell_inactive_plan(
    client: AsyncClient, admin_headers, member: dict, plan: dict
) -> None:
    await client.delete(f"/api/v1/plans/{plan['id']}", headers=admin_headers)
    response = await client.post(
        "/api/v1/memberships",
        headers=admin_headers,
        json={"member_id": member["id"], "plan_id": plan["id"]},
    )
    assert response.status_code == 400


async def test_cannot_sell_to_inactive_member(
    client: AsyncClient, admin_headers, member: dict, plan: dict
) -> None:
    await client.delete(f"/api/v1/members/{member['id']}", headers=admin_headers)
    response = await client.post(
        "/api/v1/memberships",
        headers=admin_headers,
        json={"member_id": member["id"], "plan_id": plan["id"]},
    )
    assert response.status_code == 400


async def test_membership_not_found(
    client: AsyncClient, admin_headers, membership: dict
) -> None:
    assert (await client.get("/api/v1/memberships/9999", headers=admin_headers)).status_code == 404
    assert (
        await client.post("/api/v1/memberships/9999/cancel", headers=admin_headers)
    ).status_code == 404
