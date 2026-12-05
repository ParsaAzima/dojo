from datetime import datetime, time
from decimal import Decimal

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Numeric,
    String,
    Text,
    Time,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.models.enums import PrivateSessionStatus, enum_type
from app.models.member import Member


class TrainerAvailability(TimestampMixin, Base):
    """A weekly window in which a trainer accepts 1:1 bookings."""

    __tablename__ = "trainer_availability"
    __table_args__ = (
        UniqueConstraint(
            "trainer_id",
            "weekday",
            "start_time",
            name="uq_trainer_availability_slot",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    trainer_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    # 0 = Monday … 6 = Sunday
    weekday: Mapped[int] = mapped_column(nullable=False)
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)


class PrivateSession(TimestampMixin, Base):
    """A one-to-one training session booked with a trainer."""

    __tablename__ = "private_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    trainer_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    member_id: Mapped[int] = mapped_column(
        ForeignKey("members.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    starts_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    ends_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    status: Mapped[PrivateSessionStatus] = mapped_column(
        enum_type(PrivateSessionStatus, length=20),
        default=PrivateSessionStatus.SCHEDULED,
        nullable=False,
        index=True,
    )
    room: Mapped[str | None] = mapped_column(String(80), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    price: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)

    member: Mapped[Member] = relationship(lazy="selectin")
