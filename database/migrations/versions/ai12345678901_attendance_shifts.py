"""Add tenant-scoped attendance shifts and assignments."""

import sqlalchemy as sa
from alembic import op

revision = "ai12345678901"
down_revision = "ah12345678901"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "work_shifts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column(
            "organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("code", sa.String(40), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("start_time", sa.String(5), nullable=False),
        sa.Column("end_time", sa.String(5), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.UniqueConstraint("organization_id", "code"),
    )
    op.create_index("ix_work_shifts_organization_id", "work_shifts", ["organization_id"])
    op.create_index("ix_work_shifts_active", "work_shifts", ["active"])
    op.create_table(
        "employee_shift_assignments",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column(
            "organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("employee_id", sa.String(36), sa.ForeignKey("employees.id", ondelete="CASCADE"), nullable=False),
        sa.Column("shift_id", sa.String(36), sa.ForeignKey("work_shifts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("effective_from", sa.DateTime(), nullable=False),
        sa.Column("effective_to", sa.DateTime()),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.UniqueConstraint("employee_id", "shift_id"),
    )
    op.create_index("ix_employee_shift_assignments_organization_id", "employee_shift_assignments", ["organization_id"])
    op.create_index("ix_employee_shift_assignments_employee_id", "employee_shift_assignments", ["employee_id"])
    op.create_index("ix_employee_shift_assignments_shift_id", "employee_shift_assignments", ["shift_id"])


def downgrade():
    op.drop_table("employee_shift_assignments")
    op.drop_table("work_shifts")
