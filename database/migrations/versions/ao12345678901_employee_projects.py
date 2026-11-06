"""Add employee project assignments."""

import sqlalchemy as sa
from alembic import op

revision = "ao12345678901"
down_revision = "an12345678901"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "employee_projects",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column(
            "organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("employee_id", sa.String(36), sa.ForeignKey("employees.id", ondelete="CASCADE"), nullable=False),
        sa.Column("project_code", sa.String(80), nullable=False),
        sa.Column("project_name", sa.String(160), nullable=False),
        sa.Column("role", sa.String(120), nullable=False, server_default=""),
        sa.Column("starts_at", sa.DateTime(), nullable=False),
        sa.Column("ends_at", sa.DateTime(), nullable=True),
        sa.Column("status", sa.String(30), nullable=False, server_default="ACTIVE"),
    )
    for name in ("organization_id", "employee_id", "project_code", "status"):
        op.create_index(f"ix_employee_projects_{name}", "employee_projects", [name])


def downgrade():
    op.drop_table("employee_projects")
