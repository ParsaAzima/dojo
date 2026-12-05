"""add recurring class templates

Revision ID: a1b2c3d4e5f6
Revises: 8f2c9a1d4b70
Create Date: 2026-12-05 20:10:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a1b2c3d4e5f6"
down_revision: Union[str, Sequence[str], None] = "8f2c9a1d4b70"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create the class template table and link generated sessions to it."""
    op.create_table(
        "class_templates",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("trainer_id", sa.Integer(), nullable=True),
        sa.Column("weekday", sa.Integer(), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=False),
        sa.Column("duration_minutes", sa.Integer(), nullable=False),
        sa.Column("capacity", sa.Integer(), nullable=False),
        sa.Column("room", sa.String(length=80), nullable=True),
        sa.Column("starts_on", sa.Date(), nullable=False),
        sa.Column("ends_on", sa.Date(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("last_generated_on", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["trainer_id"],
            ["users.id"],
            name="fk_class_templates_trainer_id_users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_class_templates"),
    )
    op.create_index(
        "ix_class_templates_trainer_id", "class_templates", ["trainer_id"], unique=False
    )
    op.create_index(
        "ix_class_templates_is_active", "class_templates", ["is_active"], unique=False
    )

    with op.batch_alter_table("class_sessions") as batch_op:
        batch_op.add_column(sa.Column("template_id", sa.Integer(), nullable=True))
        batch_op.create_foreign_key(
            "fk_class_sessions_template_id_class_templates",
            "class_templates",
            ["template_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index(
            "ix_class_sessions_template_id", ["template_id"], unique=False
        )
        batch_op.create_unique_constraint(
            "uq_class_sessions_template_starts", ["template_id", "starts_at"]
        )


def downgrade() -> None:
    """Drop the template link and the class template table."""
    with op.batch_alter_table("class_sessions") as batch_op:
        batch_op.drop_constraint("uq_class_sessions_template_starts", type_="unique")
        batch_op.drop_index("ix_class_sessions_template_id")
        batch_op.drop_constraint(
            "fk_class_sessions_template_id_class_templates", type_="foreignkey"
        )
        batch_op.drop_column("template_id")

    op.drop_index("ix_class_templates_is_active", table_name="class_templates")
    op.drop_index("ix_class_templates_trainer_id", table_name="class_templates")
    op.drop_table("class_templates")
