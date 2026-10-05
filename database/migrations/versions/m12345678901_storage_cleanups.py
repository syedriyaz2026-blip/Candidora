"""Add durable storage cleanup intents."""

import sqlalchemy as sa
from alembic import op

revision = "m12345678901"
down_revision = "l12345678901"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "storage_cleanups",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("storage_key", sa.String(length=500), nullable=False),
        sa.Column("reason", sa.String(length=80), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("max_attempts", sa.Integer(), nullable=False),
        sa.Column("available_at", sa.DateTime(), nullable=False),
        sa.Column("lease_until", sa.DateTime(), nullable=True),
        sa.Column("error", sa.String(length=400), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("storage_key"),
    )
    op.create_index("ix_storage_cleanups_created_at", "storage_cleanups", ["created_at"])
    op.create_index("ix_storage_cleanups_status", "storage_cleanups", ["status"])
    op.create_index("ix_storage_cleanups_available_at", "storage_cleanups", ["available_at"])
    op.create_index("ix_storage_cleanups_status_available", "storage_cleanups", ["status", "available_at"])


def downgrade():
    op.drop_index("ix_storage_cleanups_status_available", table_name="storage_cleanups")
    op.drop_index("ix_storage_cleanups_available_at", table_name="storage_cleanups")
    op.drop_index("ix_storage_cleanups_status", table_name="storage_cleanups")
    op.drop_index("ix_storage_cleanups_created_at", table_name="storage_cleanups")
    op.drop_table("storage_cleanups")
