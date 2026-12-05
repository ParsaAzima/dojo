"""add family billing accounts

Revision ID: h5c6d7e8f9a0
Revises: g4b5c6d7e8f9
Create Date: 2026-12-05 22:35:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "h5c6d7e8f9a0"
down_revision: Union[str, Sequence[str], None] = "g4b5c6d7e8f9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create family accounts and link members to them."""
    op.create_table(
        "families",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("billing_email", sa.String(length=255), nullable=True),
        sa.Column("billing_phone", sa.String(length=30), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_families"),
    )
    op.create_index("ix_families_name", "families", ["name"], unique=False)
    op.create_index("ix_families_is_active", "families", ["is_active"], unique=False)

    with op.batch_alter_table("members", schema=None) as batch_op:
        batch_op.add_column(sa.Column("family_id", sa.Integer(), nullable=True))
        batch_op.create_index(
            batch_op.f("ix_members_family_id"), ["family_id"], unique=False
        )
        batch_op.create_foreign_key(
            "fk_members_family_id_families",
            "families",
            ["family_id"],
            ["id"],
            ondelete="SET NULL",
        )


def downgrade() -> None:
    """Remove family billing accounts."""
    with op.batch_alter_table("members", schema=None) as batch_op:
        batch_op.drop_constraint("fk_members_family_id_families", type_="foreignkey")
        batch_op.drop_index(batch_op.f("ix_members_family_id"))
        batch_op.drop_column("family_id")

    op.drop_index("ix_families_is_active", table_name="families")
    op.drop_index("ix_families_name", table_name="families")
    op.drop_table("families")
