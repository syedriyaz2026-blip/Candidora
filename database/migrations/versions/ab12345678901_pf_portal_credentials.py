"""Add encrypted tenant-scoped PF portal credentials."""

import sqlalchemy as sa
from alembic import op

revision = "ab12345678901"
down_revision = "aa12345678901"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "pf_portal_credentials",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column(
            "organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("portal", sa.String(40), nullable=False),
        sa.Column("username", sa.String(160), nullable=False),
        sa.Column("encrypted_secret", sa.Text(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.UniqueConstraint("organization_id", "portal"),
    )
    op.create_index("ix_pf_portal_credentials_organization_id", "pf_portal_credentials", ["organization_id"])
    op.create_index("ix_pf_portal_credentials_active", "pf_portal_credentials", ["active"])


def downgrade():
    op.drop_table("pf_portal_credentials")
