"""Add versioned constrained recruitment workflows and executions."""

import sqlalchemy as sa
from alembic import op

revision = "fabc45678901"
down_revision = "e9ab3c456789"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "workflow_definitions",
        sa.Column("scope_type", sa.String(length=20), nullable=False),
        sa.Column("scope_id", sa.String(length=36), nullable=True),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="DRAFT"),
        sa.Column("trigger", sa.String(length=60), nullable=False),
        sa.Column("definition", sa.JSON(), nullable=False),
        sa.Column("policy", sa.JSON(), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("scope_type", "scope_id", "name", "version"),
    )
    op.create_index("ix_workflow_definitions_scope_id", "workflow_definitions", ["scope_id"], unique=False)
    op.create_index("ix_workflows_active_trigger", "workflow_definitions", ["status", "trigger"], unique=False)
    op.create_index("ix_workflow_definitions_status", "workflow_definitions", ["status"], unique=False)
    op.create_index("ix_workflow_definitions_trigger", "workflow_definitions", ["trigger"], unique=False)
    op.create_table(
        "workflow_executions",
        sa.Column("workflow_id", sa.String(length=36), nullable=False),
        sa.Column("idempotency_key", sa.String(length=180), nullable=False),
        sa.Column("event_key", sa.String(length=180), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="QUEUED"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("available_at", sa.DateTime(), nullable=False),
        sa.Column("started_at", sa.DateTime(), nullable=True),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
        sa.Column("input", sa.JSON(), nullable=False),
        sa.Column("result", sa.JSON(), nullable=False),
        sa.Column("error", sa.String(length=500), nullable=True),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["workflow_id"], ["workflow_definitions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("idempotency_key"),
    )
    op.create_index("ix_workflow_executions_workflow_id", "workflow_executions", ["workflow_id"], unique=False)
    op.create_index("ix_workflow_executions_event_key", "workflow_executions", ["event_key"], unique=False)
    op.create_index("ix_workflow_executions_status", "workflow_executions", ["status"], unique=False)
    op.create_index("ix_workflow_executions_available_at", "workflow_executions", ["available_at"], unique=False)
    op.create_index(
        "ix_workflow_executions_status_available", "workflow_executions", ["status", "available_at"], unique=False
    )


def downgrade():
    # Dropping the table removes its indexes and foreign keys together. MySQL
    # rejects dropping ix_workflow_executions_workflow_id first because the
    # workflow_id foreign key requires that index (error 1553).
    op.drop_table("workflow_executions")
    op.drop_index("ix_workflow_definitions_trigger", table_name="workflow_definitions")
    op.drop_index("ix_workflow_definitions_status", table_name="workflow_definitions")
    op.drop_index("ix_workflows_active_trigger", table_name="workflow_definitions")
    op.drop_index("ix_workflow_definitions_scope_id", table_name="workflow_definitions")
    op.drop_table("workflow_definitions")
