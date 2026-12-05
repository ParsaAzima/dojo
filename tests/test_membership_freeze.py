from datetime import UTC, date, datetime, timedelta

from httpx import AsyncClient


async def test_freeze_extends_the_end_date(
    client: AsyncClient, admin_headers, membership: dict, member: dict
) -> None:
    original_end = date.fromisoformat(membership["end_date"])

    response = await client.post(
        f"/api/v1/memberships/{membership['id']}/freeze",
        headers=admin_headers,
        json={"days": 7, "reason": "Travelling"},
    )
    assert response.status_code == 201, response.text
    freeze = response.json()
    assert freeze["days"] == 7
    assert freeze["start_date"] == date.today().isoformat()
    assert freeze["end_date"] == (date.today() + timedelta(days=6)).isoformat()
    assert freeze["used_days"] == 7
    assert freeze["cancelled_on"] is None

    detail = await client.get(
        f"/api/v1/memberships/{membership['id']}", headers=admin_headers
    )
    assert detail.json()["status"] == "frozen"
    assert date.fromisoformat(detail.json()["end_date"]) == original_end + timedelta(days=7)
    assert len(detail.json()["freezes"]) == 1

    history = await client.get(
        f"/api/v1/memberships/{membership['id']}/freezes", headers=admin_headers
    )
    assert [item["id"] for item in history.json()] == [freeze["id"]]

    # A frozen member is not treated as active anymore.
    board = await client.get(
        f"/api/v1/memberships?member_id={member['id']}&status=frozen",
        headers=admin_headers,
    )
    assert board.json()["total"] == 1


async def test_freeze_rejects_invalid_state(
    client: AsyncClient, admin_headers, membership: dict
) -> None:
    await client.post(
        f"/api/v1/memberships/{membership['id']}/freeze",
        headers=admin_headers,
        json={"days": 3},
    )

    twice = await client.post(
        f"/api/v1/memberships/{membership['id']}/freeze",
        headers=admin_headers,
        json={"days": 3},
    )
    assert twice.status_code == 400
    assert "active" in twice.json()["detail"].lower()

    invalid = await client.post(
        f"/api/v1/memberships/{membership['id']}/freeze",
        headers=admin_headers,
        json={"days": 0},
    )
    assert invalid.status_code == 422

    resumed = await client.post(
        f"/api/v1/memberships/{membership['id']}/unfreeze", headers=admin_headers
    )
    assert resumed.status_code == 200

    again = await client.post(
        f"/api/v1/memberships/{membership['id']}/unfreeze", headers=admin_headers
    )
    assert again.status_code == 400


async def test_unfreeze_restores_unused_days(
    client: AsyncClient, admin_headers, membership: dict
) -> None:
    original_end = date.fromisoformat(membership["end_date"])
    await client.post(
        f"/api/v1/memberships/{membership['id']}/freeze",
        headers=admin_headers,
        json={"days": 10},
    )

    resumed = await client.post(
        f"/api/v1/memberships/{membership['id']}/unfreeze", headers=admin_headers
    )
    assert resumed.status_code == 200, resumed.text
    body = resumed.json()
    assert body["status"] == "active"
    # The freeze was used for a single day, so nine days are returned.
    assert date.fromisoformat(body["end_date"]) == original_end + timedelta(days=1)
    assert body["freezes"][0]["cancelled_on"] == date.today().isoformat()
    assert body["freezes"][0]["used_days"] == 1

    # A resumed membership can be frozen again; both periods stay in history.
    freeze_again = await client.post(
        f"/api/v1/memberships/{membership['id']}/freeze",
        headers=admin_headers,
        json={"days": 2},
    )
    assert freeze_again.status_code == 201

    detail = await client.get(
        f"/api/v1/memberships/{membership['id']}", headers=admin_headers
    )
    assert detail.json()["status"] == "frozen"
    assert len(detail.json()["freezes"]) == 2


async def test_frozen_membership_blocks_self_service_booking(
    client: AsyncClient, admin_headers, plan: dict
) -> None:
    member_response = await client.post(
        "/api/v1/members",
        headers=admin_headers,
        json={
            "first_name": "Frozen",
            "last_name": "Member",
            "phone": "09120000201",
            "email": "frozen@example.com",
        },
    )
    assert member_response.status_code == 201
    member = member_response.json()

    membership = await client.post(
        "/api/v1/memberships",
        headers=admin_headers,
        json={"member_id": member["id"], "plan_id": plan["id"]},
    )
    assert membership.status_code == 201

    invited = await client.post(
        f"/api/v1/members/{member['id']}/invite", headers=admin_headers
    )
    accepted = await client.post(
        "/api/v1/auth/accept-invite",
        json={"token": invited.json()["token"], "password": "member-pass-123"},
    )
    headers = {"Authorization": f"Bearer {accepted.json()['access_token']}"}

    frozen = await client.post(
        f"/api/v1/memberships/{membership.json()['id']}/freeze",
        headers=admin_headers,
        json={"days": 5, "reason": "Injury"},
    )
    assert frozen.status_code == 201

    profile = await client.get("/api/v1/me/membership", headers=headers)
    assert profile.status_code == 200
    assert profile.json()["status"] == "frozen"

    start = (datetime.now(UTC) + timedelta(days=1)).replace(second=0, microsecond=0)
    session = await client.post(
        "/api/v1/classes",
        headers=admin_headers,
        json={
            "name": "Frozen Class",
            "starts_at": start.isoformat(),
            "ends_at": (start + timedelta(hours=1)).isoformat(),
            "capacity": 5,
        },
    )
    blocked = await client.post(
        "/api/v1/me/bookings",
        headers=headers,
        json={"session_id": session.json()["id"]},
    )
    assert blocked.status_code == 403
