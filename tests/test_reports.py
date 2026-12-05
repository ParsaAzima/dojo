import csv
import io
import uuid
from datetime import UTC, date, datetime, time, timedelta

from httpx import AsyncClient

from app.core.security import hash_password
from app.core.utils import club_today
from app.models.enums import Role
from app.models.membership import Membership
from app.models.user import User


def _at(day: date, hour: int = 10) -> datetime:
    return datetime.combine(day, time(hour=hour))


async def _member(
    client: AsyncClient,
    headers: dict,
    *,
    phone: str,
    first_name: str = "Report",
    last_name: str = "Member",
    email: str | None = None,
) -> dict:
    payload = {"first_name": first_name, "last_name": last_name, "phone": phone}
    if email is not None:
        payload["email"] = email
    response = await client.post("/api/v1/members", headers=headers, json=payload)
    assert response.status_code == 201, response.text
    return response.json()


async def _plan(client: AsyncClient, headers: dict, *, days: int, name: str) -> dict:
    response = await client.post(
        "/api/v1/plans",
        headers=headers,
        json={"name": name, "duration_days": days, "price": "50.00"},
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _membership(client: AsyncClient, headers: dict, *, member_id: int, plan_id: int) -> dict:
    response = await client.post(
        "/api/v1/memberships",
        headers=headers,
        json={"member_id": member_id, "plan_id": plan_id},
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _payment(
    client: AsyncClient,
    headers: dict,
    *,
    member_id: int,
    amount: str,
    method: str = "cash",
    paid_at: datetime | None = None,
    status: str = "paid",
) -> dict:
    payload = {
        "member_id": member_id,
        "amount": amount,
        "method": method,
        "status": status,
    }
    if paid_at is not None:
        payload["paid_at"] = paid_at.isoformat()
    response = await client.post("/api/v1/payments", headers=headers, json=payload)
    assert response.status_code == 201, response.text
    return response.json()


async def _trainer(session_factory, *, name: str = "Coach Ada") -> int:
    async with session_factory() as session:
        user = User(
            email=f"coach-{uuid.uuid4().hex[:8]}@test.com",
            full_name=name,
            hashed_password=hash_password("coach-pass-123"),
            role=Role.TRAINER,
        )
        session.add(user)
        await session.commit()
        await session.refresh(user)
        return user.id


async def _class(
    client: AsyncClient,
    headers: dict,
    *,
    trainer_id: int | None = None,
    capacity: int = 10,
    name: str = "BJJ Fundamentals",
) -> dict:
    start = (datetime.now(UTC) + timedelta(days=1)).replace(second=0, microsecond=0)
    response = await client.post(
        "/api/v1/classes",
        headers=headers,
        json={
            "name": name,
            "trainer_id": trainer_id,
            "starts_at": start.isoformat(),
            "ends_at": (start + timedelta(hours=1)).isoformat(),
            "capacity": capacity,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _book(client: AsyncClient, headers: dict, *, session_id: int, member_id: int) -> dict:
    response = await client.post(
        f"/api/v1/classes/{session_id}/bookings",
        headers=headers,
        json={"member_id": member_id},
    )
    assert response.status_code == 201, response.text
    return response.json()


# --- Revenue ---------------------------------------------------------------


async def test_revenue_report_groups_by_method_and_period(
    client: AsyncClient, admin_headers
) -> None:
    member = await _member(client, admin_headers, phone="09126000001")
    today = club_today()

    await _payment(
        client,
        admin_headers,
        member_id=member["id"],
        amount="50.00",
        method="cash",
        paid_at=_at(today, 10),
    )
    await _payment(
        client,
        admin_headers,
        member_id=member["id"],
        amount="25.00",
        method="card",
        paid_at=_at(today, 11),
    )
    await _payment(
        client,
        admin_headers,
        member_id=member["id"],
        amount="10.00",
        method="cash",
        paid_at=_at(today - timedelta(days=40), 12),
    )
    # Pending money is not revenue.
    await _payment(
        client,
        admin_headers,
        member_id=member["id"],
        amount="99.00",
        status="pending",
    )

    response = await client.get(
        "/api/v1/reports/revenue"
        f"?date_from={today - timedelta(days=60)}&date_to={today}&group_by=month",
        headers=admin_headers,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["count"] == 3
    assert body["total"] == "85.00"
    assert body["by_method"]["cash"] == "60.00"
    assert body["by_method"]["card"] == "25.00"
    assert body["by_method"]["online"] == "0.00"

    today_bucket = body["buckets"][-1]
    assert today_bucket["period"] == today.strftime("%Y-%m")
    assert today_bucket["count"] == 2
    assert today_bucket["total"] == "75.00"

    daily = await client.get(
        f"/api/v1/reports/revenue?date_from={today}&date_to={today}&group_by=day",
        headers=admin_headers,
    )
    assert daily.json()["buckets"] == [
        {
            "period": today.isoformat(),
            "count": 2,
            "total": "75.00",
            "by_method": {"cash": "50.00", "card": "25.00", "online": "0.00"},
        }
    ]


async def test_revenue_report_rejects_inverted_ranges(client: AsyncClient, admin_headers) -> None:
    today = club_today()
    response = await client.get(
        f"/api/v1/reports/revenue?date_from={today}&date_to={today - timedelta(days=1)}",
        headers=admin_headers,
    )
    assert response.status_code == 400
    assert "date_from" in response.json()["detail"]


# --- Attendance ------------------------------------------------------------


async def _attendance_fixture(client: AsyncClient, admin_headers: dict, session_factory) -> dict:
    trainer_id = await _trainer(session_factory)
    first = await _member(client, admin_headers, phone="09126000011", first_name="Ann")
    second = await _member(client, admin_headers, phone="09126000012", first_name="Bob")
    session = await _class(client, admin_headers, trainer_id=trainer_id, capacity=10)

    first_booking = await _book(
        client, admin_headers, session_id=session["id"], member_id=first["id"]
    )
    second_booking = await _book(
        client, admin_headers, session_id=session["id"], member_id=second["id"]
    )
    await client.post(f"/api/v1/bookings/{first_booking['id']}/attend", headers=admin_headers)
    await client.post(f"/api/v1/bookings/{second_booking['id']}/no-show", headers=admin_headers)
    return {"trainer_id": trainer_id, "session": session, "first": first, "second": second}


def _attendance_window() -> str:
    today = club_today()
    return f"date_from={today}&date_to={today + timedelta(days=2)}"


async def test_attendance_reports_members_classes_and_trainers(
    client: AsyncClient, admin_headers, session_factory
) -> None:
    data = await _attendance_fixture(client, admin_headers, session_factory)
    window = _attendance_window()

    by_member = await client.get(
        f"/api/v1/reports/attendance/members?{window}", headers=admin_headers
    )
    assert by_member.status_code == 200, by_member.text
    member_report = by_member.json()
    assert member_report["attended"] == 1
    assert member_report["no_show"] == 1
    rows = {row["member_name"]: row for row in member_report["rows"]}
    assert rows["Ann Member"]["attended"] == 1
    assert rows["Ann Member"]["attendance_rate"] == 1.0
    assert rows["Bob Member"]["no_show"] == 1
    assert rows["Bob Member"]["attendance_rate"] == 0.0

    by_class = await client.get(
        f"/api/v1/reports/attendance/classes?{window}", headers=admin_headers
    )
    class_report = by_class.json()
    assert class_report["rows"][0]["session_id"] == data["session"]["id"]
    assert class_report["rows"][0]["booked"] == 2
    assert class_report["rows"][0]["attended"] == 1
    assert class_report["rows"][0]["fill_rate"] == 0.2
    assert class_report["rows"][0]["trainer_name"] == "Coach Ada"

    by_trainer = await client.get(
        f"/api/v1/reports/attendance/trainers?{window}", headers=admin_headers
    )
    trainer_report = by_trainer.json()
    assert trainer_report["rows"][0]["trainer_id"] == data["trainer_id"]
    assert trainer_report["rows"][0]["sessions"] == 1
    assert trainer_report["rows"][0]["attended"] == 1
    assert trainer_report["rows"][0]["no_show"] == 1
    assert trainer_report["rows"][0]["average_attendance"] == 1.0


async def test_trainer_utilisation_pairs_booked_seats_with_capacity(
    client: AsyncClient, admin_headers, session_factory
) -> None:
    await _attendance_fixture(client, admin_headers, session_factory)
    window = _attendance_window()

    response = await client.get(
        f"/api/v1/reports/trainers/utilisation?{window}&group_by=day",
        headers=admin_headers,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["sessions"] == 1
    assert body["capacity"] == 10
    assert body["booked"] == 2
    assert body["attended"] == 1
    assert body["utilisation"] == 0.1
    assert body["rows"][0]["trainer_name"] == "Coach Ada"
    # The fixture schedules its class for tomorrow.
    assert body["rows"][0]["period"] == (club_today() + timedelta(days=1)).isoformat()


# --- Memberships -----------------------------------------------------------


async def test_membership_report_lists_expiring_and_churned(
    client: AsyncClient, admin_headers, session_factory
) -> None:
    today = club_today()

    expiring_plan = await _plan(client, admin_headers, days=10, name="Short Plan")
    expiring_member = await _member(client, admin_headers, phone="09126000021")
    await _membership(
        client,
        admin_headers,
        member_id=expiring_member["id"],
        plan_id=expiring_plan["id"],
    )

    lapsed_plan = await _plan(client, admin_headers, days=20, name="Lapsed Plan")
    lapsed_member = await _member(client, admin_headers, phone="09126000022")
    lapsed = await _membership(
        client,
        admin_headers,
        member_id=lapsed_member["id"],
        plan_id=lapsed_plan["id"],
    )
    async with session_factory() as session:
        row = await session.get(Membership, lapsed["id"])
        row.start_date = today - timedelta(days=23)
        row.end_date = today - timedelta(days=3)
        await session.commit()

    response = await client.get(
        "/api/v1/reports/memberships?expiring_days=15&churn_days=30",
        headers=admin_headers,
    )
    assert response.status_code == 200, response.text
    body = response.json()

    assert [row["member_id"] for row in body["expiring"]] == [expiring_member["id"]]
    assert body["expiring"][0]["days_left"] == 10
    assert body["expiring"][0]["plan_name"] == "Short Plan"

    assert [row["member_id"] for row in body["churned"]] == [lapsed_member["id"]]
    assert body["churned"][0]["days_since_expiry"] == 3


# --- CSV exports -----------------------------------------------------------


async def test_csv_exports_stream_rows(client: AsyncClient, admin_headers) -> None:
    today = club_today()
    member = await _member(client, admin_headers, phone="09126000031")
    await _payment(
        client,
        admin_headers,
        member_id=member["id"],
        amount="40.00",
        paid_at=_at(today),
    )

    payments = await client.get(
        f"/api/v1/reports/exports/payments.csv?date_from={today}&date_to={today}",
        headers=admin_headers,
    )
    assert payments.status_code == 200
    assert payments.headers["content-type"].startswith("text/csv")
    assert "attachment" in payments.headers["content-disposition"]
    rows = list(csv.reader(io.StringIO(payments.text)))
    assert rows[0][0] == "id"
    assert len(rows) == 2
    assert rows[1][5] == "40.00"

    revenue = await client.get(
        f"/api/v1/reports/exports/revenue.csv?date_from={today}&date_to={today}",
        headers=admin_headers,
    )
    revenue_rows = list(csv.reader(io.StringIO(revenue.text)))
    assert revenue_rows[0] == ["period", "total", "count", "cash", "card", "online"]
    assert revenue_rows[1][1] == "40.00"
    assert revenue_rows[1][3] == "40.00"

    members = await client.get(
        f"/api/v1/reports/exports/members.csv?date_from={today}&date_to={today}",
        headers=admin_headers,
    )
    assert members.status_code == 200
    member_rows = list(csv.reader(io.StringIO(members.text)))
    assert member_rows[0][0] == "id"
    assert len(member_rows) == 2

    unknown = await client.get("/api/v1/reports/exports/unknown.csv", headers=admin_headers)
    assert unknown.status_code == 404


# --- Reporting access ------------------------------------------------------


async def test_reports_rbac(client: AsyncClient, admin_headers, make_staff) -> None:
    receptionist = await make_staff()
    trainer = await make_staff(Role.TRAINER)

    assert (await client.get("/api/v1/reports/revenue", headers=admin_headers)).status_code == 200
    assert (await client.get("/api/v1/reports/revenue", headers=receptionist)).status_code == 200
    assert (await client.get("/api/v1/reports/revenue", headers=trainer)).status_code == 403
    assert (
        await client.get("/api/v1/reports/attendance/members", headers=trainer)
    ).status_code == 200
    assert (
        await client.get("/api/v1/reports/exports/members.csv", headers=trainer)
    ).status_code == 200
    assert (
        await client.get("/api/v1/reports/exports/payments.csv", headers=trainer)
    ).status_code == 403
    assert (
        await client.get("/api/v1/reports/exports/revenue.csv", headers=receptionist)
    ).status_code == 200
