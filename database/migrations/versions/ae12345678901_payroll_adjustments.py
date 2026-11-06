"""Add typed tenant-scoped payroll adjustments."""

import sqlalchemy as sa
from alembic import op

revision = "ae12345678901"
down_revision = "ad12345678901"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "payroll_adjustments",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column(
            "organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("employee_id", sa.String(36), sa.ForeignKey("employees.id", ondelete="CASCADE"), nullable=False),
        sa.Column("adjustment_type", sa.String(30), nullable=False),
        sa.Column("amount", sa.Float(), nullable=False),
        sa.Column("period_year", sa.Integer(), nullable=False),
        sa.Column("period_month", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(30), nullable=False, server_default="PENDING"),
        sa.Column("note", sa.Text(), nullable=False),
    )
    op.create_index("ix_payroll_adjustments_organization_id", "payroll_adjustments", ["organization_id"])
    op.create_index("ix_payroll_adjustments_employee_id", "payroll_adjustments", ["employee_id"])
    op.create_index("ix_payroll_adjustments_adjustment_type", "payroll_adjustments", ["adjustment_type"])
    op.create_index("ix_payroll_adjustments_status", "payroll_adjustments", ["status"])


def downgrade():
    op.drop_table("payroll_adjustments")
