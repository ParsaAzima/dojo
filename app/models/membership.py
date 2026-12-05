from datetime import date
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, ForeignKey, Numeric, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.models.discount import DiscountCode
from app.models.enums import MembershipStatus, enum_type
from app.models.member import Member
from app.models.plan import Plan


class Membership(TimestampMixin, Base):
    """A member's subscription to a plan for a date range."""

    __tablename__ = "memberships"
    __table_args__ = (
        CheckConstraint("end_date >= start_date", name="membership_dates"),
        CheckConstraint("price_paid >= 0", name="membership_price_paid"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    member_id: Mapped[int] = mapped_column(
        ForeignKey("members.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    plan_id: Mapped[int] = mapped_column(
        ForeignKey("plans.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    status: Mapped[MembershipStatus] = mapped_column(
        enum_type(MembershipStatus, length=20),
        default=MembershipStatus.ACTIVE,
        nullable=False,
        index=True,
    )
    price_paid: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    discount_code_id: Mapped[int | None] = mapped_column(
        ForeignKey("discount_codes.id", ondelete="SET NULL"), nullable=True, index=True
    )
    discount_amount: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), default=Decimal("0.00"), server_default="0", nullable=False
    )
    sessions_used: Mapped[int] = mapped_column(default=0, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    member: Mapped[Member] = relationship(lazy="selectin")
    plan: Mapped[Plan] = relationship(lazy="selectin")
    discount_code: Mapped[DiscountCode | None] = relationship(lazy="selectin")
    freezes: Mapped[list["MembershipFreeze"]] = relationship(
        back_populates="membership",
        lazy="selectin",
        order_by="MembershipFreeze.id",
        cascade="all, delete-orphan",
    )


class MembershipFreeze(TimestampMixin, Base):
    """A paused period; the membership end date is pushed out by its length."""

    __tablename__ = "membership_freezes"

    id: Mapped[int] = mapped_column(primary_key=True)
    membership_id: Mapped[int] = mapped_column(
        ForeignKey("memberships.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    days: Mapped[int] = mapped_column(nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Set when the member resumes early; the planned range stays on the row.
    cancelled_on: Mapped[date | None] = mapped_column(Date, nullable=True)

    membership: Mapped[Membership] = relationship(back_populates="freezes")

    @property
    def used_days(self) -> int:
        return (self.end_date - self.start_date).days + 1
