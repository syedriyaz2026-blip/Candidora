"""Add notification deduplication and delivery tracking."""

import sqlalchemy as sa
from alembic import op

revision = "e9ab3c456789"
down_revision = "d8fa2b345678"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("notifications", sa.Column("dedupe_key", sa.String(length=160), nullable=False, server_default=""))
    op.create_index("ix_notifications_dedupe_key", "notifications", ["dedupe_key"], unique=False)
    op.create_table(
        "notification_deliveries",
        sa.Column("notification_id", sa.String(length=36), nullable=False),
        sa.Column("channel", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="PENDING"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("available_at", sa.DateTime(), nullable=False),
        sa.Column("error", sa.String(length=400), nullable=True),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["notification_id"], ["notifications.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("notification_id", "channel"),
    )
    op.create_index(
        "ix_notification_deliveries_notification_id", "notification_deliveries", ["notification_id"], unique=False
    )
    op.create_index(
        "ix_notification_deliveries_available_at", "notification_deliveries", ["available_at"], unique=False
    )
    op.create_index(
        "ix_notification_deliveries_status", "notification_deliveries", ["status", "available_at"], unique=False
    )


def downgrade():
    op.drop_index("ix_notification_deliveries_status", table_name="notification_deliveries")
    op.drop_index("ix_notification_deliveries_available_at", table_name="notification_deliveries")
    op.drop_index("ix_notification_deliveries_notification_id", table_name="notification_deliveries")
    op.drop_table("notification_deliveries")
    op.drop_index("ix_notifications_dedupe_key", table_name="notifications")
    op.drop_column("notifications", "dedupe_key")
