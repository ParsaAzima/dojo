from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin
from app.models.enums import Role, enum_type


class User(TimestampMixin, Base):
    """An account that can log into the API (staff or club member)."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(120))
    hashed_password: Mapped[str] = mapped_column(String(255))
    role: Mapped[Role] = mapped_column(
        enum_type(Role, length=20), default=Role.RECEPTIONIST, nullable=False
    )
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)
    branch_id: Mapped[int | None] = mapped_column(
        ForeignKey("branches.id", ondelete="SET NULL"), nullable=True, index=True
    )
    member_id: Mapped[int | None] = mapped_column(
        ForeignKey("members.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=True,
    )
    token_version: Mapped[int] = mapped_column(
        default=0, server_default="0", nullable=False
    )
