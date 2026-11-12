"""Add the bounded M25 support desk, retaining the existing audit event store."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.mysql import DATETIME

revision = "cl12345678901"
down_revision = "ck12345678901"
branch_labels = None
depends_on = None


def record_columns():
    timestamp = sa.DateTime().with_variant(DATETIME(fsp=6), "mysql")
    return [sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("created_at", timestamp, nullable=False),
            sa.Column("updated_at", timestamp, nullable=False)]


def upgrade():
    op.create_table(
        "support_tickets", *record_columns(),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE")),
        sa.Column("agency_id", sa.String(36), sa.ForeignKey("agencies.id", ondelete="CASCADE")),
        sa.Column("requester_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("assigned_to_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("subject", sa.String(160), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("category", sa.String(24), nullable=False),
        sa.Column("priority", sa.String(10), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.CheckConstraint("status IN ('OPEN','IN_PROGRESS','WAITING_ON_REQUESTER','RESOLVED','CLOSED')",
                           name="ck_support_status"),
        sa.CheckConstraint("priority IN ('LOW','NORMAL','HIGH')", name="ck_support_priority"),
        sa.CheckConstraint("category IN ('ACCOUNT','APPLICATION','EMPLOYMENT','TECHNICAL','OTHER')",
                           name="ck_support_category"),
        sa.CheckConstraint("version >= 1", name="ck_support_version"),
        sa.CheckConstraint("organization_id IS NULL OR agency_id IS NULL", name="ck_support_single_tenant"),
    )
    op.create_index("ix_support_tickets_created_at", "support_tickets", ["created_at"])
    op.create_index("ix_support_tickets_assigned_to_id", "support_tickets", ["assigned_to_id"])
    op.create_index("ix_support_tenant_status", "support_tickets", ["organization_id", "status", "updated_at"])
    op.create_index("ix_support_agency_status", "support_tickets", ["agency_id", "status", "updated_at"])
    op.create_index("ix_support_requester_updated", "support_tickets", ["requester_id", "updated_at"])
    op.create_table(
        "support_replies", *record_columns(),
        sa.Column("ticket_id", sa.String(36), sa.ForeignKey("support_tickets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("author_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("author_kind", sa.String(10), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
    )
    op.create_index("ix_support_replies_created_at", "support_replies", ["created_at"])
    op.create_index("ix_support_replies_ticket_created", "support_replies", ["ticket_id", "created_at", "id"])
    # Permission definitions and role grants are reconciled by the existing startup init_rbac.


def downgrade():
    op.drop_table("support_replies")
    op.drop_table("support_tickets")
