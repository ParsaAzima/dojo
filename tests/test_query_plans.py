from sqlalchemy import text


async def _plan(engine, sql: str) -> str:
    async with engine.connect() as connection:
        rows = (await connection.execute(text("EXPLAIN QUERY PLAN " + sql))).all()
    return " | ".join(str(row[-1]) for row in rows)


def _assert_uses_index(plan: str, *names: str) -> None:
    assert "INDEX" in plan
    assert any(name in plan for name in names), plan


async def test_revenue_range_query_uses_an_index(engine) -> None:
    plan = await _plan(
        engine,
        "SELECT id FROM payments "
        "WHERE status = 'paid' AND paid_at >= '2026-01-01' AND paid_at < '2027-01-01'",
    )
    _assert_uses_index(plan, "ix_payments_status", "ix_payments_paid_at")


async def test_member_dashboard_filters_use_indexes(engine) -> None:
    plan = await _plan(
        engine,
        "SELECT id FROM members "
        "WHERE status = 'active' AND joined_at >= '2026-01-01'",
    )
    _assert_uses_index(plan, "ix_members_status", "ix_members_joined_at")


async def test_member_phone_lookup_uses_the_unique_index(engine) -> None:
    plan = await _plan(
        engine,
        "SELECT id FROM members WHERE phone = '09120000000'",
    )
    _assert_uses_index(plan, "ix_members_phone")


async def test_booking_and_checkin_filters_use_indexes(engine) -> None:
    booking_plan = await _plan(
        engine, "SELECT id FROM bookings WHERE member_id = 1 AND session_id = 1"
    )
    checkin_plan = await _plan(
        engine,
        "SELECT id FROM check_ins WHERE member_id = 1 ORDER BY checked_in_at DESC",
    )

    _assert_uses_index(booking_plan, "ix_bookings_member_id", "bookings_1")
    _assert_uses_index(checkin_plan, "ix_check_ins_member_id")


async def test_notification_outbox_poll_uses_indexes(engine) -> None:
    plan = await _plan(
        engine,
        "SELECT id FROM notifications "
        "WHERE status = 'pending' AND scheduled_at <= '2026-12-05' "
        "ORDER BY scheduled_at",
    )
    _assert_uses_index(plan, "ix_notifications_status", "ix_notifications_scheduled_at")
