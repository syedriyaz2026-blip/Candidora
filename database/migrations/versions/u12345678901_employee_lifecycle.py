"""Add connected employee lifecycle, compliance, leave and payroll tables."""

import sqlalchemy as sa
from alembic import op

revision = "u12345678901"
down_revision = "t12345678901"
branch_labels = None
depends_on = None


def base(name):
    return [
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    ]


def upgrade():
    op.create_table(
        "employee_documents",
        *base("employee_documents"),
        sa.Column("employee_id", sa.String(36), sa.ForeignKey("employees.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("document_type", sa.String(50), nullable=False),
        sa.Column("storage_key", sa.String(255), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("expires_at", sa.DateTime()),
        sa.Column("verified_by", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("verified_at", sa.DateTime()),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
    )
    op.create_table(
        "leave_policies",
        *base("leave_policies"),
        sa.Column(
            "organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("leave_type", sa.String(40), nullable=False),
        sa.Column("annual_days", sa.Float(), nullable=False),
        sa.Column("requires_approval", sa.Boolean(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
    )
    op.create_table(
        "leave_requests",
        *base("leave_requests"),
        sa.Column("employee_id", sa.String(36), sa.ForeignKey("employees.id", ondelete="CASCADE"), nullable=False),
        sa.Column("policy_id", sa.String(36), sa.ForeignKey("leave_policies.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("start_date", sa.DateTime(), nullable=False),
        sa.Column("end_date", sa.DateTime(), nullable=False),
        sa.Column("days", sa.Float(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("decided_by", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("decision_note", sa.Text(), nullable=False),
    )
    op.create_table(
        "attendance_records",
        *base("attendance_records"),
        sa.Column("employee_id", sa.String(36), sa.ForeignKey("employees.id", ondelete="CASCADE"), nullable=False),
        sa.Column("work_date", sa.DateTime(), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("hours", sa.Float(), nullable=False),
        sa.Column("source", sa.String(30), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.UniqueConstraint("employee_id", "work_date"),
    )
    op.create_table(
        "salary_structures",
        *base("salary_structures"),
        sa.Column("employee_id", sa.String(36), sa.ForeignKey("employees.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("components", sa.JSON(), nullable=False),
        sa.Column("effective_from", sa.DateTime(), nullable=False),
        sa.Column("effective_to", sa.DateTime()),
        sa.Column("status", sa.String(30), nullable=False),
    )
    op.create_table(
        "payroll_runs",
        *base("payroll_runs"),
        sa.Column(
            "organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("period_start", sa.DateTime(), nullable=False),
        sa.Column("period_end", sa.DateTime(), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("totals", sa.JSON(), nullable=False),
    )
    op.create_table(
        "payroll_entries",
        *base("payroll_entries"),
        sa.Column(
            "payroll_run_id", sa.String(36), sa.ForeignKey("payroll_runs.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("employee_id", sa.String(36), sa.ForeignKey("employees.id", ondelete="CASCADE"), nullable=False),
        sa.Column("earnings", sa.JSON(), nullable=False),
        sa.Column("deductions", sa.JSON(), nullable=False),
        sa.Column("gross", sa.Float(), nullable=False),
        sa.Column("net", sa.Float(), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.UniqueConstraint("payroll_run_id", "employee_id"),
    )
    op.create_table(
        "performance_cycles",
        *base("performance_cycles"),
        sa.Column(
            "organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("starts_at", sa.DateTime(), nullable=False),
        sa.Column("ends_at", sa.DateTime(), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
    )
    op.create_table(
        "performance_reviews",
        *base("performance_reviews"),
        sa.Column(
            "cycle_id", sa.String(36), sa.ForeignKey("performance_cycles.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("employee_id", sa.String(36), sa.ForeignKey("employees.id", ondelete="CASCADE"), nullable=False),
        sa.Column("reviewer_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("goals", sa.JSON(), nullable=False),
        sa.Column("rating", sa.Float()),
        sa.Column("status", sa.String(30), nullable=False),
    )
    op.create_table(
        "exit_cases",
        *base("exit_cases"),
        sa.Column("employee_id", sa.String(36), sa.ForeignKey("employees.id", ondelete="CASCADE"), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("requested_at", sa.DateTime(), nullable=False),
        sa.Column("last_working_day", sa.DateTime()),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("checklist", sa.JSON(), nullable=False),
        sa.Column("settlement", sa.JSON(), nullable=False),
    )


def downgrade():
    for table in [
        "exit_cases",
        "performance_reviews",
        "performance_cycles",
        "payroll_entries",
        "payroll_runs",
        "salary_structures",
        "attendance_records",
        "leave_requests",
        "leave_policies",
        "employee_documents",
    ]:
        op.drop_table(table)
