"""add class waitlist

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-12-05 20:25:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b2c3d4e5f6a7"
down_revision: Union[str, Sequence[str], None] = "a1b2c3d4e5f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create the waitlist table."""
    op.create_table(
        "waitlist_entries",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("session_id", sa.Integer(), nullable=False),
        sa.Column("member_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("promoted_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["class_sessions.id"],
            name="fk_waitlist_entries_session_id_class_sessions",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["member_id"],
            ["members.id"],
            name="fk_waitlist_entries_member_id_members",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_waitlist_entries"),
        sa.UniqueConstraint(
            "session_id", "member_id", name="uq_waitlist_entries_session_member"
        ),
    )
    op.create_index(
        "ix_waitlist_entries_session_id", "waitlist_entries", ["session_id"], unique=False
    )
    op.create_index(
        "ix_waitlist_entries_member_id", "waitlist_entries", ["member_id"], unique=False
    )
    op.create_index(
        "ix_waitlist_entries_status", "waitlist_entries", ["status"], unique=False
    )


def downgrade() -> None:
    """Drop the waitlist table."""
    op.drop_index("ix_waitlist_entries_status", table_name="waitlist_entries")
    op.drop_index("ix_waitlist_entries_member_id", table_name="waitlist_entries")
    op.drop_index("ix_waitlist_entries_session_id", table_name="waitlist_entries")
    op.drop_table("waitlist_entries")
