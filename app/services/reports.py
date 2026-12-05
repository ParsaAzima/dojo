"""Reporting queries and CSV row generators.

Aggregates are computed in Python from a single range query per report: the MVP
dataset is small, the logic stays portable across SQLite and Postgres, and the
raw-row exports page through the database so large ranges are not buffered.
"""

import csv
import io
from collections.abc import AsyncIterator
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import cast

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.utils import club_today
from app.models.checkin import CheckIn
from app.models.enums import (
    BookingStatus,
    MembershipStatus,
    PaymentMethod,
    PaymentStatus,
)
from app.models.gym_class import ClassSession
from app.models.member import Member
from app.models.membership import Membership
from app.models.payment import Payment
from app.models.user import User
from app.schemas.report import (
    AttendanceClassReport,
    AttendanceClassRow,
    AttendanceMemberReport,
    AttendanceMemberRow,
    ChurnedMemberRow,
    ExpiringMembershipRow,
    GroupBy,
    MembershipReport,
    RevenueBucket,
    RevenueReport,
    TrainerAttendanceReport,
    TrainerAttendanceRow,
    TrainerUtilisationReport,
    TrainerUtilisationRow,
)
from app.services.memberships import expire_stale_memberships

ZERO = Decimal("0.00")
COUNTED_BOOKING_STATUSES = (
    BookingStatus.BOOKED,
    BookingStatus.ATTENDED,
    BookingStatus.NO_SHOW,
)
CSV_PAGE_SIZE = 500


def _start_of(date_from: date) -> datetime:
    return datetime.combine(date_from, time.min)


def _end_of(date_to: date) -> datetime:
    return datetime.combine(date_to + timedelta(days=1), time.min)


def _money(value: Decimal) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"))


def _rate(numerator: int | float, denominator: int | float) -> float:
    if not denominator:
        return 0.0
    return round(float(numerator) / float(denominator), 4)


def _empty_method_totals() -> dict[PaymentMethod, Decimal]:
    return {method: ZERO for method in PaymentMethod}


def _period_key(moment: datetime, group_by: str) -> str:
    if group_by == "day":
        return moment.date().isoformat()
    if group_by == "week":
        year, week, _ = moment.isocalendar()
        return f"{year}-W{week:02d}"
    return moment.strftime("%Y-%m")


# --- Revenue ---------------------------------------------------------------


async def revenue_report(
    db: AsyncSession, *, date_from: date, date_to: date, group_by: str
) -> RevenueReport:
    result = await db.execute(
        select(Payment)
        .where(
            Payment.status == PaymentStatus.PAID,
            Payment.paid_at >= _start_of(date_from),
            Payment.paid_at < _end_of(date_to),
        )
        .order_by(Payment.paid_at, Payment.id)
    )

    buckets: dict[str, RevenueBucket] = {}
    by_method = _empty_method_totals()
    total = ZERO
    count = 0

    for payment in result.scalars().all():
        if payment.paid_at is None:
            continue
        key = _period_key(payment.paid_at, group_by)
        bucket = buckets.get(key)
        if bucket is None:
            bucket = RevenueBucket(
                period=key, count=0, total=ZERO, by_method=_empty_method_totals()
            )
            buckets[key] = bucket

        amount = _money(payment.amount)
        method_total = bucket.by_method[payment.method] + amount
        bucket.count += 1
        bucket.total = _money(bucket.total + amount)
        bucket.by_method[payment.method] = _money(method_total)

        by_method[payment.method] = _money(by_method[payment.method] + amount)
        total = _money(total + amount)
        count += 1

    return RevenueReport(
        date_from=date_from,
        date_to=date_to,
        group_by=cast(GroupBy, group_by),
        count=count,
        total=total,
        by_method=by_method,
        buckets=list(buckets.values()),
    )


# --- Attendance ------------------------------------------------------------


async def _sessions_in_range(
    db: AsyncSession, date_from: date, date_to: date
) -> list[ClassSession]:
    result = await db.execute(
        select(ClassSession)
        .where(
            ClassSession.is_cancelled.is_(False),
            ClassSession.starts_at >= _start_of(date_from),
            ClassSession.starts_at < _end_of(date_to),
        )
        .order_by(ClassSession.starts_at, ClassSession.id)
    )
    return list(result.scalars().all())


async def _trainer_names(db: AsyncSession, sessions: list[ClassSession]) -> dict[int, str]:
    ids = {session.trainer_id for session in sessions if session.trainer_id is not None}
    if not ids:
        return {}
    result = await db.execute(select(User.id, User.full_name).where(User.id.in_(ids)))
    return dict(result.all())


async def attendance_by_member(
    db: AsyncSession, *, date_from: date, date_to: date
) -> AttendanceMemberReport:
    rows: dict[int, AttendanceMemberRow] = {}
    for session in await _sessions_in_range(db, date_from, date_to):
        for booking in session.bookings:
            if booking.status is BookingStatus.CANCELLED:
                continue
            row = rows.get(booking.member_id)
            if row is None:
                row = AttendanceMemberRow(
                    member_id=booking.member_id,
                    member_name=booking.member.full_name,
                    booked=0,
                    attended=0,
                    no_show=0,
                    attendance_rate=0.0,
                )
                rows[booking.member_id] = row
            row.booked += 1
            if booking.status is BookingStatus.ATTENDED:
                row.attended += 1
            elif booking.status is BookingStatus.NO_SHOW:
                row.no_show += 1

    items = []
    for row in rows.values():
        row.attendance_rate = _rate(row.attended, row.attended + row.no_show)
        items.append(row)
    items.sort(key=lambda row: (-row.attended, row.member_name.lower()))

    return AttendanceMemberReport(
        date_from=date_from,
        date_to=date_to,
        attended=sum(row.attended for row in items),
        no_show=sum(row.no_show for row in items),
        rows=items,
    )


async def attendance_by_class(
    db: AsyncSession, *, date_from: date, date_to: date
) -> AttendanceClassReport:
    sessions = await _sessions_in_range(db, date_from, date_to)
    names = await _trainer_names(db, sessions)

    rows: list[AttendanceClassRow] = []
    for session in sessions:
        booked = sum(
            1 for booking in session.bookings if booking.status in COUNTED_BOOKING_STATUSES
        )
        attended = sum(
            1 for booking in session.bookings if booking.status is BookingStatus.ATTENDED
        )
        no_show = sum(1 for booking in session.bookings if booking.status is BookingStatus.NO_SHOW)
        rows.append(
            AttendanceClassRow(
                session_id=session.id,
                name=session.name,
                starts_at=session.starts_at,
                trainer_id=session.trainer_id,
                trainer_name=names.get(session.trainer_id) if session.trainer_id else None,
                capacity=session.capacity,
                booked=booked,
                attended=attended,
                no_show=no_show,
                fill_rate=_rate(booked, session.capacity),
            )
        )

    return AttendanceClassReport(
        date_from=date_from,
        date_to=date_to,
        attended=sum(row.attended for row in rows),
        no_show=sum(row.no_show for row in rows),
        rows=rows,
    )


async def attendance_by_trainer(
    db: AsyncSession, *, date_from: date, date_to: date
) -> TrainerAttendanceReport:
    sessions = await _sessions_in_range(db, date_from, date_to)
    names = await _trainer_names(db, sessions)

    rows: dict[int | None, TrainerAttendanceRow] = {}
    for session in sessions:
        key = session.trainer_id
        row = rows.get(key)
        if row is None:
            row = TrainerAttendanceRow(
                trainer_id=key,
                trainer_name=names.get(key, "Unassigned") if key else "Unassigned",
                sessions=0,
                attended=0,
                no_show=0,
                average_attendance=0.0,
            )
            rows[key] = row
        row.sessions += 1
        row.attended += sum(
            1 for booking in session.bookings if booking.status is BookingStatus.ATTENDED
        )
        row.no_show += sum(
            1 for booking in session.bookings if booking.status is BookingStatus.NO_SHOW
        )

    items = list(rows.values())
    for row in items:
        row.average_attendance = _rate(row.attended, row.sessions)
    items.sort(key=lambda row: (-row.attended, row.trainer_name.lower()))

    return TrainerAttendanceReport(
        date_from=date_from,
        date_to=date_to,
        attended=sum(row.attended for row in items),
        no_show=sum(row.no_show for row in items),
        rows=items,
    )


# --- Memberships -----------------------------------------------------------


async def membership_report(
    db: AsyncSession, *, expiring_days: int, churn_days: int
) -> MembershipReport:
    await expire_stale_memberships(db)
    today = club_today()

    expiring_result = await db.execute(
        select(Membership)
        .where(
            Membership.status == MembershipStatus.ACTIVE,
            Membership.end_date >= today,
            Membership.end_date <= today + timedelta(days=expiring_days),
        )
        .order_by(Membership.end_date, Membership.id)
    )
    expiring = [
        ExpiringMembershipRow(
            membership_id=membership.id,
            member_id=membership.member_id,
            member_name=membership.member.full_name,
            plan_name=membership.plan.name,
            end_date=membership.end_date,
            days_left=(membership.end_date - today).days,
        )
        for membership in expiring_result.scalars().all()
    ]

    active_member_ids = set(
        (
            await db.execute(
                select(Membership.member_id).where(Membership.status == MembershipStatus.ACTIVE)
            )
        ).scalars()
    )
    expired_result = await db.execute(
        select(Membership)
        .where(
            Membership.status == MembershipStatus.EXPIRED,
            Membership.end_date >= today - timedelta(days=churn_days),
            Membership.end_date < today,
        )
        .order_by(Membership.end_date.desc(), Membership.id.desc())
    )

    latest: dict[int, Membership] = {}
    for membership in expired_result.scalars().all():
        if membership.member_id in active_member_ids:
            continue
        latest.setdefault(membership.member_id, membership)

    last_checkins: dict[int, datetime] = {}
    if latest:
        checkin_result = await db.execute(
            select(CheckIn.member_id, func.max(CheckIn.checked_in_at))
            .where(CheckIn.member_id.in_(list(latest)))
            .group_by(CheckIn.member_id)
        )
        last_checkins = dict(checkin_result.all())

    churned = [
        ChurnedMemberRow(
            member_id=membership.member_id,
            member_name=membership.member.full_name,
            last_membership_id=membership.id,
            end_date=membership.end_date,
            days_since_expiry=(today - membership.end_date).days,
            last_checkin_at=last_checkins.get(membership.member_id),
        )
        for membership in latest.values()
    ]
    churned.sort(key=lambda row: (-row.days_since_expiry, row.member_name.lower()))

    return MembershipReport(
        today=today,
        expiring_days=expiring_days,
        churn_days=churn_days,
        expiring=expiring,
        churned=churned,
    )


# --- Trainer utilisation ---------------------------------------------------


async def trainer_utilisation_report(
    db: AsyncSession, *, date_from: date, date_to: date, group_by: str
) -> TrainerUtilisationReport:
    sessions = await _sessions_in_range(db, date_from, date_to)
    names = await _trainer_names(db, sessions)

    rows: dict[tuple[str, int | None], TrainerUtilisationRow] = {}
    for session in sessions:
        period = _period_key(session.starts_at, group_by)
        key = (period, session.trainer_id)
        row = rows.get(key)
        if row is None:
            row = TrainerUtilisationRow(
                period=period,
                trainer_id=session.trainer_id,
                trainer_name=(
                    names.get(session.trainer_id, "Unassigned")
                    if session.trainer_id
                    else "Unassigned"
                ),
                sessions=0,
                capacity=0,
                booked=0,
                attended=0,
                utilisation=0.0,
            )
            rows[key] = row
        row.sessions += 1
        row.capacity += session.capacity
        row.booked += sum(
            1 for booking in session.bookings if booking.status in COUNTED_BOOKING_STATUSES
        )
        row.attended += sum(
            1 for booking in session.bookings if booking.status is BookingStatus.ATTENDED
        )

    items = list(rows.values())
    for row in items:
        row.utilisation = _rate(row.attended, row.capacity)
    items.sort(key=lambda row: (row.period, row.trainer_name.lower()))

    return TrainerUtilisationReport(
        date_from=date_from,
        date_to=date_to,
        group_by=cast(GroupBy, group_by),
        sessions=sum(row.sessions for row in items),
        capacity=sum(row.capacity for row in items),
        booked=sum(row.booked for row in items),
        attended=sum(row.attended for row in items),
        utilisation=_rate(sum(row.attended for row in items), sum(row.capacity for row in items)),
        rows=items,
    )


# --- CSV exports -----------------------------------------------------------


def _csv_line(values: list[object]) -> str:
    buffer = io.StringIO()
    csv.writer(buffer, lineterminator="\n").writerow(values)
    return buffer.getvalue()


async def revenue_csv_rows(
    db: AsyncSession, *, date_from: date, date_to: date, group_by: str
) -> AsyncIterator[str]:
    report = await revenue_report(db, date_from=date_from, date_to=date_to, group_by=group_by)
    yield _csv_line(["period", "total", "count", "cash", "card", "online"])
    for bucket in report.buckets:
        yield _csv_line(
            [
                bucket.period,
                bucket.total,
                bucket.count,
                bucket.by_method[PaymentMethod.CASH],
                bucket.by_method[PaymentMethod.CARD],
                bucket.by_method[PaymentMethod.ONLINE],
            ]
        )


async def attendance_members_csv_rows(
    db: AsyncSession, *, date_from: date, date_to: date, group_by: str
) -> AsyncIterator[str]:
    report = await attendance_by_member(db, date_from=date_from, date_to=date_to)
    yield _csv_line(["member_id", "member_name", "booked", "attended", "no_show", "rate"])
    for row in report.rows:
        yield _csv_line(
            [
                row.member_id,
                row.member_name,
                row.booked,
                row.attended,
                row.no_show,
                row.attendance_rate,
            ]
        )


async def attendance_classes_csv_rows(
    db: AsyncSession, *, date_from: date, date_to: date, group_by: str
) -> AsyncIterator[str]:
    report = await attendance_by_class(db, date_from=date_from, date_to=date_to)
    yield _csv_line(
        [
            "session_id",
            "name",
            "starts_at",
            "trainer",
            "capacity",
            "booked",
            "attended",
            "no_show",
            "fill_rate",
        ]
    )
    for row in report.rows:
        yield _csv_line(
            [
                row.session_id,
                row.name,
                row.starts_at.isoformat(),
                row.trainer_name,
                row.capacity,
                row.booked,
                row.attended,
                row.no_show,
                row.fill_rate,
            ]
        )


async def attendance_trainers_csv_rows(
    db: AsyncSession, *, date_from: date, date_to: date, group_by: str
) -> AsyncIterator[str]:
    report = await attendance_by_trainer(db, date_from=date_from, date_to=date_to)
    yield _csv_line(["trainer_id", "trainer_name", "sessions", "attended", "no_show"])
    for row in report.rows:
        yield _csv_line([row.trainer_id, row.trainer_name, row.sessions, row.attended, row.no_show])


async def payments_csv_rows(
    db: AsyncSession, *, date_from: date, date_to: date, group_by: str
) -> AsyncIterator[str]:
    yield _csv_line(
        [
            "id",
            "created_at",
            "paid_at",
            "member_id",
            "membership_id",
            "amount",
            "method",
            "status",
            "reference",
        ]
    )
    offset = 0
    while True:
        result = await db.execute(
            select(Payment)
            .where(
                Payment.created_at >= _start_of(date_from),
                Payment.created_at < _end_of(date_to),
            )
            .order_by(Payment.id)
            .offset(offset)
            .limit(CSV_PAGE_SIZE)
        )
        rows = result.scalars().all()
        if not rows:
            break
        for payment in rows:
            yield _csv_line(
                [
                    payment.id,
                    payment.created_at.isoformat(),
                    payment.paid_at.isoformat() if payment.paid_at else "",
                    payment.member_id,
                    payment.membership_id or "",
                    payment.amount,
                    payment.method.value,
                    payment.status.value,
                    payment.reference or "",
                ]
            )
        offset += CSV_PAGE_SIZE


async def members_csv_rows(
    db: AsyncSession, *, date_from: date, date_to: date, group_by: str
) -> AsyncIterator[str]:
    yield _csv_line(["id", "first_name", "last_name", "phone", "email", "status", "joined_at"])
    offset = 0
    while True:
        result = await db.execute(
            select(Member)
            .where(Member.joined_at >= date_from, Member.joined_at <= date_to)
            .order_by(Member.id)
            .offset(offset)
            .limit(CSV_PAGE_SIZE)
        )
        rows = result.scalars().all()
        if not rows:
            break
        for member in rows:
            yield _csv_line(
                [
                    member.id,
                    member.first_name,
                    member.last_name,
                    member.phone,
                    member.email or "",
                    member.status.value,
                    member.joined_at.isoformat(),
                ]
            )
        offset += CSV_PAGE_SIZE
