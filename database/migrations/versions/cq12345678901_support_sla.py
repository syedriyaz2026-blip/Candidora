"""Add configurable tenant support SLA policies and ticket due times."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.mysql import DATETIME

revision = "cq12345678901"
down_revision = "cp12345678901"
branch_labels = None
depends_on = None


def upgrade():
    timestamp = sa.DateTime().with_variant(DATETIME(fsp=6), "mysql")
    op.add_column("support_tickets", sa.Column("sla_due_at", timestamp))
    op.add_column("support_tickets", sa.Column("sla_breached_at", timestamp))
    op.create_index("ix_support_tickets_sla_due_at", "support_tickets", ["sla_due_at"])
    op.create_table(
        "support_sla_policies",
        sa.Column("id", sa.String(36), primary_key=True), sa.Column("created_at", timestamp, nullable=False),
        sa.Column("updated_at", timestamp, nullable=False),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE")),
        sa.Column("agency_id", sa.String(36), sa.ForeignKey("agencies.id", ondelete="CASCADE")),
        sa.Column("priority", sa.String(10), nullable=False), sa.Column("response_minutes", sa.Integer(), nullable=False),
        sa.Column("resolution_minutes", sa.Integer(), nullable=False), sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.UniqueConstraint("organization_id", "agency_id", "priority"),
        sa.CheckConstraint("priority IN ('LOW','NORMAL','HIGH')", name="ck_support_sla_priority"),
        sa.CheckConstraint("response_minutes >= 1 AND resolution_minutes >= response_minutes", name="ck_support_sla_minutes"),
        sa.CheckConstraint("organization_id IS NULL OR agency_id IS NULL", name="ck_support_sla_single_tenant"),
    )
    for name, columns in {
        "ix_support_sla_policies_created_at": ["created_at"], "ix_support_sla_policies_organization_id": ["organization_id"],
        "ix_support_sla_policies_agency_id": ["agency_id"], "ix_support_sla_policies_active": ["active"],
    }.items(): op.create_index(name, "support_sla_policies", columns)


def downgrade():
    op.drop_table("support_sla_policies")
    op.drop_index("ix_support_tickets_sla_due_at", table_name="support_tickets")
    op.drop_column("support_tickets", "sla_breached_at")
    op.drop_column("support_tickets", "sla_due_at")
