"""Add tenant-scoped statutory configuration records."""

import sqlalchemy as sa
from alembic import op

revision = "z12345678901"
down_revision = "y12345678901"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "statutory_configurations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column(
            "organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("config_type", sa.String(40), nullable=False),
        sa.Column("code", sa.String(80), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("state", sa.String(80), nullable=False, server_default="ALL"),
        sa.Column("settings", sa.JSON(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.UniqueConstraint("organization_id", "config_type", "code"),
    )
    for name, column in (("organization_id", "organization_id"), ("config_type", "config_type"), ("active", "active")):
        op.create_index(f"ix_statutory_configurations_{name}", "statutory_configurations", [column])


def downgrade():
    op.drop_table("statutory_configurations")
