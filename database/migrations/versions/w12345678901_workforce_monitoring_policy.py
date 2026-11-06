"""Add privacy-safe workforce monitoring policy configuration."""

import sqlalchemy as sa
from alembic import op

revision = "w12345678901"
down_revision = "f41034e9ae2a"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "workforce_monitoring_policies",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column(
            "organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("status", sa.String(30), nullable=False, server_default="DRAFT"),
        sa.Column("collection_mode", sa.String(30), nullable=False, server_default="ATTENDANCE_ONLY"),
        sa.Column("consent_required", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("idle_threshold_minutes", sa.Integer(), nullable=False, server_default="15"),
        sa.Column("retention_days", sa.Integer(), nullable=False, server_default="90"),
        sa.Column("allowed_signals", sa.JSON(), nullable=False),
        sa.Column("prohibited_signals", sa.JSON(), nullable=False),
        sa.Column("published_by", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("published_at", sa.DateTime()),
        sa.UniqueConstraint("organization_id"),
    )
    op.create_index(
        "ix_workforce_monitoring_policies_organization_id", "workforce_monitoring_policies", ["organization_id"]
    )
    op.create_index("ix_workforce_monitoring_policies_status", "workforce_monitoring_policies", ["status"])


def downgrade():
    op.drop_table("workforce_monitoring_policies")
