"""add local leave encashment records"""

import sqlalchemy as sa
from alembic import op

revision = "aq12345678901"
down_revision = "ap12345678901"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "leave_encashments",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column(
            "organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("employee_id", sa.String(36), sa.ForeignKey("employees.id", ondelete="CASCADE"), nullable=False),
        sa.Column("policy_id", sa.String(36), sa.ForeignKey("leave_policies.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("leave_year", sa.Integer(), nullable=False),
        sa.Column("days", sa.Float(), nullable=False),
        sa.Column("daily_rate", sa.Float(), nullable=False, server_default="0"),
        sa.Column("amount", sa.Float(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(30), nullable=False, server_default="PENDING"),
        sa.Column("decided_by", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("decision_note", sa.Text(), nullable=False, server_default=""),
    )
    for name in ("organization_id", "employee_id", "policy_id", "leave_year", "status"):
        op.create_index(f"ix_leave_encashments_{name}", "leave_encashments", [name])


def downgrade():
    op.drop_table("leave_encashments")
