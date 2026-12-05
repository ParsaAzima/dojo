"""add check constraints

Revision ID: i6d7e8f9a0b1
Revises: h5c6d7e8f9a0
Create Date: 2026-12-05 23:10:00.000000

"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "i6d7e8f9a0b1"
down_revision: Union[str, Sequence[str], None] = "h5c6d7e8f9a0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add database-level guards for date ranges, capacity and amounts."""
    with op.batch_alter_table("memberships", schema=None) as batch_op:
        batch_op.create_check_constraint("membership_dates", "end_date >= start_date")
        batch_op.create_check_constraint("membership_price_paid", "price_paid >= 0")

    with op.batch_alter_table("class_sessions", schema=None) as batch_op:
        batch_op.create_check_constraint("class_capacity_positive", "capacity > 0")
        batch_op.create_check_constraint("class_window", "ends_at > starts_at")

    with op.batch_alter_table("payments", schema=None) as batch_op:
        batch_op.create_check_constraint("payment_amount_positive", "amount > 0")


def downgrade() -> None:
    """Remove the check constraints."""
    with op.batch_alter_table("payments", schema=None) as batch_op:
        batch_op.drop_constraint("payment_amount_positive", type_="check")

    with op.batch_alter_table("class_sessions", schema=None) as batch_op:
        batch_op.drop_constraint("class_window", type_="check")
        batch_op.drop_constraint("class_capacity_positive", type_="check")

    with op.batch_alter_table("memberships", schema=None) as batch_op:
        batch_op.drop_constraint("membership_price_paid", type_="check")
        batch_op.drop_constraint("membership_dates", type_="check")
