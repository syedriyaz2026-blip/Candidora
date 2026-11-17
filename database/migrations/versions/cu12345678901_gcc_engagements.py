"""Add tenant-scoped GCC/Nano-GCC engagement planning."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.mysql import DATETIME

revision = "cu12345678901"
down_revision = "ct12345678901"
branch_labels = None
depends_on = None


def upgrade():
    timestamp = sa.DateTime().with_variant(DATETIME(fsp=6), "mysql")
    op.create_table("gcc_engagements", sa.Column("id", sa.String(36), primary_key=True), sa.Column("created_at", timestamp, nullable=False), sa.Column("updated_at", timestamp, nullable=False), sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False), sa.Column("name", sa.String(180), nullable=False), sa.Column("operating_country", sa.String(2), nullable=False), sa.Column("stage", sa.String(30), nullable=False, server_default="FEASIBILITY"), sa.Column("target_headcount", sa.Integer(), nullable=False, server_default="0"), sa.Column("planned_start_date", timestamp), sa.Column("notes", sa.Text(), nullable=False, server_default=""), sa.Column("provider_verified", sa.Boolean(), nullable=False, server_default=sa.false()))
    for name, columns in {"ix_gcc_engagements_created_at": ["created_at"], "ix_gcc_engagements_organization_id": ["organization_id"], "ix_gcc_engagements_stage": ["stage"], "ix_gcc_engagements_org_stage": ["organization_id", "stage"]}.items():
        op.create_index(name, "gcc_engagements", columns)


def downgrade():
    op.drop_table("gcc_engagements")
