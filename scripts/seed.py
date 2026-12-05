"""Populate the database with realistic demo data.

Usage:
    uv run python -m scripts.seed
"""

import asyncio
from datetime import datetime, time, timedelta
from decimal import Decimal

from app.core.utils import club_today
from app.db.init_db import init_db
from app.db.session import SessionLocal
from app.models.checkin import CheckIn
from app.models.enums import MemberStatus, PaymentMethod, PaymentStatus, Role
from app.models.gym_class import Booking, ClassSession
from app.models.member import Member
from app.models.membership import Membership
from app.models.payment import Payment
from app.models.plan import Plan
from app.services.users import create_user, get_user_by_email

ADMIN_EMAIL = "admin@dojo.example.com"
ADMIN_PASSWORD = "admin12345"


async def seed() -> None:
    await init_db()

    async with SessionLocal() as db:
        if await get_user_by_email(db, ADMIN_EMAIL) is not None:
            print("Seed skipped: demo data already exists.")
            return

        admin = await create_user(
            db,
            email=ADMIN_EMAIL,
            full_name="Dojo Admin",
            password=ADMIN_PASSWORD,
            role=Role.ADMIN,
        )
        coach = await create_user(
            db,
            email="coach@dojo.example.com",
            full_name="Coach Hosseini",
            password="coach12345",
            role=Role.TRAINER,
        )
        await create_user(
            db,
            email="desk@dojo.example.com",
            full_name="Front Desk",
            password="desk12345",
            role=Role.RECEPTIONIST,
        )

        plans = [
            Plan(
                name="Monthly Unlimited",
                description="Unlimited classes for 30 days.",
                duration_days=30,
                price=Decimal("49.90"),
            ),
            Plan(
                name="3-Month Unlimited",
                description="Best value: three months of unlimited training.",
                duration_days=90,
                price=Decimal("129.90"),
            ),
            Plan(
                name="10-Session Pass",
                description="Ten visits, valid for 60 days.",
                duration_days=60,
                price=Decimal("39.90"),
                sessions_limit=10,
            ),
        ]
        db.add_all(plans)
        await db.flush()

        today = club_today()
        members = [
            Member(
                first_name="Sara",
                last_name="Ahmadi",
                phone="09120000001",
                email="sara@example.com",
                joined_at=today - timedelta(days=45),
            ),
            Member(
                first_name="Ali",
                last_name="Rezaei",
                phone="09120000002",
                email="ali@example.com",
                joined_at=today - timedelta(days=20),
            ),
            Member(
                first_name="Mina",
                last_name="Sadeghi",
                phone="09120000003",
                joined_at=today - timedelta(days=10),
            ),
            Member(
                first_name="Reza",
                last_name="Nouri",
                phone="09120000004",
                joined_at=today - timedelta(days=5),
            ),
            Member(
                first_name="Nima",
                last_name="Karimi",
                phone="09120000005",
                joined_at=today - timedelta(days=3),
            ),
            Member(
                first_name="Elena",
                last_name="Moradi",
                phone="09120000006",
                joined_at=today - timedelta(days=28),
            ),
            Member(
                first_name="Omid",
                last_name="Jafari",
                phone="09120000007",
                joined_at=today - timedelta(days=60),
            ),
            Member(
                first_name="Leila",
                last_name="Hassani",
                phone="09120000008",
                joined_at=today - timedelta(days=90),
                status=MemberStatus.INACTIVE,
            ),
        ]
        db.add_all(members)
        await db.flush()

        memberships = [
            Membership(
                member_id=members[0].id,
                plan_id=plans[0].id,
                start_date=today - timedelta(days=5),
                end_date=today + timedelta(days=25),
                price_paid=plans[0].price,
                sessions_used=3,
            ),
            Membership(
                member_id=members[1].id,
                plan_id=plans[1].id,
                start_date=today - timedelta(days=20),
                end_date=today + timedelta(days=70),
                price_paid=plans[1].price,
                sessions_used=8,
            ),
            Membership(
                member_id=members[2].id,
                plan_id=plans[2].id,
                start_date=today - timedelta(days=7),
                end_date=today + timedelta(days=53),
                price_paid=plans[2].price,
                sessions_used=2,
            ),
            Membership(
                member_id=members[3].id,
                plan_id=plans[0].id,
                start_date=today - timedelta(days=3),
                end_date=today + timedelta(days=27),
                price_paid=plans[0].price,
            ),
            Membership(
                member_id=members[4].id,
                plan_id=plans[0].id,
                start_date=today - timedelta(days=1),
                end_date=today + timedelta(days=29),
                price_paid=plans[0].price,
            ),
            Membership(  # expires in two days — shows up in "expiring" widgets
                member_id=members[5].id,
                plan_id=plans[0].id,
                start_date=today - timedelta(days=28),
                end_date=today + timedelta(days=2),
                price_paid=plans[0].price,
                sessions_used=1,
            ),
            Membership(  # already expired history
                member_id=members[6].id,
                plan_id=plans[0].id,
                start_date=today - timedelta(days=40),
                end_date=today - timedelta(days=10),
                price_paid=plans[0].price,
                sessions_used=6,
            ),
        ]
        db.add_all(memberships)
        await db.flush()

        payments = [
            Payment(
                member_id=members[0].id,
                membership_id=memberships[0].id,
                amount=plans[0].price,
                method=PaymentMethod.CASH,
                status=PaymentStatus.PAID,
                paid_at=datetime.combine(today - timedelta(days=5), time(10, 30)),
                recorded_by_id=admin.id,
            ),
            Payment(
                member_id=members[1].id,
                membership_id=memberships[1].id,
                amount=plans[1].price,
                method=PaymentMethod.CARD,
                status=PaymentStatus.PAID,
                paid_at=datetime.combine(today - timedelta(days=20), time(17, 0)),
                recorded_by_id=admin.id,
            ),
            Payment(
                member_id=members[2].id,
                membership_id=memberships[2].id,
                amount=plans[2].price,
                method=PaymentMethod.ONLINE,
                status=PaymentStatus.PAID,
                paid_at=datetime.combine(today, time(9, 15)),
                reference="pi_demo_001",
            ),
            Payment(
                member_id=members[3].id,
                membership_id=memberships[3].id,
                amount=plans[0].price,
                method=PaymentMethod.CASH,
                status=PaymentStatus.PAID,
                paid_at=datetime.combine(today, time(11, 45)),
                recorded_by_id=admin.id,
            ),
            Payment(
                member_id=members[4].id,
                membership_id=memberships[4].id,
                amount=plans[0].price,
                method=PaymentMethod.CARD,
                status=PaymentStatus.PENDING,
                recorded_by_id=admin.id,
            ),
        ]
        db.add_all(payments)

        sessions = []
        for day_offset, name in (
            (1, "BJJ Fundamentals"),
            (2, "Muay Thai Sparring"),
            (3, "Strength & Conditioning"),
        ):
            start = datetime.combine(today + timedelta(days=day_offset), time(18, 0))
            sessions.append(
                ClassSession(
                    name=name,
                    trainer_id=coach.id,
                    starts_at=start,
                    ends_at=start + timedelta(hours=1),
                    capacity=12,
                    room="Mat A",
                )
            )
        db.add_all(sessions)
        await db.flush()

        db.add_all(
            [
                Booking(session_id=sessions[0].id, member_id=members[0].id),
                Booking(session_id=sessions[0].id, member_id=members[1].id),
                Booking(session_id=sessions[1].id, member_id=members[2].id),
            ]
        )

        open_checkin = CheckIn(
            member_id=members[0].id,
            membership_id=memberships[0].id,
            checked_in_at=datetime.combine(today, time(8, 0)),
            checked_in_by_id=admin.id,
        )
        closed_checkin = CheckIn(
            member_id=members[1].id,
            membership_id=memberships[1].id,
            checked_in_at=datetime.combine(today - timedelta(days=1), time(18, 10)),
            checked_out_at=datetime.combine(today - timedelta(days=1), time(19, 40)),
            checked_in_by_id=admin.id,
        )
        db.add_all([open_checkin, closed_checkin])

        await db.commit()

    print("Seed complete.")
    print(f"  admin: {ADMIN_EMAIL} / {ADMIN_PASSWORD}")
    print("  coach: coach@dojo.example.com / coach12345")
    print("  desk:  desk@dojo.example.com / desk12345")


if __name__ == "__main__":
    asyncio.run(seed())
