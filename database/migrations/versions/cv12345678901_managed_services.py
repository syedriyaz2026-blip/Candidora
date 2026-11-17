"""Add tenant-scoped managed-service engagements."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.mysql import DATETIME

revision = "cv12345678901"
down_revision = "cu12345678901"
branch_labels = None
depends_on = None


def upgrade():
    timestamp = sa.DateTime().with_variant(DATETIME(fsp=6), "mysql")
    op.create_table("managed_service_engagements", sa.Column("id", sa.String(36), primary_key=True), sa.Column("created_at", timestamp, nullable=False), sa.Column("updated_at", timestamp, nullable=False), sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False), sa.Column("client_organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="SET NULL")), sa.Column("project_id", sa.String(36), sa.ForeignKey("employee_projects.id", ondelete="SET NULL")), sa.Column("name", sa.String(180), nullable=False), sa.Column("service_type", sa.String(80), nullable=False), sa.Column("status", sa.String(30), nullable=False, server_default="PLANNED"), sa.Column("sla_hours", sa.Integer(), nullable=False, server_default="24"), sa.Column("start_date", timestamp), sa.Column("end_date", timestamp), sa.Column("notes", sa.Text(), nullable=False, server_default=""))
    for name, columns in {"ix_managed_service_engagements_created_at": ["created_at"], "ix_managed_service_engagements_organization_id": ["organization_id"], "ix_managed_service_engagements_client_organization_id": ["client_organization_id"], "ix_managed_service_engagements_project_id": ["project_id"], "ix_managed_service_engagements_status": ["status"], "ix_managed_services_org_status": ["organization_id", "status"]}.items():
        op.create_index(name, "managed_service_engagements", columns)


def downgrade():
    op.drop_table("managed_service_engagements")
