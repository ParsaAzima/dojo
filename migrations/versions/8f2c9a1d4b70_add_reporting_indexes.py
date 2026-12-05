"""add reporting indexes

Revision ID: 8f2c9a1d4b70
Revises: 34ffff30fa23
Create Date: 2026-12-05 19:40:00.000000

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "8f2c9a1d4b70"
down_revision: Union[str, Sequence[str], None] = "34ffff30fa23"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add indexes for revenue ranges and member dashboard filters."""
    op.create_index("ix_payments_paid_at", "payments", ["paid_at"], unique=False)
    op.create_index("ix_members_status", "members", ["status"], unique=False)
    op.create_index("ix_members_joined_at", "members", ["joined_at"], unique=False)


def downgrade() -> None:
    """Drop the reporting indexes."""
    op.drop_index("ix_members_joined_at", table_name="members")
    op.drop_index("ix_members_status", table_name="members")
    op.drop_index("ix_payments_paid_at", table_name="payments")
