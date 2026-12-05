"""add branches

Revision ID: e2f3a4b5c6d7
Revises: d1e2f3a4b5c6
Create Date: 2026-12-05 21:35:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e2f3a4b5c6d7"
down_revision: Union[str, Sequence[str], None] = "d1e2f3a4b5c6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create branches and scope staff, members and classes to them."""
    op.create_table(
        "branches",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("address", sa.Text(), nullable=True),
        sa.Column("phone", sa.String(length=30), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_branches"),
    )
    op.create_index("ix_branches_name", "branches", ["name"], unique=True)
    op.create_index("ix_branches_is_active", "branches", ["is_active"], unique=False)

    for table in ("members", "users", "class_sessions"):
        with op.batch_alter_table(table, schema=None) as batch_op:
            batch_op.add_column(sa.Column("branch_id", sa.Integer(), nullable=True))
            batch_op.create_index(
                batch_op.f(f"ix_{table}_branch_id"), ["branch_id"], unique=False
            )
            batch_op.create_foreign_key(
                f"fk_{table}_branch_id_branches",
                "branches",
                ["branch_id"],
                ["id"],
                ondelete="SET NULL",
            )


def downgrade() -> None:
    """Remove branch scoping."""
    for table in ("class_sessions", "users", "members"):
        with op.batch_alter_table(table, schema=None) as batch_op:
            batch_op.drop_constraint(f"fk_{table}_branch_id_branches", type_="foreignkey")
            batch_op.drop_index(batch_op.f(f"ix_{table}_branch_id"))
            batch_op.drop_column("branch_id")

    op.drop_index("ix_branches_is_active", table_name="branches")
    op.drop_index("ix_branches_name", table_name="branches")
    op.drop_table("branches")
