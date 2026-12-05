"""add discount codes

Revision ID: d1e2f3a4b5c6
Revises: c3d4e5f6a7b8
Create Date: 2026-12-05 21:10:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d1e2f3a4b5c6"
down_revision: Union[str, Sequence[str], None] = "c3d4e5f6a7b8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create discount codes and link memberships to them."""
    op.create_table(
        "discount_codes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=40), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("percent_off", sa.Integer(), nullable=True),
        sa.Column("amount_off", sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column("plan_id", sa.Integer(), nullable=True),
        sa.Column("valid_from", sa.Date(), nullable=True),
        sa.Column("valid_until", sa.Date(), nullable=True),
        sa.Column("max_uses", sa.Integer(), nullable=True),
        sa.Column("times_used", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["plan_id"],
            ["plans.id"],
            name="fk_discount_codes_plan_id_plans",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_discount_codes"),
    )
    op.create_index("ix_discount_codes_code", "discount_codes", ["code"], unique=True)
    op.create_index(
        "ix_discount_codes_plan_id", "discount_codes", ["plan_id"], unique=False
    )
    op.create_index(
        "ix_discount_codes_is_active", "discount_codes", ["is_active"], unique=False
    )

    with op.batch_alter_table("memberships", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                "discount_amount",
                sa.Numeric(precision=10, scale=2),
                server_default="0",
                nullable=False,
            )
        )
        batch_op.add_column(sa.Column("discount_code_id", sa.Integer(), nullable=True))
        batch_op.create_index(
            batch_op.f("ix_memberships_discount_code_id"),
            ["discount_code_id"],
            unique=False,
        )
        batch_op.create_foreign_key(
            "fk_memberships_discount_code_id_discount_codes",
            "discount_codes",
            ["discount_code_id"],
            ["id"],
            ondelete="SET NULL",
        )


def downgrade() -> None:
    """Drop the discount columns and table."""
    with op.batch_alter_table("memberships", schema=None) as batch_op:
        batch_op.drop_constraint(
            "fk_memberships_discount_code_id_discount_codes", type_="foreignkey"
        )
        batch_op.drop_index(batch_op.f("ix_memberships_discount_code_id"))
        batch_op.drop_column("discount_code_id")
        batch_op.drop_column("discount_amount")

    op.drop_index("ix_discount_codes_is_active", table_name="discount_codes")
    op.drop_index("ix_discount_codes_plan_id", table_name="discount_codes")
    op.drop_index("ix_discount_codes_code", table_name="discount_codes")
    op.drop_table("discount_codes")
