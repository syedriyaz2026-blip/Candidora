"""Reconcile workflow governance fields on existing local databases."""

import sqlalchemy as sa
from alembic import op


revision = "ax12345678901"
down_revision = "aw12345678901"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {column["name"] for column in inspector.get_columns("workflow_definitions")}
    indexes = {index["name"] for index in inspector.get_indexes("workflow_definitions")}
    foreign_keys = {fk["name"] for fk in inspector.get_foreign_keys("workflow_definitions")}

    additions = (
        ("owner_user_id", sa.Column("owner_user_id", sa.String(36), nullable=True)),
        ("approval_status", sa.Column("approval_status", sa.String(20), nullable=False, server_default="DRAFT")),
        ("test_mode", sa.Column("test_mode", sa.Boolean(), nullable=False, server_default=sa.true())),
        # MySQL does not permit defaults on JSON columns. Application defaults
        # provide empty policies when a workflow is created.
        ("error_policy", sa.Column("error_policy", sa.JSON(), nullable=True)),
        ("retry_policy", sa.Column("retry_policy", sa.JSON(), nullable=True)),
        ("timeout_seconds", sa.Column("timeout_seconds", sa.Integer(), nullable=False, server_default="300")),
        ("idempotency_scope", sa.Column("idempotency_scope", sa.String(40), nullable=False, server_default="event")),
    )
    for name, column in additions:
        if name not in columns:
            op.add_column("workflow_definitions", column)

    if "fk_workflow_definitions_owner_user_id" not in foreign_keys:
        op.create_foreign_key(
            "fk_workflow_definitions_owner_user_id",
            "workflow_definitions",
            "users",
            ["owner_user_id"],
            ["id"],
            ondelete="SET NULL",
        )
    if "ix_workflow_definitions_owner_user_id" not in indexes:
        op.create_index("ix_workflow_definitions_owner_user_id", "workflow_definitions", ["owner_user_id"], unique=False)
    if "ix_workflow_definitions_approval_status" not in indexes:
        op.create_index("ix_workflow_definitions_approval_status", "workflow_definitions", ["approval_status"], unique=False)


def downgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    indexes = {index["name"] for index in inspector.get_indexes("workflow_definitions")}
    foreign_keys = {fk["name"] for fk in inspector.get_foreign_keys("workflow_definitions")}
    if "fk_workflow_definitions_owner_user_id" in foreign_keys:
        op.drop_constraint("fk_workflow_definitions_owner_user_id", "workflow_definitions", type_="foreignkey")
    for name in ("ix_workflow_definitions_approval_status", "ix_workflow_definitions_owner_user_id"):
        if name in indexes:
            op.drop_index(name, table_name="workflow_definitions")
    columns = {column["name"] for column in inspector.get_columns("workflow_definitions")}
    for name in ("idempotency_scope", "timeout_seconds", "retry_policy", "error_policy", "test_mode", "approval_status", "owner_user_id"):
        if name in columns:
            op.drop_column("workflow_definitions", name)
