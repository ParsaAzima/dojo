from datetime import UTC, date, datetime, time, timedelta

from httpx import AsyncClient


def _future(hours: int = 24) -> datetime:
    return (datetime.now(UTC) + timedelta(hours=hours)).replace(second=0, microsecond=0)


async def _class(client: AsyncClient, headers: dict, **extra) -> dict:
    start = extra.pop("start", _future())
    response = await client.post(
        "/api/v1/classes",
        headers=headers,
        json={
            "name": extra.pop("name", "Guards Class"),
            "starts_at": start.isoformat(),
            "ends_at": (start + timedelta(hours=1)).isoformat(),
            "capacity": extra.pop("capacity", 5),
            **extra,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _trainer(client: AsyncClient, headers: dict, email: str) -> dict:
    response = await client.post(
        "/api/v1/users",
        headers=headers,
        json={
            "email": email,
            "full_name": "Guard Trainer",
            "password": "password123",
            "role": "trainer",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _login(client: AsyncClient, email: str) -> dict:
    response = await client.post(
        "/api/v1/auth/login", json={"email": email, "password": "password123"}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


async def test_class_and_booking_guards(
    client: AsyncClient, admin_headers, member: dict, make_staff
) -> None:
    assert (await client.get("/api/v1/classes/9999", headers=admin_headers)).status_code == 404
    assert (
        await client.patch("/api/v1/classes/9999", headers=admin_headers, json={"capacity": 2})
    ).status_code == 404
    assert (await client.delete("/api/v1/classes/9999", headers=admin_headers)).status_code == 404

    session = await _class(client, admin_headers)
    receptionist_headers = await make_staff()
    me = await client.get("/api/v1/auth/me", headers=receptionist_headers)

    not_trainer = await client.patch(
        f"/api/v1/classes/{session['id']}",
        headers=admin_headers,
        json={"trainer_id": me.json()["id"]},
    )
    assert not_trainer.status_code == 400

    missing_trainer = await client.patch(
        f"/api/v1/classes/{session['id']}",
        headers=admin_headers,
        json={"trainer_id": 9999},
    )
    assert missing_trainer.status_code == 404

    inverted = await client.patch(
        f"/api/v1/classes/{session['id']}",
        headers=admin_headers,
        json={"ends_at": session["starts_at"]},
    )
    assert inverted.status_code == 400

    listed = await client.get(
        f"/api/v1/classes?upcoming=true&trainer_id=9999&from_date={date.today()}"
        f"&to_date={date.today() + timedelta(days=1)}",
        headers=admin_headers,
    )
    assert listed.json()["total"] == 0

    all_classes = await client.get("/api/v1/classes?include_cancelled=true", headers=admin_headers)
    assert all_classes.json()["total"] >= 1

    booking = await client.post(
        f"/api/v1/classes/{session['id']}/bookings",
        headers=admin_headers,
        json={"member_id": member["id"]},
    )
    assert booking.status_code == 201
    booking_id = booking.json()["id"]

    assert (
        await client.post("/api/v1/bookings/9999/cancel", headers=admin_headers)
    ).status_code == 404
    assert (
        await client.post("/api/v1/bookings/9999/attend", headers=admin_headers)
    ).status_code == 404
    assert (
        await client.post("/api/v1/bookings/9999/no-show", headers=admin_headers)
    ).status_code == 404

    no_show = await client.post(f"/api/v1/bookings/{booking_id}/no-show", headers=admin_headers)
    assert no_show.status_code == 200
    assert no_show.json()["status"] == "no_show"

    cannot_attend = await client.post(
        f"/api/v1/bookings/{booking_id}/attend", headers=admin_headers
    )
    assert cannot_attend.status_code == 400

    filtered = await client.get(
        f"/api/v1/bookings?member_id={member['id']}&session_id={session['id']}&status=no_show",
        headers=admin_headers,
    )
    assert filtered.json()["total"] == 1

    cancelled = await client.delete(f"/api/v1/classes/{session['id']}", headers=admin_headers)
    assert cancelled.status_code == 200
    again = await client.delete(f"/api/v1/classes/{session['id']}", headers=admin_headers)
    assert again.status_code == 200


async def test_waitlist_guards(client: AsyncClient, admin_headers, member: dict) -> None:
    cancelled_class = await _class(client, admin_headers, name="Cancelled")
    await client.delete(f"/api/v1/classes/{cancelled_class['id']}", headers=admin_headers)
    on_cancelled = await client.post(
        f"/api/v1/classes/{cancelled_class['id']}/waitlist",
        headers=admin_headers,
        json={"member_id": member["id"]},
    )
    assert on_cancelled.status_code == 400

    started = await _class(client, admin_headers, name="Started", start=_future(hours=-2))
    on_started = await client.post(
        f"/api/v1/classes/{started['id']}/waitlist",
        headers=admin_headers,
        json={"member_id": member["id"]},
    )
    assert on_started.status_code == 400

    full = await _class(client, admin_headers, name="Full", capacity=1)
    await client.post(
        f"/api/v1/classes/{full['id']}/bookings",
        headers=admin_headers,
        json={"member_id": member["id"]},
    )
    inactive = await client.post(
        "/api/v1/members",
        headers=admin_headers,
        json={"first_name": "Inactive", "last_name": "Queue", "phone": "09130000001"},
    )
    await client.delete(f"/api/v1/members/{inactive.json()['id']}", headers=admin_headers)
    blocked = await client.post(
        f"/api/v1/classes/{full['id']}/waitlist",
        headers=admin_headers,
        json={"member_id": inactive.json()["id"]},
    )
    assert blocked.status_code == 400

    other = await _class(client, admin_headers, name="Other")
    entry = await client.post(
        f"/api/v1/classes/{other['id']}/waitlist",
        headers=admin_headers,
        json={"member_id": member["id"]},
    )
    assert entry.status_code == 409  # free seats

    missing = await client.delete(
        f"/api/v1/classes/{full['id']}/waitlist/9999", headers=admin_headers
    )
    assert missing.status_code == 404


async def test_checkin_and_payment_guards(
    client: AsyncClient, admin_headers, member: dict, plan: dict
) -> None:
    assert (
        await client.post("/api/v1/checkins", headers=admin_headers, json={"member_id": 9999})
    ).status_code == 404
    assert (await client.get("/api/v1/checkins/9999", headers=admin_headers)).status_code == 404
    assert (
        await client.post("/api/v1/checkins/9999/checkout", headers=admin_headers)
    ).status_code == 404

    no_membership = await client.post(
        "/api/v1/checkins", headers=admin_headers, json={"member_id": member["id"]}
    )
    assert no_membership.status_code == 403

    inactive = await client.post(
        "/api/v1/members",
        headers=admin_headers,
        json={"first_name": "Inactive", "last_name": "Visit", "phone": "09130000002"},
    )
    await client.delete(f"/api/v1/members/{inactive.json()['id']}", headers=admin_headers)
    inactive_checkin = await client.post(
        "/api/v1/checkins",
        headers=admin_headers,
        json={"member_id": inactive.json()["id"]},
    )
    assert inactive_checkin.status_code == 400

    await client.post(
        "/api/v1/memberships",
        headers=admin_headers,
        json={"member_id": member["id"], "plan_id": plan["id"]},
    )
    checkin = await client.post(
        "/api/v1/checkins", headers=admin_headers, json={"member_id": member["id"]}
    )
    assert checkin.status_code == 201
    duplicate = await client.post(
        "/api/v1/checkins", headers=admin_headers, json={"member_id": member["id"]}
    )
    assert duplicate.status_code == 409

    open_visits = await client.get(
        f"/api/v1/checkins?member_id={member['id']}&open_only=true",
        headers=admin_headers,
    )
    assert open_visits.json()["total"] == 1

    checkout = await client.post(
        f"/api/v1/checkins/{checkin.json()['id']}/checkout", headers=admin_headers
    )
    assert checkout.status_code == 200
    double_checkout = await client.post(
        f"/api/v1/checkins/{checkin.json()['id']}/checkout", headers=admin_headers
    )
    assert double_checkout.status_code == 400

    assert (await client.get("/api/v1/payments/9999", headers=admin_headers)).status_code == 404
    assert (
        await client.post("/api/v1/payments/9999/pay", headers=admin_headers)
    ).status_code == 404
    assert (
        await client.post("/api/v1/payments/9999/refund", headers=admin_headers)
    ).status_code == 404

    paid = await client.post(
        "/api/v1/payments",
        headers=admin_headers,
        json={"member_id": member["id"], "amount": "30.00", "method": "card"},
    )
    assert paid.status_code == 201
    cannot_pay = await client.post(
        f"/api/v1/payments/{paid.json()['id']}/pay", headers=admin_headers
    )
    assert cannot_pay.status_code == 400

    refunded = await client.post(
        f"/api/v1/payments/{paid.json()['id']}/refund", headers=admin_headers
    )
    assert refunded.status_code == 200
    refund_again = await client.post(
        f"/api/v1/payments/{paid.json()['id']}/refund", headers=admin_headers
    )
    assert refund_again.status_code == 400

    pending = await client.post(
        "/api/v1/payments",
        headers=admin_headers,
        json={
            "member_id": member["id"],
            "amount": "15.00",
            "method": "online",
            "status": "pending",
        },
    )
    assert pending.status_code == 201
    refund_pending = await client.post(
        f"/api/v1/payments/{pending.json()['id']}/refund", headers=admin_headers
    )
    assert refund_pending.status_code == 400
    completed = await client.post(
        f"/api/v1/payments/{pending.json()['id']}/pay", headers=admin_headers
    )
    assert completed.status_code == 200

    today = date.today()
    filtered = await client.get(
        f"/api/v1/payments?method=online&member_id={member['id']}"
        f"&from_date={today}&to_date={today}&status=paid",
        headers=admin_headers,
    )
    assert filtered.json()["total"] == 1

    other_member = await client.post(
        "/api/v1/members",
        headers=admin_headers,
        json={"first_name": "Other", "last_name": "Payer", "phone": "09130000003"},
    )
    other_membership = await client.post(
        "/api/v1/memberships",
        headers=admin_headers,
        json={"member_id": other_member.json()["id"], "plan_id": plan["id"]},
    )
    assert other_membership.status_code == 201
    wrong_owner = await client.post(
        "/api/v1/payments",
        headers=admin_headers,
        json={
            "member_id": member["id"],
            "membership_id": other_membership.json()["id"],
            "amount": "10.00",
            "method": "cash",
        },
    )
    assert wrong_owner.status_code == 400

    audit = await client.get("/api/v1/audit-logs?action=payment.refund", headers=admin_headers)
    assert audit.json()["total"] == 1


async def test_template_and_dashboard_guards(
    client: AsyncClient, admin_headers, make_staff
) -> None:
    assert (
        await client.get("/api/v1/class-templates/9999", headers=admin_headers)
    ).status_code == 404
    assert (
        await client.patch(
            "/api/v1/class-templates/9999", headers=admin_headers, json={"capacity": 2}
        )
    ).status_code == 404

    today = date.today()
    created = await client.post(
        "/api/v1/class-templates",
        headers=admin_headers,
        json={
            "name": "Guarded Template",
            "weekday": (today.weekday() + 1) % 7,
            "start_time": "10:00:00",
            "duration_minutes": 60,
            "capacity": 6,
            "starts_on": today.isoformat(),
        },
    )
    assert created.status_code == 201
    template_id = created.json()["id"]

    inverted = await client.patch(
        f"/api/v1/class-templates/{template_id}",
        headers=admin_headers,
        json={"ends_on": (today - timedelta(days=1)).isoformat()},
    )
    assert inverted.status_code == 400

    receptionist_headers = await make_staff()
    receptionist = await client.get("/api/v1/auth/me", headers=receptionist_headers)
    not_trainer = await client.patch(
        f"/api/v1/class-templates/{template_id}",
        headers=admin_headers,
        json={"trainer_id": receptionist.json()["id"]},
    )
    assert not_trainer.status_code == 400

    assert (
        await client.patch(
            f"/api/v1/class-templates/{template_id}",
            headers=admin_headers,
            json={"trainer_id": 9999},
        )
    ).status_code == 404

    assert (
        await client.get(
            f"/api/v1/dashboard/summary?date_from={today}&date_to={today - timedelta(days=1)}",
            headers=admin_headers,
        )
    ).status_code == 400
    assert (
        await client.get(
            f"/api/v1/dashboard/summary?date_from={today + timedelta(days=3)}",
            headers=admin_headers,
        )
    ).status_code == 400


async def test_private_session_guards(client: AsyncClient, admin_headers, member: dict) -> None:
    trainer = await _trainer(client, admin_headers, "guard-trainer@test.com")
    other_trainer = await _trainer(client, admin_headers, "other-trainer@test.com")

    assert (
        await client.get(f"/api/v1/trainers/{trainer['id']}/availability", headers=admin_headers)
    ).status_code == 200
    assert (
        await client.get("/api/v1/trainers/9999/availability", headers=admin_headers)
    ).status_code == 404

    slot = await client.post(
        f"/api/v1/trainers/{trainer['id']}/availability",
        headers=admin_headers,
        json={"weekday": 0, "start_time": "09:00:00", "end_time": "12:00:00"},
    )
    assert slot.status_code == 201
    assert (
        await client.delete(
            f"/api/v1/trainers/{trainer['id']}/availability/9999",
            headers=admin_headers,
        )
    ).status_code == 404

    trainer_headers = await _login(client, "guard-trainer@test.com")
    own = await client.post(
        f"/api/v1/trainers/{trainer['id']}/availability",
        headers=trainer_headers,
        json={"weekday": 1, "start_time": "09:00:00", "end_time": "10:00:00"},
    )
    assert own.status_code == 201
    cross = await client.post(
        f"/api/v1/trainers/{other_trainer['id']}/availability",
        headers=trainer_headers,
        json={"weekday": 2, "start_time": "09:00:00", "end_time": "10:00:00"},
    )
    assert cross.status_code == 403

    assert (
        await client.get("/api/v1/private-sessions/9999", headers=admin_headers)
    ).status_code == 404
    assert (
        await client.post("/api/v1/private-sessions/9999/cancel", headers=admin_headers)
    ).status_code == 404
    assert (
        await client.post("/api/v1/private-sessions/9999/complete", headers=admin_headers)
    ).status_code == 404

    await client.delete(f"/api/v1/members/{member['id']}", headers=admin_headers)
    monday = today_next(0)
    inactive = await client.post(
        "/api/v1/private-sessions",
        headers=admin_headers,
        json={
            "trainer_id": trainer["id"],
            "member_id": member["id"],
            "starts_at": datetime.combine(monday, time(9, 30)).isoformat(),
            "ends_at": datetime.combine(monday, time(10, 30)).isoformat(),
        },
    )
    assert inactive.status_code == 400

    empty = await client.get(
        "/api/v1/private-sessions?status=completed&trainer_id=9999",
        headers=admin_headers,
    )
    assert empty.json()["total"] == 0


def today_next(weekday: int) -> date:
    today = datetime.now(UTC).date()
    return today + timedelta(days=(weekday - today.weekday()) % 7 or 7)
