"""Add privacy-first patient support cases."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.mysql import DATETIME

revision = "cy12345678901"
down_revision = "cx12345678901"
branch_labels = None
depends_on = None


def upgrade():
    timestamp = sa.DateTime().with_variant(DATETIME(fsp=6), "mysql")
    op.create_table("patient_support_cases", sa.Column("id", sa.String(36), primary_key=True), sa.Column("created_at", timestamp, nullable=False), sa.Column("updated_at", timestamp, nullable=False), sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False), sa.Column("patient_reference", sa.String(160), nullable=False), sa.Column("service_type", sa.String(100), nullable=False), sa.Column("status", sa.String(30), nullable=False, server_default="OPEN"), sa.Column("assigned_to_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL")), sa.Column("sla_due_at", timestamp), sa.Column("consent_recorded", sa.Boolean(), nullable=False, server_default=sa.false()), sa.Column("notes", sa.Text(), nullable=False, server_default=""))
    for name, columns in {"ix_patient_support_cases_created_at": ["created_at"], "ix_patient_support_cases_organization_id": ["organization_id"], "ix_patient_support_cases_assigned_to_id": ["assigned_to_id"], "ix_patient_support_cases_sla_due_at": ["sla_due_at"], "ix_patient_support_cases_status": ["status"], "ix_patient_support_org_status": ["organization_id", "status"]}.items():
        op.create_index(name, "patient_support_cases", columns)


def downgrade():
    op.drop_table("patient_support_cases")
