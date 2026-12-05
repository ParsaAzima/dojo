from httpx import AsyncClient

from app.models.enums import Role


async def _payment_payload(
    member_id: int, *, membership_id: int | None = None, status: str = "paid"
) -> dict:
    return {
        "member_id": member_id,
        "membership_id": membership_id,
        "amount": "50.00",
        "method": "cash",
        "status": status,
    }


async def test_record_and_refund_payment(
    client: AsyncClient, admin_headers, member: dict, membership: dict
) -> None:
    created = await client.post(
        "/api/v1/payments",
        headers=admin_headers,
        json=await _payment_payload(member["id"], membership_id=membership["id"]),
    )
    assert created.status_code == 201
    payment = created.json()
    assert payment["status"] == "paid"
    assert payment["paid_at"] is not None
    assert payment["member"]["id"] == member["id"]

    refunded = await client.post(
        f"/api/v1/payments/{payment['id']}/refund", headers=admin_headers
    )
    assert refunded.status_code == 200
    assert refunded.json()["status"] == "refunded"

    double = await client.post(
        f"/api/v1/payments/{payment['id']}/refund", headers=admin_headers
    )
    assert double.status_code == 400


async def test_pending_payment_can_be_completed(
    client: AsyncClient, admin_headers, member: dict
) -> None:
    created = await client.post(
        "/api/v1/payments",
        headers=admin_headers,
        json=await _payment_payload(member["id"], status="pending"),
    )
    assert created.status_code == 201
    assert created.json()["paid_at"] is None

    completed = await client.post(
        f"/api/v1/payments/{created.json()['id']}/pay", headers=admin_headers
    )
    assert completed.status_code == 200
    assert completed.json()["status"] == "paid"
    assert completed.json()["paid_at"] is not None

    cannot_refund_pending = await client.post(
        f"/api/v1/payments/{created.json()['id']}/refund", headers=admin_headers
    )
    assert cannot_refund_pending.status_code == 200  # paid now, so allowed


async def test_payment_membership_must_match_member(
    client: AsyncClient, admin_headers, membership: dict
) -> None:
    other = await client.post(
        "/api/v1/members",
        headers=admin_headers,
        json={"first_name": "Other", "last_name": "Person", "phone": "09120000020"},
    )
    response = await client.post(
        "/api/v1/payments",
        headers=admin_headers,
        json=await _payment_payload(other.json()["id"], membership_id=membership["id"]),
    )
    assert response.status_code == 400


async def test_finance_permissions(
    client: AsyncClient, make_staff, member: dict
) -> None:
    receptionist = await make_staff(Role.RECEPTIONIST)
    trainer = await make_staff(Role.TRAINER)

    recorded = await client.post(
        "/api/v1/payments",
        headers=receptionist,
        json=await _payment_payload(member["id"]),
    )
    assert recorded.status_code == 201

    refund = await client.post(
        f"/api/v1/payments/{recorded.json()['id']}/refund", headers=receptionist
    )
    assert refund.status_code == 403

    trainer_read = await client.get("/api/v1/payments", headers=trainer)
    assert trainer_read.status_code == 403


async def test_payment_listing(
    client: AsyncClient, admin_headers, member: dict
) -> None:
    await client.post(
        "/api/v1/payments",
        headers=admin_headers,
        json=await _payment_payload(member["id"]),
    )
    await client.post(
        "/api/v1/payments",
        headers=admin_headers,
        json=await _payment_payload(member["id"], status="pending"),
    )

    paid = await client.get("/api/v1/payments?status=paid", headers=admin_headers)
    assert paid.json()["total"] == 1

    by_member = await client.get(
        f"/api/v1/payments?member_id={member['id']}", headers=admin_headers
    )
    assert by_member.json()["total"] == 2


async def test_dashboard_summary(
    client: AsyncClient, admin_headers, member: dict, membership: dict
) -> None:
    await client.post(
        "/api/v1/payments",
        headers=admin_headers,
        json=await _payment_payload(member["id"], membership_id=membership["id"]),
    )
    checkin = await client.post(
        "/api/v1/checkins", headers=admin_headers, json={"member_id": member["id"]}
    )
    assert checkin.status_code == 201

    summary = await client.get("/api/v1/dashboard/summary", headers=admin_headers)
    assert summary.status_code == 200
    body = summary.json()
    assert body["total_members"] == 1
    assert body["active_members"] == 1
    assert body["inactive_members"] == 0
    assert body["active_memberships"] == 1
    assert body["checkins_today"] == 1
    assert body["open_checkins"] == 1
    assert body["revenue_today"] == "50.00"
    assert body["revenue_this_month"] == "50.00"
    assert body["expiring_in_7_days"] == 0
