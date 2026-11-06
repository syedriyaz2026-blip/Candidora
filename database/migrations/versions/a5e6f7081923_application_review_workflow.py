"""Add recruiter decision audit history for controlled candidate review."""

import sqlalchemy as sa
from alembic import op

revision = "a5e6f7081923"
down_revision = "9c4d5e6f7081"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "application_decisions",
        sa.Column("application_id", sa.String(length=36), nullable=False),
        sa.Column("actor_user_id", sa.String(length=36), nullable=False),
        sa.Column("from_status", sa.String(length=40), nullable=False),
        sa.Column("to_status", sa.String(length=40), nullable=False),
        # MySQL does not permit defaults on TEXT columns.
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["application_id"], ["applications.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_application_decisions_application_created",
        "application_decisions",
        ["application_id", "created_at"],
        unique=False,
    )
    op.create_index("ix_application_decisions_actor_user_id", "application_decisions", ["actor_user_id"], unique=False)


def downgrade():
    op.drop_table("application_decisions")
