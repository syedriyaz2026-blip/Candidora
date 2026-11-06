"""add payroll loans"""

import sqlalchemy as sa
from alembic import op

revision = "ap12345678901"
down_revision = "ao12345678901"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "payroll_loans",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("organization_id", sa.String(length=36), nullable=False),
        sa.Column("employee_id", sa.String(length=36), nullable=False),
        sa.Column("principal", sa.Float(), nullable=False),
        sa.Column("installments", sa.Integer(), nullable=False),
        sa.Column("interest_rate", sa.Float(), nullable=False),
        sa.Column("outstanding", sa.Float(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["employee_id"], ["employees.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_payroll_loans_organization_id", "payroll_loans", ["organization_id"])
    op.create_index("ix_payroll_loans_employee_id", "payroll_loans", ["employee_id"])
    op.create_index("ix_payroll_loans_status", "payroll_loans", ["status"])


def downgrade():
    op.drop_index("ix_payroll_loans_status", table_name="payroll_loans")
    op.drop_index("ix_payroll_loans_employee_id", table_name="payroll_loans")
    op.drop_index("ix_payroll_loans_organization_id", table_name="payroll_loans")
    op.drop_table("payroll_loans")
