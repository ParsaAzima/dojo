from httpx import AsyncClient


async def test_plan_and_staff_guards(client: AsyncClient, admin_headers) -> None:
    assert (await client.get("/api/v1/plans/9999", headers=admin_headers)).status_code == 404
    assert (
        await client.patch("/api/v1/plans/9999", headers=admin_headers, json={"price": "1.00"})
    ).status_code == 404
    assert (await client.delete("/api/v1/plans/9999", headers=admin_headers)).status_code == 404

    first = await client.post(
        "/api/v1/plans",
        headers=admin_headers,
        json={"name": "First", "duration_days": 30, "price": "10.00"},
    )
    second = await client.post(
        "/api/v1/plans",
        headers=admin_headers,
        json={"name": "Second", "duration_days": 30, "price": "10.00"},
    )
    collision = await client.patch(
        f"/api/v1/plans/{second.json()['id']}",
        headers=admin_headers,
        json={"name": "First"},
    )
    assert collision.status_code == 409

    await client.delete(f"/api/v1/plans/{first.json()['id']}", headers=admin_headers)
    active = await client.get("/api/v1/plans?active_only=true", headers=admin_headers)
    assert [item["name"] for item in active.json()["items"]] == ["Second"]

    member_role = await client.post(
        "/api/v1/users",
        headers=admin_headers,
        json={
            "email": "wants-member@test.com",
            "full_name": "Member Role",
            "password": "password123",
            "role": "member",
        },
    )
    assert member_role.status_code == 400

    duplicate = await client.post(
        "/api/v1/users",
        headers=admin_headers,
        json={
            "email": "admin@test.com",
            "full_name": "Duplicate",
            "password": "password123",
        },
    )
    assert duplicate.status_code == 409

    assert (await client.get("/api/v1/users/9999", headers=admin_headers)).status_code == 404
    assert (
        await client.patch(
            "/api/v1/users/9999", headers=admin_headers, json={"full_name": "Nobody"}
        )
    ).status_code == 404

    me = await client.get("/api/v1/auth/me", headers=admin_headers)
    self_disable = await client.patch(
        f"/api/v1/users/{me.json()['id']}",
        headers=admin_headers,
        json={"is_active": False},
    )
    assert self_disable.status_code == 400

    searched = await client.get("/api/v1/users?search=admin", headers=admin_headers)
    assert searched.json()["total"] == 1

    branch = await client.post(
        "/api/v1/branches", headers=admin_headers, json={"name": "Ops Branch"}
    )
    withdrawn = await client.patch(
        f"/api/v1/branches/{branch.json()['id']}",
        headers=admin_headers,
        json={"is_active": False},
    )
    assert withdrawn.status_code == 200

    ghost_branch = await client.post(
        "/api/v1/users",
        headers=admin_headers,
        json={
            "email": "inactive-branch@test.com",
            "full_name": "Branch User",
            "password": "password123",
            "branch_id": branch.json()["id"],
        },
    )
    assert ghost_branch.status_code == 400

    member = await client.post(
        "/api/v1/members",
        headers=admin_headers,
        json={
            "first_name": "Account",
            "last_name": "Member",
            "phone": "09129000001",
            "email": "account-only@example.com",
        },
    )
    invited = await client.post(
        f"/api/v1/members/{member.json()['id']}/invite", headers=admin_headers
    )
    await client.post(
        "/api/v1/auth/accept-invite",
        json={"token": invited.json()["token"], "password": "member-pass-123"},
    )
    accounts = await client.get("/api/v1/users?search=account-only", headers=admin_headers)
    member_account = await client.patch(
        f"/api/v1/users/{accounts.json()['items'][0]['id']}",
        headers=admin_headers,
        json={"full_name": "Renamed"},
    )
    assert member_account.status_code == 400


async def test_branch_guards(client: AsyncClient, admin_headers) -> None:
    assert (await client.get("/api/v1/branches/9999", headers=admin_headers)).status_code == 404
    assert (
        await client.patch("/api/v1/branches/9999", headers=admin_headers, json={"name": "Ghost"})
    ).status_code == 404

    first = await client.post("/api/v1/branches", headers=admin_headers, json={"name": "Alpha"})
    second = await client.post("/api/v1/branches", headers=admin_headers, json={"name": "Beta"})
    collision = await client.patch(
        f"/api/v1/branches/{second.json()['id']}",
        headers=admin_headers,
        json={"name": "alpha"},
    )
    assert collision.status_code == 409

    await client.patch(
        f"/api/v1/branches/{first.json()['id']}",
        headers=admin_headers,
        json={"is_active": False},
    )
    active = await client.get("/api/v1/branches?active_only=true", headers=admin_headers)
    assert [item["name"] for item in active.json()["items"]] == ["Beta"]


async def test_discount_guards(client: AsyncClient, admin_headers, plan: dict) -> None:
    created = await client.post(
        "/api/v1/discounts",
        headers=admin_headers,
        json={"code": "OPS10", "percent_off": 10, "plan_id": plan["id"]},
    )
    assert created.status_code == 201
    code_id = created.json()["id"]

    assert (await client.get("/api/v1/discounts/9999", headers=admin_headers)).status_code == 404
    assert (
        await client.patch(
            "/api/v1/discounts/9999", headers=admin_headers, json={"is_active": False}
        )
    ).status_code == 404

    by_plan = await client.get(
        f"/api/v1/discounts?plan_id={plan['id']}&search=ops&active_only=true",
        headers=admin_headers,
    )
    assert [item["code"] for item in by_plan.json()["items"]] == ["OPS10"]

    updated = await client.patch(
        f"/api/v1/discounts/{code_id}",
        headers=admin_headers,
        json={"max_uses": 5, "valid_until": "2030-01-01"},
    )
    assert updated.status_code == 200
    assert updated.json()["max_uses"] == 5

    await client.patch(
        f"/api/v1/discounts/{code_id}",
        headers=admin_headers,
        json={"is_active": False},
    )
    inactive = await client.get("/api/v1/discounts?active_only=true", headers=admin_headers)
    assert inactive.json()["total"] == 0


async def test_family_guards(client: AsyncClient, admin_headers, member: dict) -> None:
    assert (await client.get("/api/v1/families/9999", headers=admin_headers)).status_code == 404
    assert (
        await client.patch("/api/v1/families/9999", headers=admin_headers, json={"name": "Ghost"})
    ).status_code == 404

    family = await client.post(
        "/api/v1/families", headers=admin_headers, json={"name": "Empty Family"}
    )
    assert family.status_code == 201
    family_id = family.json()["id"]

    empty = await client.get(f"/api/v1/families/{family_id}/summary", headers=admin_headers)
    assert empty.status_code == 200
    assert empty.json()["member_count"] == 0
    assert empty.json()["total_paid"] == "0.00"

    no_payments = await client.get(f"/api/v1/families/{family_id}/payments", headers=admin_headers)
    assert no_payments.json()["total"] == 0

    renamed = await client.patch(
        f"/api/v1/families/{family_id}",
        headers=admin_headers,
        json={"name": "Renamed Family", "billing_phone": "021000000"},
    )
    assert renamed.status_code == 200
    assert renamed.json()["billing_phone"] == "021000000"

    await client.patch(
        f"/api/v1/families/{family_id}",
        headers=admin_headers,
        json={"is_active": False},
    )
    inactive_family = await client.post(
        f"/api/v1/families/{family_id}/members",
        headers=admin_headers,
        json={"member_id": member["id"]},
    )
    assert inactive_family.status_code == 400

    other = await client.post(
        "/api/v1/families", headers=admin_headers, json={"name": "Active Family"}
    )
    await client.delete(f"/api/v1/members/{member['id']}", headers=admin_headers)
    inactive_member = await client.post(
        f"/api/v1/families/{other.json()['id']}/members",
        headers=admin_headers,
        json={"member_id": member["id"]},
    )
    assert inactive_member.status_code == 400

    missing_member = await client.post(
        f"/api/v1/families/{other.json()['id']}/members",
        headers=admin_headers,
        json={"member_id": 9999},
    )
    assert missing_member.status_code == 404
