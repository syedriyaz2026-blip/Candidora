"""Add attendance regularization requests and approvals."""

import sqlalchemy as sa
from alembic import op

revision = "y12345678901"
down_revision = "x12345678901"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "attendance_regularizations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column(
            "attendance_id", sa.String(36), sa.ForeignKey("attendance_records.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("employee_id", sa.String(36), sa.ForeignKey("employees.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("requested_status", sa.String(30), nullable=False),
        sa.Column("requested_hours", sa.Float(), nullable=False, server_default="0"),
        # MySQL does not allow defaults on TEXT columns. The ORM supplies the
        # empty-string default when creating a request.
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("status", sa.String(30), nullable=False, server_default="PENDING"),
        sa.Column("decided_by", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("decision_note", sa.Text(), nullable=False),
    )
    for name, column in (
        ("attendance_id", "attendance_id"),
        ("employee_id", "employee_id"),
        ("organization_id", "organization_id"),
        ("status", "status"),
    ):
        op.create_index(f"ix_attendance_regularizations_{name}", "attendance_regularizations", [column])


def downgrade():
    op.drop_table("attendance_regularizations")
