from httpx import AsyncClient


async def _family(client: AsyncClient, headers: dict, name: str = "Karimi") -> dict:
    response = await client.post(
        "/api/v1/families",
        headers=headers,
        json={"name": name, "billing_email": "billing@example.com"},
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _member(client: AsyncClient, headers: dict, phone: str) -> dict:
    response = await client.post(
        "/api/v1/members",
        headers=headers,
        json={"first_name": "Family", "last_name": "Member", "phone": phone},
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _attach(client: AsyncClient, headers: dict, family_id: int, member_id: int):
    return await client.post(
        f"/api/v1/families/{family_id}/members",
        headers=headers,
        json={"member_id": member_id},
    )


async def test_family_members_and_billing_summary(
    client: AsyncClient, admin_headers, member: dict, plan: dict
) -> None:
    family = await _family(client, admin_headers)
    second = await _member(client, admin_headers, "09120000601")

    attached = await _attach(client, admin_headers, family["id"], member["id"])
    assert attached.status_code == 200, attached.text
    assert [item["id"] for item in attached.json()["members"]] == [member["id"]]

    await _attach(client, admin_headers, family["id"], second["id"])

    duplicate = await _attach(client, admin_headers, family["id"], member["id"])
    assert duplicate.status_code == 409

    other_family = await _family(client, admin_headers, "Other Family")
    already_attached = await _attach(
        client, admin_headers, other_family["id"], member["id"]
    )
    assert already_attached.status_code == 409

    await client.post(
        "/api/v1/memberships",
        headers=admin_headers,
        json={"member_id": member["id"], "plan_id": plan["id"]},
    )
    for amount in ("50.00", "30.00"):
        payment = await client.post(
            "/api/v1/payments",
            headers=admin_headers,
            json={"member_id": second["id"], "amount": amount, "method": "cash"},
        )
        assert payment.status_code == 201, payment.text

    summary = await client.get(
        f"/api/v1/families/{family['id']}/summary", headers=admin_headers
    )
    assert summary.status_code == 200, summary.text
    assert summary.json()["member_count"] == 2
    assert summary.json()["active_member_count"] == 2
    assert summary.json()["active_membership_count"] == 1
    assert summary.json()["total_paid"] == "80.00"

    payments = await client.get(
        f"/api/v1/families/{family['id']}/payments", headers=admin_headers
    )
    assert payments.json()["total"] == 2

    memberships = await client.get(
        f"/api/v1/families/{family['id']}/memberships", headers=admin_headers
    )
    assert [item["member_id"] for item in memberships.json()] == [member["id"]]

    listed = await client.get("/api/v1/families?search=karimi", headers=admin_headers)
    assert [item["name"] for item in listed.json()["items"]] == ["Karimi"]

    detached = await client.delete(
        f"/api/v1/families/{family['id']}/members/{second['id']}",
        headers=admin_headers,
    )
    assert detached.status_code == 200
    assert [item["id"] for item in detached.json()["members"]] == [member["id"]]

    missing = await client.delete(
        f"/api/v1/families/{family['id']}/members/{second['id']}",
        headers=admin_headers,
    )
    assert missing.status_code == 404


async def test_member_sees_their_family(
    client: AsyncClient, admin_headers, member: dict, plan: dict
) -> None:
    family = await _family(client, admin_headers, "Shared Account")
    await _attach(client, admin_headers, family["id"], member["id"])
    await client.post(
        "/api/v1/memberships",
        headers=admin_headers,
        json={"member_id": member["id"], "plan_id": plan["id"]},
    )

    invited = await client.post(
        f"/api/v1/members/{member['id']}/invite", headers=admin_headers
    )
    accepted = await client.post(
        "/api/v1/auth/accept-invite",
        json={"token": invited.json()["token"], "password": "member-pass-123"},
    )
    headers = {"Authorization": f"Bearer {accepted.json()['access_token']}"}

    mine = await client.get("/api/v1/me/family", headers=headers)
    assert mine.status_code == 200, mine.text
    assert mine.json()["name"] == "Shared Account"
    assert [item["id"] for item in mine.json()["members"]] == [member["id"]]
