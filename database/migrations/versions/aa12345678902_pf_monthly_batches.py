"""Add tenant-scoped PF monthly processing batches."""

import sqlalchemy as sa
from alembic import op

revision = "aa12345678902"
down_revision = "aa12345678901"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "pf_monthly_batches",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column(
            "organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("period_year", sa.Integer(), nullable=False),
        sa.Column("period_month", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(30), nullable=False, server_default="UPLOADED"),
        sa.Column("rows", sa.JSON(), nullable=False),
        sa.Column("errors", sa.JSON(), nullable=False),
        sa.Column("totals", sa.JSON(), nullable=False),
        sa.UniqueConstraint("organization_id", "period_year", "period_month"),
    )
    op.create_index("ix_pf_monthly_batches_organization_id", "pf_monthly_batches", ["organization_id"])
    op.create_index("ix_pf_monthly_batches_status", "pf_monthly_batches", ["status"])


def downgrade():
    op.drop_table("pf_monthly_batches")
