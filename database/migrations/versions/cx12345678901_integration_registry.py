"""Add tenant-scoped encrypted integration registry."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.mysql import DATETIME

revision = "cx12345678901"
down_revision = "cw12345678901"
branch_labels = None
depends_on = None


def upgrade():
    timestamp = sa.DateTime().with_variant(DATETIME(fsp=6), "mysql")
    op.create_table("organization_integration_connections", sa.Column("id", sa.String(36), primary_key=True), sa.Column("created_at", timestamp, nullable=False), sa.Column("updated_at", timestamp, nullable=False), sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False), sa.Column("provider", sa.String(60), nullable=False), sa.Column("status", sa.String(30), nullable=False, server_default="CONFIGURED"), sa.Column("encrypted_secret", sa.Text(), nullable=False), sa.Column("config", sa.JSON(), nullable=False), sa.Column("last_sync_at", timestamp), sa.Column("last_error", sa.Text(), nullable=False, server_default=""), sa.UniqueConstraint("organization_id", "provider"))
    for name, columns in {"ix_organization_integration_connections_created_at": ["created_at"], "ix_organization_integration_connections_organization_id": ["organization_id"], "ix_organization_integration_connections_status": ["status"]}.items():
        op.create_index(name, "organization_integration_connections", columns)


def downgrade():
    op.drop_table("organization_integration_connections")
