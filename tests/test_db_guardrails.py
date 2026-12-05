import json
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy.exc import IntegrityError

from app.core.utils import club_today
from app.main import app
from app.models.enums import PaymentMethod
from app.models.gym_class import ClassSession
from app.models.membership import Membership
from app.models.payment import Payment


async def test_integrity_error_maps_to_conflict(client: AsyncClient) -> None:
    handler = app.exception_handlers[IntegrityError]
    exc = IntegrityError("INSERT", {}, Exception("UNIQUE constraint failed"))
    response = await handler(None, exc)  # type: ignore[arg-type]

    assert response.status_code == 409
    body = json.loads(response.body)
    assert body["error"]["code"] == "conflict"


async def test_database_rejects_invalid_class_capacity(session_factory) -> None:
    now = datetime.now(UTC).replace(tzinfo=None)
    async with session_factory() as session:
        session.add(
            ClassSession(
                name="Bad class",
                starts_at=now,
                ends_at=now + timedelta(hours=1),
                capacity=0,
            )
        )
        with pytest.raises(IntegrityError):
            await session.commit()
        await session.rollback()


async def test_database_rejects_inverted_membership_dates(session_factory) -> None:
    member_id, plan_id = await _member_and_plan(session_factory)
    today = club_today()
    async with session_factory() as session:
        session.add(
            Membership(
                member_id=member_id,
                plan_id=plan_id,
                start_date=today,
                end_date=today - timedelta(days=1),
                price_paid=10,
            )
        )
        with pytest.raises(IntegrityError):
            await session.commit()
        await session.rollback()


async def test_database_rejects_non_positive_payment(session_factory) -> None:
    member_id, _ = await _member_and_plan(session_factory)
    async with session_factory() as session:
        session.add(Payment(member_id=member_id, amount=0, method=PaymentMethod.CASH))
        with pytest.raises(IntegrityError):
            await session.commit()
        await session.rollback()


async def _member_and_plan(session_factory) -> tuple[int, int]:
    from app.models.member import Member
    from app.models.plan import Plan

    suffix = uuid.uuid4().hex[:8]
    async with session_factory() as session:
        member = Member(
            first_name="Db",
            last_name=suffix,
            phone=f"0913{suffix[:7]}",
        )
        plan = Plan(name=f"Plan {suffix}", duration_days=30, price=10)
        session.add_all([member, plan])
        await session.commit()
        return member.id, plan.id
