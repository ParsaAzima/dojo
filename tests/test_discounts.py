from datetime import date, timedelta

from httpx import AsyncClient


async def _create_code(client: AsyncClient, headers: dict, **overrides) -> dict:
    payload = {"code": "SUMMER20", "percent_off": 20, **overrides}
    response = await client.post(
        "/api/v1/discounts", headers=headers, json=payload
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _second_member(client: AsyncClient, headers: dict, phone: str) -> dict:
    response = await client.post(
        "/api/v1/members",
        headers=headers,
        json={"first_name": "Discount", "last_name": "Member", "phone": phone},
    )
    assert response.status_code == 201, response.text
    return response.json()


async def test_percentage_code_is_applied_at_sale(
    client: AsyncClient, admin_headers, member: dict, plan: dict
) -> None:
    code = await _create_code(client, admin_headers)
    assert code["code"] == "SUMMER20"
    assert code["times_used"] == 0

    listed = await client.get("/api/v1/discounts", headers=admin_headers)
    assert listed.json()["total"] == 1

    sale = await client.post(
        "/api/v1/memberships",
        headers=admin_headers,
        json={
            "member_id": member["id"],
            "plan_id": plan["id"],
            "discount_code": " summer20 ",
        },
    )
    assert sale.status_code == 201, sale.text
    body = sale.json()
    assert body["price_paid"] == "40.00"
    assert body["discount_amount"] == "10.00"
    assert body["discount_code_id"] == code["id"]
    assert body["discount_code"]["code"] == "SUMMER20"

    refreshed = await client.get(
        f"/api/v1/discounts/{code['id']}", headers=admin_headers
    )
    assert refreshed.json()["times_used"] == 1

    deactivated = await client.patch(
        f"/api/v1/discounts/{code['id']}",
        headers=admin_headers,
        json={"is_active": False},
    )
    assert deactivated.status_code == 200
    assert deactivated.json()["is_active"] is False


async def test_fixed_amount_is_capped_at_the_plan_price(
    client: AsyncClient, admin_headers, member: dict, plan: dict
) -> None:
    await _create_code(
        client, admin_headers, code="BIG", percent_off=None, amount_off="100.00"
    )
    sale = await client.post(
        "/api/v1/memberships",
        headers=admin_headers,
        json={"member_id": member["id"], "plan_id": plan["id"], "discount_code": "BIG"},
    )
    assert sale.status_code == 201, sale.text
    assert sale.json()["price_paid"] == "0.00"
    assert sale.json()["discount_amount"] == "50.00"


async def test_code_validation_rules(
    client: AsyncClient, admin_headers, member: dict, plan: dict
) -> None:
    expired = await _create_code(
        client,
        admin_headers,
        code="OLD",
        valid_until=(date.today() - timedelta(days=1)).isoformat(),
    )
    unknown = await client.post(
        "/api/v1/memberships",
        headers=admin_headers,
        json={"member_id": member["id"], "plan_id": plan["id"], "discount_code": "NOPE"},
    )
    assert unknown.status_code == 400
    assert "invalid" in unknown.json()["detail"].lower()

    past = await client.post(
        "/api/v1/memberships",
        headers=admin_headers,
        json={
            "member_id": member["id"],
            "plan_id": plan["id"],
            "discount_code": expired["code"],
        },
    )
    assert past.status_code == 400
    assert "expired" in past.json()["detail"].lower()

    other_plan = await client.post(
        "/api/v1/plans",
        headers=admin_headers,
        json={"name": "Other", "duration_days": 30, "price": "70.00"},
    )
    restricted = await _create_code(
        client, admin_headers, code="PLANONLY", plan_id=other_plan.json()["id"]
    )
    wrong_plan = await client.post(
        "/api/v1/memberships",
        headers=admin_headers,
        json={
            "member_id": member["id"],
            "plan_id": plan["id"],
            "discount_code": restricted["code"],
        },
    )
    assert wrong_plan.status_code == 400
    assert "plan" in wrong_plan.json()["detail"].lower()

    both_prices = await client.post(
        "/api/v1/memberships",
        headers=admin_headers,
        json={
            "member_id": member["id"],
            "plan_id": plan["id"],
            "discount_code": restricted["code"],
            "price_paid": "10.00",
        },
    )
    assert both_prices.status_code == 400

    invalid_payload = await client.post(
        "/api/v1/discounts",
        headers=admin_headers,
        json={"code": "BROKEN", "percent_off": 10, "amount_off": "5.00"},
    )
    assert invalid_payload.status_code == 422


async def test_usage_limit_and_duplicate_code(
    client: AsyncClient, admin_headers, member: dict, plan: dict
) -> None:
    code = await _create_code(client, admin_headers, code="ONCE", max_uses=1)

    duplicate = await client.post(
        "/api/v1/discounts",
        headers=admin_headers,
        json={"code": "ONCE", "percent_off": 10},
    )
    assert duplicate.status_code == 409

    first = await client.post(
        "/api/v1/memberships",
        headers=admin_headers,
        json={
            "member_id": member["id"],
            "plan_id": plan["id"],
            "discount_code": code["code"],
        },
    )
    assert first.status_code == 201

    second_member = await _second_member(client, admin_headers, "09120000301")
    exhausted = await client.post(
        "/api/v1/memberships",
        headers=admin_headers,
        json={
            "member_id": second_member["id"],
            "plan_id": plan["id"],
            "discount_code": code["code"],
        },
    )
    assert exhausted.status_code == 400
    assert "limit" in exhausted.json()["detail"].lower()
