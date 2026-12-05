from httpx import AsyncClient


async def _create_member(client: AsyncClient, headers: dict, phone: str) -> dict:
    response = await client.post(
        "/api/v1/members",
        headers=headers,
        json={"first_name": "Checkin", "last_name": "Test", "phone": phone},
    )
    assert response.status_code == 201, response.text
    return response.json()


async def test_checkin_requires_active_membership(
    client: AsyncClient, admin_headers, member: dict
) -> None:
    response = await client.post(
        "/api/v1/checkins", headers=admin_headers, json={"member_id": member["id"]}
    )
    assert response.status_code == 403
    assert "membership" in response.json()["detail"].lower()


async def test_checkin_checkout_flow(
    client: AsyncClient, admin_headers, member: dict, membership: dict
) -> None:
    created = await client.post(
        "/api/v1/checkins", headers=admin_headers, json={"member_id": member["id"]}
    )
    assert created.status_code == 201
    checkin = created.json()
    assert checkin["membership_id"] == membership["id"]
    assert checkin["checked_out_at"] is None

    duplicate = await client.post(
        "/api/v1/checkins", headers=admin_headers, json={"member_id": member["id"]}
    )
    assert duplicate.status_code == 409

    closed = await client.post(
        f"/api/v1/checkins/{checkin['id']}/checkout", headers=admin_headers
    )
    assert closed.status_code == 200
    assert closed.json()["checked_out_at"] is not None

    again = await client.post(
        f"/api/v1/checkins/{checkin['id']}/checkout", headers=admin_headers
    )
    assert again.status_code == 400

    open_only = await client.get("/api/v1/checkins?open_only=true", headers=admin_headers)
    assert open_only.json()["total"] == 0

    history = await client.get(
        f"/api/v1/checkins?member_id={member['id']}", headers=admin_headers
    )
    assert history.json()["total"] == 1


async def test_inactive_member_cannot_check_in(
    client: AsyncClient, admin_headers, member: dict, membership: dict
) -> None:
    await client.delete(f"/api/v1/members/{member['id']}", headers=admin_headers)
    response = await client.post(
        "/api/v1/checkins", headers=admin_headers, json={"member_id": member["id"]}
    )
    assert response.status_code == 400


async def test_session_limit_is_enforced(
    client: AsyncClient, admin_headers
) -> None:
    person = await _create_member(client, admin_headers, "09120000010")
    plan = await client.post(
        "/api/v1/plans",
        headers=admin_headers,
        json={
            "name": "Single Visit",
            "duration_days": 30,
            "price": "10.00",
            "sessions_limit": 1,
        },
    )
    await client.post(
        "/api/v1/memberships",
        headers=admin_headers,
        json={"member_id": person["id"], "plan_id": plan.json()["id"]},
    )

    first = await client.post(
        "/api/v1/checkins", headers=admin_headers, json={"member_id": person["id"]}
    )
    assert first.status_code == 201
    await client.post(
        f"/api/v1/checkins/{first.json()['id']}/checkout", headers=admin_headers
    )

    blocked = await client.post(
        "/api/v1/checkins", headers=admin_headers, json={"member_id": person["id"]}
    )
    assert blocked.status_code == 403
    assert "limit" in blocked.json()["detail"].lower()


async def test_checkin_not_found(client: AsyncClient, admin_headers) -> None:
    assert (
        await client.post("/api/v1/checkins/9999/checkout", headers=admin_headers)
    ).status_code == 404
