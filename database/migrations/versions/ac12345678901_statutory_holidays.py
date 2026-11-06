"""Add tenant-scoped statutory holidays."""

import sqlalchemy as sa
from alembic import op

revision = "ac12345678901"
down_revision = "ab12345678901"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "statutory_holidays",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column(
            "organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("holiday_date", sa.DateTime(), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("state", sa.String(80), nullable=False, server_default="ALL"),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.UniqueConstraint("organization_id", "holiday_date", "state"),
    )
    op.create_index("ix_statutory_holidays_organization_id", "statutory_holidays", ["organization_id"])
    op.create_index("ix_statutory_holidays_holiday_date", "statutory_holidays", ["holiday_date"])
    op.create_index("ix_statutory_holidays_active", "statutory_holidays", ["active"])


def downgrade():
    op.drop_table("statutory_holidays")
