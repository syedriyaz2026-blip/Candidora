"""Add managed-service incidents and lifecycle tracking."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.mysql import DATETIME

revision = "cw12345678901"
down_revision = "cv12345678901"
branch_labels = None
depends_on = None


def upgrade():
    timestamp = sa.DateTime().with_variant(DATETIME(fsp=6), "mysql")
    op.create_table("managed_service_incidents", sa.Column("id", sa.String(36), primary_key=True), sa.Column("created_at", timestamp, nullable=False), sa.Column("updated_at", timestamp, nullable=False), sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False), sa.Column("engagement_id", sa.String(36), sa.ForeignKey("managed_service_engagements.id", ondelete="CASCADE"), nullable=False), sa.Column("title", sa.String(180), nullable=False), sa.Column("severity", sa.String(20), nullable=False, server_default="MEDIUM"), sa.Column("status", sa.String(30), nullable=False, server_default="OPEN"), sa.Column("assigned_to_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL")), sa.Column("sla_due_at", timestamp), sa.Column("resolved_at", timestamp), sa.Column("description", sa.Text(), nullable=False, server_default=""))
    for name, columns in {"ix_managed_service_incidents_created_at": ["created_at"], "ix_managed_service_incidents_organization_id": ["organization_id"], "ix_managed_service_incidents_engagement_id": ["engagement_id"], "ix_managed_service_incidents_assigned_to_id": ["assigned_to_id"], "ix_managed_service_incidents_sla_due_at": ["sla_due_at"], "ix_managed_service_incidents_severity": ["severity"], "ix_managed_service_incidents_status": ["status"], "ix_managed_incidents_org_status": ["organization_id", "status"]}.items():
        op.create_index(name, "managed_service_incidents", columns)


def downgrade():
    op.drop_table("managed_service_incidents")
