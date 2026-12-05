from httpx import AsyncClient

from app.core.utils import utcnow
from app.models.enums import NotificationChannel, NotificationStatus, Role
from app.models.notification import Notification


async def _member_account(
    client: AsyncClient,
    admin_headers: dict,
    *,
    email: str = "inbox@example.com",
    phone: str = "09124000000",
) -> dict:
    created = await client.post(
        "/api/v1/members",
        headers=admin_headers,
        json={
            "first_name": "Inbox",
            "last_name": "Member",
            "phone": phone,
            "email": email,
        },
    )
    assert created.status_code == 201, created.text
    member = created.json()

    invited = await client.post(
        f"/api/v1/members/{member['id']}/invite", headers=admin_headers
    )
    accepted = await client.post(
        "/api/v1/auth/accept-invite",
        json={"token": invited.json()["token"], "password": "member-pass-123"},
    )
    assert accepted.status_code == 200, accepted.text
    return {
        "member": member,
        "headers": {"Authorization": f"Bearer {accepted.json()['access_token']}"},
    }


async def _upcoming_membership(
    client: AsyncClient, admin_headers: dict, *, days: int, suffix: str
) -> dict:
    plan = await client.post(
        "/api/v1/plans",
        headers=admin_headers,
        json={"name": f"Plan {suffix}", "duration_days": days, "price": "50.00"},
    )
    assert plan.status_code == 201, plan.text

    member = await client.post(
        "/api/v1/members",
        headers=admin_headers,
        json={
            "first_name": "Run",
            "last_name": "Member",
            "phone": f"09124{suffix:0>6}",
            "email": f"run{suffix}@example.com",
        },
    )
    assert member.status_code == 201, member.text

    membership = await client.post(
        "/api/v1/memberships",
        headers=admin_headers,
        json={"member_id": member.json()["id"], "plan_id": plan.json()["id"]},
    )
    assert membership.status_code == 201, membership.text
    return membership.json()


async def test_admin_can_run_the_pipeline_and_read_history(
    client: AsyncClient, admin_headers
) -> None:
    await _upcoming_membership(client, admin_headers, days=7, suffix="100")

    run = await client.post("/api/v1/notifications/run", headers=admin_headers)
    assert run.status_code == 200, run.text
    assert run.json()["membership_reminders"] == 1
    assert run.json()["delivered"] == 1

    history = await client.get("/api/v1/notifications", headers=admin_headers)
    assert history.status_code == 200
    assert history.json()["total"] == 1
    item = history.json()["items"][0]
    assert item["status"] == "sent"
    assert item["channel"] == "sms"
    assert item["template"] == "membership_expiry"

    filtered = await client.get(
        "/api/v1/notifications?status=failed", headers=admin_headers
    )
    assert filtered.json()["total"] == 0

    detail = await client.get(
        f"/api/v1/notifications/{item['id']}", headers=admin_headers
    )
    assert detail.status_code == 200
    assert detail.json()["id"] == item["id"]

    audit = await client.get(
        "/api/v1/audit-logs?action=notification.run", headers=admin_headers
    )
    assert audit.json()["total"] == 1


async def test_notification_rbac(
    client: AsyncClient, admin_headers, make_staff
) -> None:
    receptionist = await make_staff()
    trainer = await make_staff(Role.TRAINER)

    assert (
        await client.get("/api/v1/notifications", headers=receptionist)
    ).status_code == 200
    assert (
        await client.get("/api/v1/notifications", headers=trainer)
    ).status_code == 403
    assert (
        await client.post("/api/v1/notifications/run", headers=receptionist)
    ).status_code == 403


async def test_retry_resets_a_failed_notification(
    client: AsyncClient, admin_headers, make_staff, session_factory
) -> None:
    async with session_factory() as session:
        failed = Notification(
            channel=NotificationChannel.SMS,
            recipient="09125000000",
            body="failed body",
            template="manual",
            status=NotificationStatus.FAILED,
            attempts=3,
            last_error="provider down",
            scheduled_at=utcnow(),
        )
        sent = Notification(
            channel=NotificationChannel.SMS,
            recipient="09125000001",
            body="sent body",
            template="manual",
            status=NotificationStatus.SENT,
            attempts=1,
            scheduled_at=utcnow(),
            sent_at=utcnow(),
        )
        session.add_all([failed, sent])
        await session.commit()
        failed_id, sent_id = failed.id, sent.id

    receptionist = await make_staff()
    assert (
        await client.post(
            f"/api/v1/notifications/{failed_id}/retry", headers=receptionist
        )
    ).status_code == 403

    retried = await client.post(
        f"/api/v1/notifications/{failed_id}/retry", headers=admin_headers
    )
    assert retried.status_code == 200, retried.text
    assert retried.json()["status"] == "pending"
    assert retried.json()["attempts"] == 0
    assert retried.json()["last_error"] is None

    rejected = await client.post(
        f"/api/v1/notifications/{sent_id}/retry", headers=admin_headers
    )
    assert rejected.status_code == 400

    missing = await client.post(
        "/api/v1/notifications/9999/retry", headers=admin_headers
    )
    assert missing.status_code == 404


async def test_member_sees_only_their_own_notifications(
    client: AsyncClient, admin_headers, session_factory
) -> None:
    first = await _member_account(client, admin_headers)
    second = await _member_account(
        client, admin_headers, email="other-inbox@example.com", phone="09124000002"
    )

    async with session_factory() as session:
        for account, body in ((first, "first body"), (second, "second body")):
            session.add(
                Notification(
                    member_id=account["member"]["id"],
                    channel=NotificationChannel.SMS,
                    recipient=account["member"]["phone"],
                    body=body,
                    template="manual",
                    status=NotificationStatus.SENT,
                    attempts=1,
                    scheduled_at=utcnow(),
                    sent_at=utcnow(),
                    provider_message_id="provider-id",
                )
            )
        await session.commit()

    inbox = await client.get("/api/v1/me/notifications", headers=first["headers"])
    assert inbox.status_code == 200
    assert inbox.json()["total"] == 1
    item = inbox.json()["items"][0]
    assert item["body"] == "first body"
    assert "last_error" not in item
    assert "provider_message_id" not in item
    assert "attempts" not in item

    assert (
        await client.get("/api/v1/notifications", headers=first["headers"])
    ).status_code == 403
