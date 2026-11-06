"""Add administrative leave grant transactions."""

import sqlalchemy as sa
from alembic import op

revision = "am12345678901"
down_revision = "al12345678901"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "leave_grants",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column(
            "organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("employee_id", sa.String(36), sa.ForeignKey("employees.id", ondelete="CASCADE"), nullable=False),
        sa.Column("policy_id", sa.String(36), sa.ForeignKey("leave_policies.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("grant_year", sa.Integer(), nullable=False),
        sa.Column("days", sa.Float(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    for name, column in (
        ("organization_id", "organization_id"),
        ("employee_id", "employee_id"),
        ("policy_id", "policy_id"),
        ("grant_year", "grant_year"),
        ("active", "active"),
    ):
        op.create_index(f"ix_leave_grants_{name}", "leave_grants", [column])


def downgrade():
    op.drop_table("leave_grants")
