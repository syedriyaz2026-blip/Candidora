"""Add tenant-scoped workforce deployment records."""

import sqlalchemy as sa
from alembic import op

revision = "cn12345678901"
down_revision = "cm12345678901"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "workforce_deployments",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("employee_id", sa.String(36), sa.ForeignKey("employees.id", ondelete="CASCADE"), nullable=False),
        sa.Column("client_organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="SET NULL")),
        sa.Column("job_id", sa.String(36), sa.ForeignKey("jobs.id", ondelete="SET NULL")),
        sa.Column("title", sa.String(160), nullable=False, server_default=""),
        sa.Column("status", sa.String(30), nullable=False, server_default="PLANNED"),
        sa.Column("utilization_percent", sa.Float(), nullable=False, server_default="100"),
        sa.Column("start_date", sa.DateTime()),
        sa.Column("end_date", sa.DateTime()),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
    )
    op.create_index("ix_workforce_deployments_org_status", "workforce_deployments", ["organization_id", "status"])
    op.create_index("ix_workforce_deployments_employee_status", "workforce_deployments", ["employee_id", "status"])
    for column in ("created_at", "organization_id", "employee_id", "client_organization_id", "job_id", "status"):
        op.create_index(f"ix_workforce_deployments_{column}", "workforce_deployments", [column])


def downgrade():
    for column in ("status", "job_id", "client_organization_id", "employee_id", "organization_id", "created_at"):
        op.drop_index(f"ix_workforce_deployments_{column}", table_name="workforce_deployments")
    op.drop_index("ix_workforce_deployments_employee_status", table_name="workforce_deployments")
    op.drop_index("ix_workforce_deployments_org_status", table_name="workforce_deployments")
    op.drop_table("workforce_deployments")
