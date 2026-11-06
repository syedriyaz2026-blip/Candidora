"""Add local statutory compliance locations."""

import sqlalchemy as sa
from alembic import op

revision = "ak12345678901"
down_revision = "aj12345678901"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "statutory_locations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column(
            "organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("code", sa.String(40), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("state", sa.String(80), nullable=False, server_default=""),
        sa.Column("address", sa.String(500), nullable=False, server_default=""),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.UniqueConstraint("organization_id", "code"),
    )
    op.create_index("ix_statutory_locations_organization_id", "statutory_locations", ["organization_id"])
    op.create_index("ix_statutory_locations_active", "statutory_locations", ["active"])


def downgrade():
    op.drop_table("statutory_locations")
