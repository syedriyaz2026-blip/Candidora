"""Add tenant-scoped international recruitment mobility cases."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.mysql import DATETIME

revision = "ct12345678901"
down_revision = "cs12345678901"
branch_labels = None
depends_on = None


def upgrade():
    timestamp = sa.DateTime().with_variant(DATETIME(fsp=6), "mysql")
    op.create_table("international_mobility_cases", sa.Column("id", sa.String(36), primary_key=True), sa.Column("created_at", timestamp, nullable=False), sa.Column("updated_at", timestamp, nullable=False), sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False), sa.Column("candidate_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False), sa.Column("employee_id", sa.String(36), sa.ForeignKey("employees.id", ondelete="SET NULL")), sa.Column("job_id", sa.String(36), sa.ForeignKey("jobs.id", ondelete="SET NULL")), sa.Column("destination_country", sa.String(2), nullable=False), sa.Column("visa_type", sa.String(100), nullable=False), sa.Column("status", sa.String(30), nullable=False, server_default="DRAFT"), sa.Column("target_start_date", timestamp), sa.Column("document_checklist", sa.JSON(), nullable=False), sa.Column("notes", sa.Text(), nullable=False, server_default=""), sa.Column("filing_verified", sa.Boolean(), nullable=False, server_default=sa.false()))
    for name, columns in {"ix_international_mobility_cases_created_at": ["created_at"], "ix_international_mobility_cases_organization_id": ["organization_id"], "ix_international_mobility_cases_candidate_user_id": ["candidate_user_id"], "ix_international_mobility_cases_employee_id": ["employee_id"], "ix_international_mobility_cases_job_id": ["job_id"], "ix_international_mobility_cases_status": ["status"], "ix_mobility_cases_org_status": ["organization_id", "status"], "ix_mobility_cases_candidate": ["candidate_user_id", "status"]}.items():
        op.create_index(name, "international_mobility_cases", columns)


def downgrade():
    op.drop_table("international_mobility_cases")
