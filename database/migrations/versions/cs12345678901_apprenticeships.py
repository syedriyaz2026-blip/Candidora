"""Add tenant-scoped apprenticeship programmes and agreements."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.mysql import DATETIME

revision = "cs12345678901"
down_revision = "cr12345678901"
branch_labels = None
depends_on = None


def upgrade():
    timestamp = sa.DateTime().with_variant(DATETIME(fsp=6), "mysql")
    op.create_table("apprenticeship_programs", sa.Column("id", sa.String(36), primary_key=True), sa.Column("created_at", timestamp, nullable=False), sa.Column("updated_at", timestamp, nullable=False), sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False), sa.Column("code", sa.String(60), nullable=False), sa.Column("title", sa.String(180), nullable=False), sa.Column("occupation", sa.String(160), nullable=False, server_default=""), sa.Column("duration_months", sa.Integer(), nullable=False, server_default="12"), sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()), sa.UniqueConstraint("organization_id", "code"))
    for name, columns in {"ix_apprenticeship_programs_created_at": ["created_at"], "ix_apprenticeship_programs_organization_id": ["organization_id"], "ix_apprenticeship_programs_active": ["active"]}.items():
        op.create_index(name, "apprenticeship_programs", columns)
    op.create_table("apprenticeship_agreements", sa.Column("id", sa.String(36), primary_key=True), sa.Column("created_at", timestamp, nullable=False), sa.Column("updated_at", timestamp, nullable=False), sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False), sa.Column("program_id", sa.String(36), sa.ForeignKey("apprenticeship_programs.id", ondelete="RESTRICT"), nullable=False), sa.Column("training_course_id", sa.String(36), sa.ForeignKey("training_courses.id", ondelete="SET NULL")), sa.Column("employee_id", sa.String(36), sa.ForeignKey("employees.id", ondelete="CASCADE"), nullable=False), sa.Column("agreement_number", sa.String(80), nullable=False), sa.Column("status", sa.String(20), nullable=False, server_default="DRAFT"), sa.Column("start_date", timestamp, nullable=False), sa.Column("end_date", timestamp), sa.Column("stipend_monthly", sa.Float(), nullable=False, server_default="0"), sa.Column("external_reference", sa.String(160), nullable=False, server_default=""), sa.Column("evidence", sa.JSON(), nullable=False), sa.UniqueConstraint("organization_id", "agreement_number"), sa.UniqueConstraint("program_id", "employee_id"))
    for name, columns in {"ix_apprenticeship_agreements_created_at": ["created_at"], "ix_apprenticeship_agreements_organization_id": ["organization_id"], "ix_apprenticeship_agreements_program_id": ["program_id"], "ix_apprenticeship_agreements_training_course_id": ["training_course_id"], "ix_apprenticeship_agreements_employee_id": ["employee_id"], "ix_apprenticeship_agreements_status": ["status"], "ix_apprenticeship_agreements_org_status": ["organization_id", "status"]}.items():
        op.create_index(name, "apprenticeship_agreements", columns)


def downgrade():
    op.drop_table("apprenticeship_agreements")
    op.drop_table("apprenticeship_programs")
