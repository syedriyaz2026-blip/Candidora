"""Add tenant-scoped payroll advances."""

import sqlalchemy as sa
from alembic import op

revision = "ad12345678901"
down_revision = "ac12345678901"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "payroll_advances",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column(
            "organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("employee_id", sa.String(36), sa.ForeignKey("employees.id", ondelete="CASCADE"), nullable=False),
        sa.Column("amount", sa.Float(), nullable=False),
        sa.Column("installments", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("outstanding", sa.Float(), nullable=False),
        sa.Column("status", sa.String(30), nullable=False, server_default="ACTIVE"),
        sa.Column("note", sa.Text(), nullable=False),
    )
    op.create_index("ix_payroll_advances_organization_id", "payroll_advances", ["organization_id"])
    op.create_index("ix_payroll_advances_employee_id", "payroll_advances", ["employee_id"])
    op.create_index("ix_payroll_advances_status", "payroll_advances", ["status"])


def downgrade():
    op.drop_table("payroll_advances")
