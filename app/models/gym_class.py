from datetime import date, datetime, time

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    String,
    Text,
    Time,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.utils import utcnow
from app.db.base import Base, TimestampMixin
from app.models.enums import BookingStatus, WaitlistStatus, enum_type
from app.models.member import Member


class ClassTemplate(TimestampMixin, Base):
    """A weekly recurring schedule used to generate future class sessions."""

    __tablename__ = "class_templates"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    trainer_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    # 0 = Monday … 6 = Sunday
    weekday: Mapped[int] = mapped_column(nullable=False)
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    duration_minutes: Mapped[int] = mapped_column(default=60, nullable=False)
    capacity: Mapped[int] = mapped_column(nullable=False)
    room: Mapped[str | None] = mapped_column(String(80), nullable=True)
    starts_on: Mapped[date] = mapped_column(Date, nullable=False)
    ends_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False, index=True)
    last_generated_on: Mapped[date | None] = mapped_column(Date, nullable=True)


class ClassSession(TimestampMixin, Base):
    """A scheduled group class (one occurrence, not a recurring template)."""

    __tablename__ = "class_sessions"
    __table_args__ = (
        UniqueConstraint("template_id", "starts_at", name="uq_class_sessions_template_starts"),
        CheckConstraint("capacity > 0", name="class_capacity_positive"),
        CheckConstraint("ends_at > starts_at", name="class_window"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    template_id: Mapped[int | None] = mapped_column(
        ForeignKey("class_templates.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    trainer_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    branch_id: Mapped[int | None] = mapped_column(
        ForeignKey("branches.id", ondelete="SET NULL"), nullable=True, index=True
    )
    starts_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    ends_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    capacity: Mapped[int] = mapped_column(nullable=False)
    room: Mapped[str | None] = mapped_column(String(80), nullable=True)
    is_cancelled: Mapped[bool] = mapped_column(default=False, nullable=False)

    waitlist: Mapped[list["WaitlistEntry"]] = relationship(
        back_populates="session",
        lazy="selectin",
        cascade="all, delete-orphan",
    )
    bookings: Mapped[list["Booking"]] = relationship(
        back_populates="session",
        lazy="selectin",
        cascade="all, delete-orphan",
    )


class Booking(TimestampMixin, Base):
    """A member's reservation for one class session."""

    __tablename__ = "bookings"
    __table_args__ = (
        UniqueConstraint("session_id", "member_id", name="uq_bookings_session_member"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(
        ForeignKey("class_sessions.id", ondelete="CASCADE"), index=True, nullable=False
    )
    member_id: Mapped[int] = mapped_column(
        ForeignKey("members.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    status: Mapped[BookingStatus] = mapped_column(
        enum_type(BookingStatus, length=20),
        default=BookingStatus.BOOKED,
        nullable=False,
        index=True,
    )
    booked_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)

    session: Mapped[ClassSession] = relationship(back_populates="bookings")
    member: Mapped[Member] = relationship(lazy="selectin")


class WaitlistEntry(TimestampMixin, Base):
    """A member queued for a full class, promoted when a seat frees up."""

    __tablename__ = "waitlist_entries"
    __table_args__ = (
        UniqueConstraint("session_id", "member_id", name="uq_waitlist_entries_session_member"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(
        ForeignKey("class_sessions.id", ondelete="CASCADE"), index=True, nullable=False
    )
    member_id: Mapped[int] = mapped_column(
        ForeignKey("members.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    status: Mapped[WaitlistStatus] = mapped_column(
        enum_type(WaitlistStatus, length=20),
        default=WaitlistStatus.WAITING,
        nullable=False,
        index=True,
    )
    promoted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    session: Mapped[ClassSession] = relationship(back_populates="waitlist")
    member: Mapped[Member] = relationship(lazy="selectin")
