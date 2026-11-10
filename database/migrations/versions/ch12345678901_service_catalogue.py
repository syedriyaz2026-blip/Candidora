"""Add the governed enterprise service catalogue and entitlements."""

import sqlalchemy as sa
from alembic import op

revision = "ch12345678901"
down_revision = "cg12345678901"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "service_catalogue_items",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("parent_id", sa.String(length=36), nullable=True),
        sa.Column("node_type", sa.String(length=20), nullable=False, server_default="SERVICE"),
        sa.Column("module_code", sa.String(length=12), nullable=False, server_default=""),
        sa.Column("name", sa.String(length=180), nullable=False),
        sa.Column("slug", sa.String(length=180), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("icon", sa.String(length=80), nullable=False, server_default="layers"),
        sa.Column("image_url", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("public_path", sa.String(length=300), nullable=False, server_default=""),
        sa.Column("features", sa.JSON(), nullable=False),
        sa.Column("deliverables", sa.JSON(), nullable=False),
        sa.Column("eligibility", sa.JSON(), nullable=False),
        sa.Column("target_customers", sa.JSON(), nullable=False),
        sa.Column("pricing_model", sa.String(length=60), nullable=False, server_default="CUSTOM"),
        sa.Column("subscription_plans", sa.JSON(), nullable=False),
        sa.Column("configuration", sa.JSON(), nullable=False),
        sa.Column("required_documents", sa.JSON(), nullable=False),
        sa.Column("required_workflows", sa.JSON(), nullable=False),
        sa.Column("sla", sa.JSON(), nullable=False),
        sa.Column("dependencies", sa.JSON(), nullable=False),
        sa.Column("permissions", sa.JSON(), nullable=False),
        sa.Column("activation_rules", sa.JSON(), nullable=False),
        sa.Column("renewal_rules", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="ACTIVE"),
        sa.Column("is_public", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.ForeignKeyConstraint(["parent_id"], ["service_catalogue_items.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("node_type", "slug", name="uq_service_catalogue_node_slug"),
    )
    op.create_index("ix_service_catalogue_items_parent_id", "service_catalogue_items", ["parent_id"], unique=False)
    op.create_index("ix_service_catalogue_parent_status", "service_catalogue_items", ["parent_id", "status"], unique=False)
    op.create_index("ix_service_catalogue_items_node_type", "service_catalogue_items", ["node_type"], unique=False)
    op.create_index("ix_service_catalogue_items_module_code", "service_catalogue_items", ["module_code"], unique=False)
    op.create_index("ix_service_catalogue_module_public", "service_catalogue_items", ["module_code", "is_public", "status"], unique=False)
    op.create_index("ix_service_catalogue_items_status", "service_catalogue_items", ["status"], unique=False)
    op.create_index("ix_service_catalogue_items_is_public", "service_catalogue_items", ["is_public"], unique=False)

    op.create_table(
        "service_entitlements",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("subscriber_type", sa.String(length=20), nullable=False),
        sa.Column("subscriber_id", sa.String(length=36), nullable=False),
        sa.Column("service_id", sa.String(length=36), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="ACTIVE"),
        sa.Column("config", sa.JSON(), nullable=False),
        sa.Column("activated_by_user_id", sa.String(length=36), nullable=False),
        sa.Column("activated_at", sa.DateTime(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=True),
        sa.Column("audit_metadata", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["activated_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["service_id"], ["service_catalogue_items.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("subscriber_type", "subscriber_id", "service_id", name="uq_service_entitlement"),
    )
    op.create_index("ix_service_entitlements_subscriber_type", "service_entitlements", ["subscriber_type"], unique=False)
    op.create_index("ix_service_entitlements_subscriber_id", "service_entitlements", ["subscriber_id"], unique=False)
    op.create_index("ix_service_entitlements_service_id", "service_entitlements", ["service_id"], unique=False)
    op.create_index("ix_service_entitlements_status", "service_entitlements", ["status"], unique=False)
    op.create_index("ix_service_entitlements_activated_by_user_id", "service_entitlements", ["activated_by_user_id"], unique=False)
    op.create_index("ix_service_entitlements_expires_at", "service_entitlements", ["expires_at"], unique=False)
    op.create_index("ix_service_entitlements_subscriber_status", "service_entitlements", ["subscriber_type", "subscriber_id", "status"], unique=False)


def downgrade():
    op.drop_index("ix_service_entitlements_subscriber_status", table_name="service_entitlements")
    for name in (
        "ix_service_entitlements_expires_at",
        "ix_service_entitlements_activated_by_user_id",
        "ix_service_entitlements_status",
        "ix_service_entitlements_service_id",
        "ix_service_entitlements_subscriber_id",
        "ix_service_entitlements_subscriber_type",
    ):
        op.drop_index(name, table_name="service_entitlements")
    op.drop_table("service_entitlements")
    op.drop_index("ix_service_catalogue_module_public", table_name="service_catalogue_items")
    for name in (
        "ix_service_catalogue_items_is_public",
        "ix_service_catalogue_items_status",
        "ix_service_catalogue_items_module_code",
        "ix_service_catalogue_items_node_type",
        "ix_service_catalogue_parent_status",
        "ix_service_catalogue_items_parent_id",
    ):
        op.drop_index(name, table_name="service_catalogue_items")
    op.drop_table("service_catalogue_items")
