"""Complete tenant webhook, notification, and storage governance metadata."""

import sqlalchemy as sa
from alembic import op

revision = "bd12345678901"
down_revision = "bc12345678901"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("notification_deliveries") as batch:
        batch.add_column(sa.Column("provider_id", sa.String(length=200), nullable=True))
        batch.add_column(sa.Column("response_code", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("delivered_at", sa.DateTime(), nullable=True))
        batch.add_column(sa.Column("metadata", sa.JSON(), nullable=True))

    op.create_table(
        "notification_endpoints",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("channel", sa.String(length=20), nullable=False),
        sa.Column("address", sa.String(length=500), nullable=False),
        sa.Column("provider", sa.String(length=40), nullable=False, server_default="generic"),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("verified_at", sa.DateTime(), nullable=True),
        sa.Column("metadata", sa.JSON(), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "channel", "address"),
    )
    op.create_index("ix_notification_endpoints_user_id", "notification_endpoints", ["user_id"])
    op.create_index("ix_notification_endpoints_active", "notification_endpoints", ["active"])
    op.create_index("ix_notification_endpoints_created_at", "notification_endpoints", ["created_at"])
    op.create_index(
        "ix_notification_endpoints_user_channel",
        "notification_endpoints",
        ["user_id", "channel", "active"],
    )

    with op.batch_alter_table("webhook_configs") as batch:
        batch.add_column(sa.Column("organization_id", sa.String(length=36), nullable=True))
        batch.add_column(sa.Column("agency_id", sa.String(length=36), nullable=True))
        batch.add_column(sa.Column("created_by_user_id", sa.String(length=36), nullable=True))
        batch.add_column(sa.Column("event_version", sa.String(length=20), nullable=False, server_default="1"))
        batch.add_column(sa.Column("version", sa.Integer(), nullable=False, server_default="1"))
        batch.create_foreign_key("fk_webhook_configs_organization_id", "organizations", ["organization_id"], ["id"], ondelete="CASCADE")
        batch.create_foreign_key("fk_webhook_configs_agency_id", "agencies", ["agency_id"], ["id"], ondelete="CASCADE")
        batch.create_foreign_key("fk_webhook_configs_created_by_user_id", "users", ["created_by_user_id"], ["id"], ondelete="SET NULL")
        batch.create_index("ix_webhook_configs_organization_id", ["organization_id"], unique=False)
        batch.create_index("ix_webhook_configs_agency_id", ["agency_id"], unique=False)
        batch.create_index("ix_webhook_configs_created_by_user_id", ["created_by_user_id"], unique=False)

    with op.batch_alter_table("webhook_deliveries") as batch:
        batch.add_column(sa.Column("organization_id", sa.String(length=36), nullable=True))
        batch.add_column(sa.Column("agency_id", sa.String(length=36), nullable=True))
        batch.add_column(sa.Column("event_version", sa.String(length=20), nullable=False, server_default="1"))
        batch.create_foreign_key("fk_webhook_deliveries_organization_id", "organizations", ["organization_id"], ["id"], ondelete="SET NULL")
        batch.create_foreign_key("fk_webhook_deliveries_agency_id", "agencies", ["agency_id"], ["id"], ondelete="SET NULL")
        batch.create_index("ix_webhook_deliveries_organization_id", ["organization_id"], unique=False)
        batch.create_index("ix_webhook_deliveries_agency_id", ["agency_id"], unique=False)

    op.create_table(
        "storage_manifests",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("storage_key", sa.String(length=500), nullable=False),
        sa.Column("organization_id", sa.String(length=36), nullable=True),
        sa.Column("agency_id", sa.String(length=36), nullable=True),
        sa.Column("user_id", sa.String(length=36), nullable=True),
        sa.Column("owner_type", sa.String(length=40), nullable=False, server_default="USER"),
        sa.Column("owner_id", sa.String(length=36), nullable=True),
        sa.Column("source_type", sa.String(length=80), nullable=False, server_default="UNKNOWN"),
        sa.Column("source_id", sa.String(length=36), nullable=True),
        sa.Column("document_category", sa.String(length=80), nullable=False, server_default="uncategorized"),
        sa.Column("retention_category", sa.String(length=80), nullable=False, server_default="documents"),
        sa.Column("byte_size", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("content_sha256", sa.String(length=64), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="ACTIVE"),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["agency_id"], ["agencies.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("storage_key"),
    )
    op.create_index("ix_storage_manifests_created_at", "storage_manifests", ["created_at"])
    op.create_index("ix_storage_manifests_storage_key", "storage_manifests", ["storage_key"], unique=True)
    op.create_index("ix_storage_manifests_organization_id", "storage_manifests", ["organization_id"])
    op.create_index("ix_storage_manifests_agency_id", "storage_manifests", ["agency_id"])
    op.create_index("ix_storage_manifests_user_id", "storage_manifests", ["user_id"])
    op.create_index("ix_storage_manifests_owner_id", "storage_manifests", ["owner_id"])
    op.create_index("ix_storage_manifests_source_id", "storage_manifests", ["source_id"])
    op.create_index("ix_storage_manifests_document_category", "storage_manifests", ["document_category"])
    op.create_index("ix_storage_manifests_retention_category", "storage_manifests", ["retention_category"])
    op.create_index("ix_storage_manifests_status", "storage_manifests", ["status"])
    op.create_index("ix_storage_manifests_org_category", "storage_manifests", ["organization_id", "document_category"])
    op.create_index("ix_storage_manifests_user_category", "storage_manifests", ["user_id", "document_category"])


def downgrade():
    for name in (
        "ix_storage_manifests_user_category",
        "ix_storage_manifests_org_category",
        "ix_storage_manifests_status",
        "ix_storage_manifests_retention_category",
        "ix_storage_manifests_document_category",
        "ix_storage_manifests_source_id",
        "ix_storage_manifests_owner_id",
        "ix_storage_manifests_user_id",
        "ix_storage_manifests_agency_id",
        "ix_storage_manifests_organization_id",
        "ix_storage_manifests_storage_key",
        "ix_storage_manifests_created_at",
    ):
        op.drop_index(name, table_name="storage_manifests")
    op.drop_table("storage_manifests")
    with op.batch_alter_table("webhook_deliveries") as batch:
        batch.drop_index("ix_webhook_deliveries_agency_id")
        batch.drop_index("ix_webhook_deliveries_organization_id")
        batch.drop_constraint("fk_webhook_deliveries_agency_id", type_="foreignkey")
        batch.drop_constraint("fk_webhook_deliveries_organization_id", type_="foreignkey")
        batch.drop_column("event_version")
        batch.drop_column("agency_id")
        batch.drop_column("organization_id")
    with op.batch_alter_table("webhook_configs") as batch:
        batch.drop_index("ix_webhook_configs_created_by_user_id")
        batch.drop_index("ix_webhook_configs_agency_id")
        batch.drop_index("ix_webhook_configs_organization_id")
        batch.drop_constraint("fk_webhook_configs_created_by_user_id", type_="foreignkey")
        batch.drop_constraint("fk_webhook_configs_agency_id", type_="foreignkey")
        batch.drop_constraint("fk_webhook_configs_organization_id", type_="foreignkey")
        batch.drop_column("version")
        batch.drop_column("event_version")
        batch.drop_column("created_by_user_id")
        batch.drop_column("agency_id")
        batch.drop_column("organization_id")
    op.drop_index("ix_notification_endpoints_user_channel", table_name="notification_endpoints")
    op.drop_index("ix_notification_endpoints_active", table_name="notification_endpoints")
    op.drop_index("ix_notification_endpoints_created_at", table_name="notification_endpoints")
    op.drop_index("ix_notification_endpoints_user_id", table_name="notification_endpoints")
    op.drop_table("notification_endpoints")
    with op.batch_alter_table("notification_deliveries") as batch:
        batch.drop_column("delivery_metadata")
        batch.drop_column("delivered_at")
        batch.drop_column("response_code")
        batch.drop_column("provider_id")
