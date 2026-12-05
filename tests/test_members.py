from httpx import AsyncClient

from app.models.enums import Role


async def test_create_and_read_member(client: AsyncClient, admin_headers, member: dict) -> None:
    assert member["full_name"] == "Test Member"
    assert member["status"] == "active"

    fetched = await client.get(f"/api/v1/members/{member['id']}", headers=admin_headers)
    assert fetched.status_code == 200
    assert fetched.json()["phone"] == "09120000001"

    missing = await client.get("/api/v1/members/9999", headers=admin_headers)
    assert missing.status_code == 404


async def test_duplicate_phone_is_rejected(
    client: AsyncClient, admin_headers, member: dict
) -> None:
    response = await client.post(
        "/api/v1/members",
        headers=admin_headers,
        json={"first_name": "Other", "last_name": "Person", "phone": member["phone"]},
    )
    assert response.status_code == 409


async def test_search_and_status_filter(client: AsyncClient, admin_headers, member: dict) -> None:
    by_name = await client.get("/api/v1/members?search=member", headers=admin_headers)
    assert by_name.json()["total"] == 1

    by_phone = await client.get("/api/v1/members?search=0912000", headers=admin_headers)
    assert by_phone.json()["total"] == 1

    no_match = await client.get("/api/v1/members?search=zzzz", headers=admin_headers)
    assert no_match.json()["total"] == 0

    active = await client.get("/api/v1/members?status=active", headers=admin_headers)
    assert active.json()["total"] == 1


async def test_update_and_deactivate_member(
    client: AsyncClient, admin_headers, member: dict
) -> None:
    patched = await client.patch(
        f"/api/v1/members/{member['id']}",
        headers=admin_headers,
        json={"notes": "Prefers evening classes", "first_name": "Updated"},
    )
    assert patched.status_code == 200
    assert patched.json()["notes"] == "Prefers evening classes"
    assert patched.json()["full_name"] == "Updated Member"

    deleted = await client.delete(
        f"/api/v1/members/{member['id']}", headers=admin_headers
    )
    assert deleted.status_code == 200
    assert deleted.json()["status"] == "inactive"

    active = await client.get("/api/v1/members?status=active", headers=admin_headers)
    assert active.json()["total"] == 0
    inactive = await client.get("/api/v1/members?status=inactive", headers=admin_headers)
    assert inactive.json()["total"] == 1


async def test_trainer_can_read_but_not_write_members(
    client: AsyncClient, make_staff, member: dict
) -> None:
    trainer = await make_staff(Role.TRAINER)

    read = await client.get("/api/v1/members", headers=trainer)
    assert read.status_code == 200

    write = await client.post(
        "/api/v1/members",
        headers=trainer,
        json={"first_name": "No", "last_name": "Access", "phone": "09129999999"},
    )
    assert write.status_code == 403


async def test_receptionist_can_register_members(client: AsyncClient, make_staff) -> None:
    receptionist = await make_staff(Role.RECEPTIONIST)
    response = await client.post(
        "/api/v1/members",
        headers=receptionist,
        json={"first_name": "Desk", "last_name": "Signup", "phone": "09128888888"},
    )
    assert response.status_code == 201


async def test_pagination_envelope(client: AsyncClient, admin_headers, member: dict) -> None:
    for index in range(3):
        await client.post(
            "/api/v1/members",
            headers=admin_headers,
            json={
                "first_name": f"Bulk{index}",
                "last_name": "Member",
                "phone": f"0912777000{index}",
            },
        )

    page = await client.get("/api/v1/members?skip=1&limit=2", headers=admin_headers)
    body = page.json()
    assert body["total"] == 4
    assert body["skip"] == 1
    assert body["limit"] == 2
    assert len(body["items"]) == 2
