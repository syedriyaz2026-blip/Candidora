"""Add tenant-scoped learning and training records."""

import sqlalchemy as sa
from alembic import op

revision = "co12345678901"
down_revision = "cn12345678901"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "training_courses",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("code", sa.String(60), nullable=False),
        sa.Column("title", sa.String(180), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("duration_hours", sa.Float(), nullable=False, server_default="0"),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.UniqueConstraint("organization_id", "code"),
    )
    op.create_index("ix_training_courses_created_at", "training_courses", ["created_at"])
    op.create_index("ix_training_courses_organization_id", "training_courses", ["organization_id"])
    op.create_index("ix_training_courses_active", "training_courses", ["active"])
    op.create_table(
        "training_enrollments",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("course_id", sa.String(36), sa.ForeignKey("training_courses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("employee_id", sa.String(36), sa.ForeignKey("employees.id", ondelete="CASCADE"), nullable=False),
        sa.Column("assigned_by_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("status", sa.String(30), nullable=False, server_default="ENROLLED"),
        sa.Column("due_at", sa.DateTime()),
        sa.Column("completed_at", sa.DateTime()),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.UniqueConstraint("course_id", "employee_id"),
    )
    for name, columns in {
        "ix_training_enrollments_created_at": ["created_at"],
        "ix_training_enrollments_organization_id": ["organization_id"],
        "ix_training_enrollments_course_id": ["course_id"],
        "ix_training_enrollments_employee_id": ["employee_id"],
        "ix_training_enrollments_assigned_by_user_id": ["assigned_by_user_id"],
        "ix_training_enrollments_status": ["status"],
        "ix_training_enrollments_org_status": ["organization_id", "status"],
    }.items():
        op.create_index(name, "training_enrollments", columns)


def downgrade():
    for name in (
        "ix_training_enrollments_org_status",
        "ix_training_enrollments_created_at",
        "ix_training_enrollments_status",
        "ix_training_enrollments_assigned_by_user_id",
        "ix_training_enrollments_employee_id",
        "ix_training_enrollments_course_id",
        "ix_training_enrollments_organization_id",
    ):
        op.drop_index(name, table_name="training_enrollments")
    op.drop_table("training_enrollments")
    op.drop_index("ix_training_courses_active", table_name="training_courses")
    op.drop_index("ix_training_courses_created_at", table_name="training_courses")
    op.drop_index("ix_training_courses_organization_id", table_name="training_courses")
    op.drop_table("training_courses")
