"""add trainer availability and private sessions

Revision ID: f3a4b5c6d7e8
Revises: e2f3a4b5c6d7
Create Date: 2026-12-05 21:55:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f3a4b5c6d7e8"
down_revision: Union[str, Sequence[str], None] = "e2f3a4b5c6d7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create availability windows and private session bookings."""
    op.create_table(
        "trainer_availability",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("trainer_id", sa.Integer(), nullable=False),
        sa.Column("weekday", sa.Integer(), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=False),
        sa.Column("end_time", sa.Time(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["trainer_id"],
            ["users.id"],
            name="fk_trainer_availability_trainer_id_users",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_trainer_availability"),
        sa.UniqueConstraint(
            "trainer_id", "weekday", "start_time", name="uq_trainer_availability_slot"
        ),
    )
    op.create_index(
        "ix_trainer_availability_trainer_id",
        "trainer_availability",
        ["trainer_id"],
        unique=False,
    )

    op.create_table(
        "private_sessions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("trainer_id", sa.Integer(), nullable=True),
        sa.Column("member_id", sa.Integer(), nullable=False),
        sa.Column("starts_at", sa.DateTime(), nullable=False),
        sa.Column("ends_at", sa.DateTime(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("room", sa.String(length=80), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("price", sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["trainer_id"],
            ["users.id"],
            name="fk_private_sessions_trainer_id_users",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["member_id"],
            ["members.id"],
            name="fk_private_sessions_member_id_members",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_private_sessions"),
    )
    op.create_index(
        "ix_private_sessions_trainer_id", "private_sessions", ["trainer_id"], unique=False
    )
    op.create_index(
        "ix_private_sessions_member_id", "private_sessions", ["member_id"], unique=False
    )
    op.create_index(
        "ix_private_sessions_starts_at", "private_sessions", ["starts_at"], unique=False
    )
    op.create_index(
        "ix_private_sessions_status", "private_sessions", ["status"], unique=False
    )


def downgrade() -> None:
    """Drop private session bookings and availability windows."""
    op.drop_index("ix_private_sessions_status", table_name="private_sessions")
    op.drop_index("ix_private_sessions_starts_at", table_name="private_sessions")
    op.drop_index("ix_private_sessions_member_id", table_name="private_sessions")
    op.drop_index("ix_private_sessions_trainer_id", table_name="private_sessions")
    op.drop_table("private_sessions")
    op.drop_index(
        "ix_trainer_availability_trainer_id", table_name="trainer_availability"
    )
    op.drop_table("trainer_availability")
