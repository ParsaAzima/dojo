from httpx import AsyncClient

from app.models.enums import Role


async def _payment(client: AsyncClient, headers: dict, member_id: int) -> dict:
    response = await client.post(
        "/api/v1/payments",
        headers=headers,
        json={
            "member_id": member_id,
            "amount": "25.00",
            "method": "cash",
            "status": "paid",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _logs(client: AsyncClient, headers: dict, query: str = "") -> list[dict]:
    response = await client.get(f"/api/v1/audit-logs{query}", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()["items"]


async def test_refund_is_audited(
    client: AsyncClient, admin, admin_headers, member: dict
) -> None:
    payment = await _payment(client, admin_headers, member["id"])
    await client.post(f"/api/v1/payments/{payment['id']}/refund", headers=admin_headers)

    logs = await _logs(client, admin_headers, "?action=payment.refund")
    assert len(logs) == 1
    entry = logs[0]
    assert entry["actor_id"] == admin.id
    assert entry["entity_type"] == "payment"
    assert entry["entity_id"] == str(payment["id"])
    assert entry["ip_address"] == "127.0.0.1"
    assert "25.00" in entry["detail"]


async def test_member_and_plan_lifecycle_is_audited(
    client: AsyncClient, admin_headers, member: dict, plan: dict
) -> None:
    patched = await client.patch(
        f"/api/v1/members/{member['id']}",
        headers=admin_headers,
        json={"status": "inactive"},
    )
    assert patched.status_code == 200

    await client.delete(f"/api/v1/plans/{plan['id']}", headers=admin_headers)

    status_logs = await _logs(client, admin_headers, "?action=member.status_changed")
    assert status_logs[0]["detail"] == "active -> inactive"

    plan_logs = await _logs(client, admin_headers, "?action=plan.deactivated")
    assert plan_logs[0]["entity_id"] == str(plan["id"])


async def test_member_soft_delete_is_audited(
    client: AsyncClient, admin_headers, member: dict
) -> None:
    await client.delete(f"/api/v1/members/{member['id']}", headers=admin_headers)
    logs = await _logs(client, admin_headers, "?action=member.deactivated")
    assert len(logs) == 1
    assert logs[0]["entity_type"] == "member"


async def test_staff_role_and_status_changes_are_audited(
    client: AsyncClient, admin_headers
) -> None:
    created = await client.post(
        "/api/v1/users",
        headers=admin_headers,
        json={
            "email": "audit-staff@test.com",
            "full_name": "Audit Staff",
            "password": "password123",
            "role": "receptionist",
        },
    )
    user_id = created.json()["id"]

    await client.patch(
        f"/api/v1/users/{user_id}", headers=admin_headers, json={"role": "trainer"}
    )
    await client.patch(
        f"/api/v1/users/{user_id}", headers=admin_headers, json={"is_active": False}
    )

    role_logs = await _logs(client, admin_headers, "?action=user.role_changed")
    assert role_logs[0]["detail"] == "receptionist -> trainer"

    status_logs = await _logs(client, admin_headers, "?action=user.status_changed")
    assert status_logs[0]["detail"] == "deactivated"

    created_logs = await _logs(client, admin_headers, "?action=user.create")
    assert created_logs[0]["entity_id"] == str(user_id)


async def test_membership_and_class_cancellation_are_audited(
    client: AsyncClient, admin_headers, membership: dict
) -> None:
    await client.post(
        f"/api/v1/memberships/{membership['id']}/cancel", headers=admin_headers
    )

    future = "2030-01-01T10:00:00"
    session = await client.post(
        "/api/v1/classes",
        headers=admin_headers,
        json={
            "name": "Audit Class",
            "starts_at": future,
            "ends_at": "2030-01-01T11:00:00",
            "capacity": 5,
        },
    )
    await client.delete(
        f"/api/v1/classes/{session.json()['id']}", headers=admin_headers
    )

    membership_logs = await _logs(client, admin_headers, "?action=membership.cancel")
    assert membership_logs[0]["entity_id"] == str(membership["id"])

    class_logs = await _logs(client, admin_headers, "?action=class.cancel")
    assert class_logs[0]["entity_type"] == "class"


async def test_audit_log_filters_and_pagination(
    client: AsyncClient, admin, admin_headers, member: dict
) -> None:
    member_ids = [member["id"]]
    for index in range(2):
        created = await client.post(
            "/api/v1/members",
            headers=admin_headers,
            json={
                "first_name": f"Audit{index}",
                "last_name": "Member",
                "phone": f"0912222000{index}",
            },
        )
        member_ids.append(created.json()["id"])

    for member_id in member_ids:
        await client.delete(f"/api/v1/members/{member_id}", headers=admin_headers)

    all_logs = await client.get("/api/v1/audit-logs?limit=2", headers=admin_headers)
    assert all_logs.status_code == 200
    body = all_logs.json()
    assert body["total"] == 3
    assert len(body["items"]) == 2

    by_actor = await _logs(client, admin_headers, f"?actor_id={admin.id}")
    assert len(by_actor) == 3

    by_entity = await _logs(
        client, admin_headers, f"?entity_type=member&entity_id={member['id']}"
    )
    assert len(by_entity) == 1

    none = await _logs(client, admin_headers, "?action=does.not.exist")
    assert none == []


async def test_audit_logs_are_admin_only(client: AsyncClient, make_staff) -> None:
    trainer = await make_staff(Role.TRAINER)
    receptionist = await make_staff(Role.RECEPTIONIST)

    assert (
        await client.get("/api/v1/audit-logs", headers=trainer)
    ).status_code == 403
    assert (
        await client.get("/api/v1/audit-logs", headers=receptionist)
    ).status_code == 403
