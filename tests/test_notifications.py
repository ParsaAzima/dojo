from datetime import timedelta

from httpx import AsyncClient
from sqlalchemy import func, select

from app.core.config import settings
from app.core.utils import utcnow
from app.models.enums import NotificationChannel, NotificationStatus
from app.models.notification import Notification
from app.notifications.base import NotificationError
from app.services import notifications as notification_service


async def _make_plan(
    client: AsyncClient, headers: dict, *, days: int, name: str
) -> dict:
    response = await client.post(
        "/api/v1/plans",
        headers=headers,
        json={"name": name, "duration_days": days, "price": "50.00"},
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _make_member(
    client: AsyncClient,
    headers: dict,
    *,
    phone: str,
    email: str | None,
) -> dict:
    payload = {"first_name": "Notify", "last_name": "Member", "phone": phone}
    if email is not None:
        payload["email"] = email
    response = await client.post("/api/v1/members", headers=headers, json=payload)
    assert response.status_code == 201, response.text
    return response.json()


async def _make_membership(
    client: AsyncClient, headers: dict, *, member_id: int, plan_id: int
) -> dict:
    response = await client.post(
        "/api/v1/memberships",
        headers=headers,
        json={"member_id": member_id, "plan_id": plan_id},
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _notifications(session_factory, template: str | None = None) -> list[Notification]:
    async with session_factory() as session:
        query = select(Notification)
        if template is not None:
            query = query.where(Notification.template == template)
        return list((await session.execute(query.order_by(Notification.id))).scalars())


async def test_expiry_reminders_cover_windows_and_are_idempotent(
    client: AsyncClient, admin_headers, session_factory
) -> None:
    for index, days in enumerate((7, 3, 1)):
        plan = await _make_plan(client, admin_headers, days=days, name=f"Plan {days}")
        member = await _make_member(
            client,
            admin_headers,
            phone=f"0912300000{index}",
            email=f"window{days}@example.com",
        )
        await _make_membership(
            client, admin_headers, member_id=member["id"], plan_id=plan["id"]
        )

    async with session_factory() as session:
        assert await notification_service.enqueue_membership_reminders(session) == 3

    # Running the daily job again must not duplicate reminders.
    async with session_factory() as session:
        assert await notification_service.enqueue_membership_reminders(session) == 0

    rows = await _notifications(session_factory, "membership_expiry")
    assert len(rows) == 3
    assert {row.dedupe_key.split(":")[-1] for row in rows} == {"7", "3", "1"}
    assert all(
        row.dedupe_key.startswith("membership-expiry:") for row in rows
    )
    assert all(row.channel is NotificationChannel.SMS for row in rows)
    assert all("day(s)" in row.body for row in rows)


async def test_reminders_follow_channel_priority(
    client: AsyncClient, admin_headers, session_factory, monkeypatch
) -> None:
    plan = await _make_plan(client, admin_headers, days=7, name="Priority Plan")
    member = await _make_member(
        client,
        admin_headers,
        phone="09123111111",
        email="priority@example.com",
    )
    await _make_membership(
        client, admin_headers, member_id=member["id"], plan_id=plan["id"]
    )

    monkeypatch.setattr(settings, "notification_channel_priority", ["email", "sms"])
    monkeypatch.setattr(settings, "notifications_enabled", True)

    async with session_factory() as session:
        assert await notification_service.enqueue_membership_reminders(session) == 1

    rows = await _notifications(session_factory, "membership_expiry")
    assert len(rows) == 1
    assert rows[0].channel is NotificationChannel.EMAIL
    assert rows[0].recipient == "priority@example.com"
    assert rows[0].subject


async def test_reminders_skip_members_without_a_usable_channel(
    client: AsyncClient, admin_headers, session_factory, monkeypatch
) -> None:
    plan = await _make_plan(client, admin_headers, days=7, name="SMS Only Plan")
    member = await _make_member(
        client, admin_headers, phone="09123222222", email=None
    )
    await _make_membership(
        client, admin_headers, member_id=member["id"], plan_id=plan["id"]
    )

    # Email is the only allowed channel, but this member has no email address.
    monkeypatch.setattr(settings, "notification_channel_priority", ["email"])

    async with session_factory() as session:
        assert await notification_service.enqueue_membership_reminders(session) == 0

    assert await _notifications(session_factory) == []


async def test_delivery_marks_notifications_sent(
    client: AsyncClient, admin_headers, session_factory
) -> None:
    plan = await _make_plan(client, admin_headers, days=7, name="Delivery Plan")
    member = await _make_member(
        client, admin_headers, phone="09123333333", email="delivery@example.com"
    )
    await _make_membership(
        client, admin_headers, member_id=member["id"], plan_id=plan["id"]
    )

    async with session_factory() as session:
        await notification_service.enqueue_membership_reminders(session)
        report = await notification_service.deliver_pending(session)

    assert report.sent == 1
    assert report.failed == 0

    rows = await _notifications(session_factory, "membership_expiry")
    assert rows[0].status is NotificationStatus.SENT
    assert rows[0].attempts == 1
    assert rows[0].sent_at is not None
    assert rows[0].provider_message_id.startswith("console-")


async def test_failures_retry_with_backoff_then_mark_failed(
    client: AsyncClient, admin_headers, session_factory, monkeypatch
) -> None:
    plan = await _make_plan(client, admin_headers, days=7, name="Failure Plan")
    member = await _make_member(
        client, admin_headers, phone="09123444444", email="failure@example.com"
    )
    await _make_membership(
        client, admin_headers, member_id=member["id"], plan_id=plan["id"]
    )

    class FailingSender:
        async def send(self, _message):
            raise NotificationError("provider down")

    monkeypatch.setattr(
        notification_service, "get_sender", lambda _channel: FailingSender()
    )

    async with session_factory() as session:
        await notification_service.enqueue_membership_reminders(session)
        start = utcnow()
        first = await notification_service.deliver_pending(session, now=start)
        assert first.failed == 1

        rows = await _notifications(session_factory, "membership_expiry")
        assert rows[0].status is NotificationStatus.PENDING
        assert rows[0].attempts == 1
        assert rows[0].scheduled_at > start

        assert (
            await notification_service.deliver_pending(
                session, now=start + timedelta(minutes=10)
            )
        ).failed == 1
        assert (
            await notification_service.deliver_pending(
                session, now=start + timedelta(hours=1)
            )
        ).failed == 1

    rows = await _notifications(session_factory, "membership_expiry")
    assert rows[0].status is NotificationStatus.FAILED
    assert rows[0].attempts == settings.notification_max_attempts
    assert "provider down" in (rows[0].last_error or "")

    # A manual retry puts it back in the queue with a clean slate.
    async with session_factory() as session:
        notification = (
            await session.execute(select(Notification))
        ).scalar_one()
        await notification_service.retry_notification(session, notification)

    rows = await _notifications(session_factory, "membership_expiry")
    assert rows[0].status is NotificationStatus.PENDING
    assert rows[0].attempts == 0
    assert rows[0].last_error is None


async def test_pending_payment_reminders_are_deduplicated(
    client: AsyncClient, admin_headers, session_factory, monkeypatch
) -> None:
    member = await _make_member(
        client, admin_headers, phone="09123555555", email="unpaid@example.com"
    )
    payment = await client.post(
        "/api/v1/payments",
        headers=admin_headers,
        json={
            "member_id": member["id"],
            "amount": "25.00",
            "method": "cash",
            "status": "pending",
        },
    )
    assert payment.status_code == 201, payment.text

    monkeypatch.setattr(settings, "payment_reminder_after_days", 0)

    async with session_factory() as session:
        assert await notification_service.enqueue_payment_reminders(session) == 1
        assert await notification_service.enqueue_payment_reminders(session) == 0

    rows = await _notifications(session_factory, "payment_pending")
    assert len(rows) == 1
    assert f"#{payment.json()['id']}" in rows[0].body
    assert "25.00" in rows[0].body


async def test_welcome_message_dedupe_key(
    client: AsyncClient, admin_headers, membership: dict, session_factory
) -> None:
    member_id = membership["member_id"]

    await client.post(
        "/api/v1/checkins", headers=admin_headers, json={"member_id": member_id}
    )
    listing = await client.get(
        f"/api/v1/checkins?member_id={member_id}", headers=admin_headers
    )
    checkin_id = listing.json()["items"][0]["id"]
    await client.post(
        f"/api/v1/checkins/{checkin_id}/checkout", headers=admin_headers
    )
    await client.post(
        "/api/v1/checkins", headers=admin_headers, json={"member_id": member_id}
    )

    rows = await _notifications(session_factory, "welcome")
    assert len(rows) == 1
    assert rows[0].dedupe_key == f"welcome:{member_id}"


async def test_pipeline_generates_and_delivers(
    client: AsyncClient, admin_headers, session_factory
) -> None:
    plan = await _make_plan(client, admin_headers, days=7, name="Pipeline Plan")
    member = await _make_member(
        client, admin_headers, phone="09123666666", email="pipeline@example.com"
    )
    await _make_membership(
        client, admin_headers, member_id=member["id"], plan_id=plan["id"]
    )

    async with session_factory() as session:
        report = await notification_service.run_pipeline(session)

    assert report.membership_reminders == 1
    assert report.payment_reminders == 0
    assert report.delivered == 1
    assert report.failed == 0

    async with session_factory() as session:
        sent = await session.scalar(
            select(func.count())
            .select_from(Notification)
            .where(Notification.status == NotificationStatus.SENT)
        )
    assert sent == 1


async def test_disabled_notifications_enqueue_nothing(
    client: AsyncClient, admin_headers, session_factory, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "notifications_enabled", False)

    async with session_factory() as session:
        result = await notification_service.enqueue(
            session,
            channel=NotificationChannel.SMS,
            recipient="09120000000",
            body="hello",
            template="test",
        )
        assert result is None
        report = await notification_service.deliver_pending(session)
        assert report.sent == 0

    assert await _notifications(session_factory) == []
