from httpx import AsyncClient


async def _login(client: AsyncClient, email: str, password: str = "password123") -> dict:
    response = await client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


async def _branch(client: AsyncClient, headers: dict, name: str) -> dict:
    response = await client.post(
        "/api/v1/branches", headers=headers, json={"name": name, "address": "Main St"}
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _member(client: AsyncClient, headers: dict, phone: str, **extra) -> dict:
    response = await client.post(
        "/api/v1/members",
        headers=headers,
        json={"first_name": "Branch", "last_name": "Member", "phone": phone, **extra},
    )
    assert response.status_code == 201, response.text
    return response.json()


async def test_branch_management_and_duplicate_names(
    client: AsyncClient, admin_headers
) -> None:
    north = await _branch(client, admin_headers, "North")
    assert north["is_active"] is True

    duplicate = await client.post(
        "/api/v1/branches", headers=admin_headers, json={"name": "north"}
    )
    assert duplicate.status_code == 409

    listed = await client.get("/api/v1/branches", headers=admin_headers)
    assert [item["name"] for item in listed.json()["items"]] == ["North"]

    updated = await client.patch(
        f"/api/v1/branches/{north['id']}",
        headers=admin_headers,
        json={"phone": "021000000", "is_active": False},
    )
    assert updated.status_code == 200
    assert updated.json()["is_active"] is False

    inactive = await client.post(
        "/api/v1/members",
        headers=admin_headers,
        json={
            "first_name": "Inactive",
            "last_name": "Branch",
            "phone": "09120000401",
            "branch_id": north["id"],
        },
    )
    assert inactive.status_code == 400


async def test_staff_only_see_their_branch(client: AsyncClient, admin_headers) -> None:
    north = await _branch(client, admin_headers, "North")
    south = await _branch(client, admin_headers, "South")

    created_user = await client.post(
        "/api/v1/users",
        headers=admin_headers,
        json={
            "email": "north-desk@test.com",
            "full_name": "North Desk",
            "password": "password123",
            "role": "receptionist",
            "branch_id": north["id"],
        },
    )
    assert created_user.status_code == 201, created_user.text
    assert created_user.json()["branch_id"] == north["id"]
    staff_headers = await _login(client, "north-desk@test.com")

    north_member = await _member(client, staff_headers, "09120000402")
    assert north_member["branch_id"] == north["id"]

    south_member = await _member(
        client, admin_headers, "09120000403", branch_id=south["id"]
    )

    visible = await client.get("/api/v1/members", headers=staff_headers)
    assert [item["id"] for item in visible.json()["items"]] == [north_member["id"]]

    hidden = await client.get(
        f"/api/v1/members/{south_member['id']}", headers=staff_headers
    )
    assert hidden.status_code == 404

    cross_branch = await client.post(
        "/api/v1/members",
        headers=staff_headers,
        json={
            "first_name": "Cross",
            "last_name": "Member",
            "phone": "09120000404",
            "branch_id": south["id"],
        },
    )
    assert cross_branch.status_code == 403

    check_in = await client.post(
        "/api/v1/checkins",
        headers=staff_headers,
        json={"member_id": south_member["id"]},
    )
    assert check_in.status_code == 403

    admin_view = await client.get(
        f"/api/v1/members?branch_id={south['id']}", headers=admin_headers
    )
    assert [item["id"] for item in admin_view.json()["items"]] == [south_member["id"]]


async def test_classes_are_scoped_to_the_branch(
    client: AsyncClient, admin_headers
) -> None:
    from datetime import UTC, datetime, timedelta

    north = await _branch(client, admin_headers, "North")
    south = await _branch(client, admin_headers, "South")
    await client.post(
        "/api/v1/users",
        headers=admin_headers,
        json={
            "email": "north-trainer@test.com",
            "full_name": "North Trainer",
            "password": "password123",
            "role": "trainer",
            "branch_id": north["id"],
        },
    )
    staff_headers = await _login(client, "north-trainer@test.com")

    start = (datetime.now(UTC) + timedelta(days=1)).replace(second=0, microsecond=0)
    window = {
        "starts_at": start.isoformat(),
        "ends_at": (start + timedelta(hours=1)).isoformat(),
        "capacity": 10,
    }

    north_class = await client.post(
        "/api/v1/classes", headers=staff_headers, json={"name": "North", **window}
    )
    assert north_class.status_code == 201, north_class.text
    assert north_class.json()["branch_id"] == north["id"]

    south_class = await client.post(
        "/api/v1/classes",
        headers=admin_headers,
        json={"name": "South", "branch_id": south["id"], **window},
    )
    assert south_class.status_code == 201

    scoped = await client.get("/api/v1/classes", headers=staff_headers)
    assert [item["id"] for item in scoped.json()["items"]] == [north_class.json()["id"]]

    everything = await client.get("/api/v1/classes", headers=admin_headers)
    assert everything.json()["total"] == 2
