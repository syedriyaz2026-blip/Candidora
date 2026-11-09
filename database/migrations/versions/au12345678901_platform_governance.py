"""Add platform administration governance primitives."""

import sqlalchemy as sa
from alembic import op

revision = "av12345678901"
down_revision = "au12345678901"
branch_labels = None
depends_on = None


def _drop_fields_if_present(table, columns=(), indexes=(), foreign_keys=()):
    inspector = sa.inspect(op.get_bind())
    existing_columns = {column["name"] for column in inspector.get_columns(table)}
    existing_indexes = {index["name"] for index in inspector.get_indexes(table)}
    existing_foreign_keys = {foreign_key["name"] for foreign_key in inspector.get_foreign_keys(table)}
    with op.batch_alter_table(table) as batch:
        for name in foreign_keys:
            if name in existing_foreign_keys:
                batch.drop_constraint(name, type_="foreignkey")
        for name in indexes:
            if name in existing_indexes:
                batch.drop_index(name)
        for name in columns:
            if name in existing_columns:
                batch.drop_column(name)


def upgrade():
    with op.batch_alter_table("workflow_definitions") as batch:
        batch.add_column(sa.Column("owner_user_id", sa.String(36), nullable=True))
        batch.add_column(sa.Column("approval_status", sa.String(20), nullable=False, server_default="DRAFT"))
        batch.add_column(sa.Column("test_mode", sa.Boolean(), nullable=False, server_default=sa.true()))
        # MySQL rejects defaults on JSON/TEXT columns. Add nullable columns,
        # backfill them below, then enforce the non-null contract.
        batch.add_column(sa.Column("error_policy", sa.JSON(), nullable=True))
        batch.add_column(sa.Column("retry_policy", sa.JSON(), nullable=True))
        batch.add_column(sa.Column("timeout_seconds", sa.Integer(), nullable=False, server_default="300"))
        batch.add_column(sa.Column("idempotency_scope", sa.String(40), nullable=False, server_default="event"))
        batch.create_foreign_key("fk_workflow_definitions_owner_user_id", "users", ["owner_user_id"], ["id"], ondelete="SET NULL")
        batch.create_index("ix_workflow_definitions_owner_user_id", ["owner_user_id"], unique=False)
        batch.create_index("ix_workflow_definitions_approval_status", ["approval_status"], unique=False)

    op.execute(sa.text("UPDATE workflow_definitions SET error_policy = '{}' WHERE error_policy IS NULL"))
    op.execute(sa.text("UPDATE workflow_definitions SET retry_policy = '{}' WHERE retry_policy IS NULL"))
    with op.batch_alter_table("workflow_definitions") as batch:
        batch.alter_column("error_policy", existing_type=sa.JSON(), nullable=False)
        batch.alter_column("retry_policy", existing_type=sa.JSON(), nullable=False)

    with op.batch_alter_table("organizations") as batch:
        batch.add_column(sa.Column("owner_user_id", sa.String(36), nullable=True))
        batch.create_foreign_key("fk_organizations_owner_user_id", "users", ["owner_user_id"], ["id"], ondelete="SET NULL")
        batch.create_index("ix_organizations_owner_user_id", ["owner_user_id"], unique=False)

    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("account_status", sa.String(40), nullable=False, server_default="REGISTERED"))
        batch.add_column(sa.Column("account_status_reason", sa.String(500), nullable=False, server_default=""))
        batch.add_column(sa.Column("last_login_at", sa.DateTime(), nullable=True))
        batch.add_column(sa.Column("login_failure_count", sa.Integer(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("locked_until", sa.DateTime(), nullable=True))
        batch.add_column(sa.Column("consent_status", sa.String(30), nullable=False, server_default="PENDING"))
        batch.add_column(sa.Column("retention_status", sa.String(30), nullable=False, server_default="ACTIVE"))
        batch.create_index("ix_users_account_status", ["account_status"], unique=False)
        batch.create_index("ix_users_last_login_at", ["last_login_at"], unique=False)
        batch.create_index("ix_users_locked_until", ["locked_until"], unique=False)

    with op.batch_alter_table("agencies") as batch:
        batch.add_column(sa.Column("reviewed_by", sa.String(36), nullable=True))
        batch.add_column(sa.Column("review_reason", sa.String(500), nullable=False, server_default=""))
        batch.add_column(sa.Column("next_review_at", sa.DateTime(), nullable=True))
        batch.create_foreign_key("fk_agencies_reviewed_by", "users", ["reviewed_by"], ["id"], ondelete="SET NULL")
        batch.create_index("ix_agencies_reviewed_by", ["reviewed_by"], unique=False)
        batch.create_index("ix_agencies_next_review_at", ["next_review_at"], unique=False)

    with op.batch_alter_table("worker_jobs") as batch:
        batch.add_column(sa.Column("job_type", sa.String(80), nullable=True))
        batch.add_column(sa.Column("correlation_id", sa.String(80), nullable=True))
        batch.add_column(sa.Column("idempotency_key", sa.String(180), nullable=True))
        batch.add_column(sa.Column("started_at", sa.DateTime(), nullable=True))
        batch.add_column(sa.Column("completed_at", sa.DateTime(), nullable=True))
        batch.add_column(sa.Column("last_heartbeat_at", sa.DateTime(), nullable=True))
        batch.create_index("ix_worker_jobs_job_type", ["job_type"], unique=False)
        batch.create_index("ix_worker_jobs_correlation_id", ["correlation_id"], unique=False)
        batch.create_index("ix_worker_jobs_idempotency_key", ["idempotency_key"], unique=False)
        batch.create_index("ix_worker_jobs_last_heartbeat_at", ["last_heartbeat_at"], unique=False)

    with op.batch_alter_table("audit_logs") as batch:
        batch.add_column(sa.Column("organization_id", sa.String(36), nullable=True))
        batch.add_column(sa.Column("agency_id", sa.String(36), nullable=True))
        batch.add_column(sa.Column("ip_address", sa.String(64), nullable=True))
        batch.add_column(sa.Column("user_agent", sa.String(300), nullable=True))
        batch.add_column(sa.Column("request_id", sa.String(80), nullable=True))
        batch.add_column(sa.Column("reason", sa.String(500), nullable=True))
        batch.add_column(sa.Column("approval_reference", sa.String(120), nullable=True))
        batch.add_column(sa.Column("previous_value", sa.JSON(), nullable=True))
        batch.add_column(sa.Column("new_value", sa.JSON(), nullable=True))
        batch.add_column(sa.Column("previous_hash", sa.String(64), nullable=True))
        batch.add_column(sa.Column("event_hash", sa.String(64), nullable=True))
        batch.create_foreign_key("fk_audit_logs_organization_id", "organizations", ["organization_id"], ["id"], ondelete="SET NULL")
        batch.create_foreign_key("fk_audit_logs_agency_id", "agencies", ["agency_id"], ["id"], ondelete="SET NULL")
        batch.create_index("ix_audit_logs_action_created", ["action", "created_at"], unique=False)
        batch.create_index("ix_audit_logs_organization_id", ["organization_id"], unique=False)
        batch.create_index("ix_audit_logs_agency_id", ["agency_id"], unique=False)
        batch.create_index("ix_audit_logs_request_id", ["request_id"], unique=False)
        batch.create_index("ix_audit_logs_previous_hash", ["previous_hash"], unique=False)
        batch.create_index("ix_audit_logs_event_hash", ["event_hash"], unique=True)

    op.create_table(
        "security_events",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("event_type", sa.String(80), nullable=False),
        sa.Column("severity", sa.String(20), nullable=False, server_default="INFO"),
        sa.Column("actor_user_id", sa.String(36), nullable=True),
        sa.Column("target_type", sa.String(40), nullable=True),
        sa.Column("target_id", sa.String(100), nullable=True),
        sa.Column("organization_id", sa.String(36), nullable=True),
        sa.Column("agency_id", sa.String(36), nullable=True),
        sa.Column("ip_address", sa.String(64), nullable=True),
        sa.Column("user_agent", sa.String(300), nullable=True),
        sa.Column("request_id", sa.String(80), nullable=True),
        sa.Column("action_taken", sa.String(500), nullable=False, server_default=""),
        sa.Column("resolution_status", sa.String(30), nullable=False, server_default="OPEN"),
        sa.Column("investigation_notes", sa.Text(), nullable=False),
        sa.Column("resolved_by", sa.String(36), nullable=True),
        sa.Column("resolved_at", sa.DateTime(), nullable=True),
        sa.Column("previous_hash", sa.String(64), nullable=True),
        sa.Column("event_hash", sa.String(64), nullable=True),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["agency_id"], ["agencies.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["resolved_by"], ["users.id"], ondelete="SET NULL"),
        sa.UniqueConstraint("event_hash"),
    )
    op.create_index("ix_security_events_event_type", "security_events", ["event_type"], unique=False)
    op.create_index("ix_security_events_severity_created", "security_events", ["severity", "created_at"], unique=False)
    op.create_index("ix_security_events_status_created", "security_events", ["resolution_status", "created_at"], unique=False)
    op.create_index("ix_security_events_org_created", "security_events", ["organization_id", "created_at"], unique=False)
    op.create_index("ix_security_events_actor_user_id", "security_events", ["actor_user_id"], unique=False)
    op.create_index("ix_security_events_target_id", "security_events", ["target_id"], unique=False)
    op.create_index("ix_security_events_agency_id", "security_events", ["agency_id"], unique=False)
    op.create_index("ix_security_events_request_id", "security_events", ["request_id"], unique=False)
    op.create_index("ix_security_events_previous_hash", "security_events", ["previous_hash"], unique=False)
    op.create_index("ix_security_events_event_hash", "security_events", ["event_hash"], unique=True)

    op.create_table(
        "security_event_resolutions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("event_id", sa.String(36), nullable=False),
        sa.Column("actor_user_id", sa.String(36), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("action_taken", sa.String(500), nullable=False, server_default=""),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["event_id"], ["security_events.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="RESTRICT"),
    )
    op.create_index("ix_security_event_resolutions_event_id", "security_event_resolutions", ["event_id"], unique=False)
    op.create_index("ix_security_event_resolutions_actor_user_id", "security_event_resolutions", ["actor_user_id"], unique=False)
    op.create_index("ix_security_event_resolutions_status", "security_event_resolutions", ["status"], unique=False)
    op.create_index("ix_security_event_resolutions_event_created", "security_event_resolutions", ["event_id", "created_at"], unique=False)

    op.create_table(
        "usage_events",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("subscription_id", sa.String(36), nullable=True),
        sa.Column("subscriber_type", sa.String(20), nullable=False),
        sa.Column("subscriber_id", sa.String(36), nullable=False),
        sa.Column("feature", sa.String(80), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("period", sa.String(20), nullable=False),
        sa.Column("source_action", sa.String(120), nullable=False, server_default=""),
        sa.Column("idempotency_key", sa.String(180), nullable=False),
        sa.ForeignKeyConstraint(["subscription_id"], ["subscriptions.id"], ondelete="SET NULL"),
        sa.UniqueConstraint("subscriber_type", "subscriber_id", "idempotency_key"),
    )
    op.create_index("ix_usage_events_subscription_id", "usage_events", ["subscription_id"], unique=False)
    op.create_index("ix_usage_events_subscriber_type", "usage_events", ["subscriber_type"], unique=False)
    op.create_index("ix_usage_events_subscriber_id", "usage_events", ["subscriber_id"], unique=False)
    op.create_index("ix_usage_events_feature", "usage_events", ["feature"], unique=False)
    op.create_index("ix_usage_events_period", "usage_events", ["period"], unique=False)
    op.create_index("ix_usage_events_subscriber_period", "usage_events", ["subscriber_type", "subscriber_id", "period"], unique=False)


def downgrade():
    op.drop_table("usage_events")
    op.drop_table("security_event_resolutions")
    op.drop_table("security_events")
    _drop_fields_if_present(
        "audit_logs",
        columns=("event_hash", "previous_hash", "new_value", "previous_value", "approval_reference", "reason", "request_id", "user_agent", "ip_address", "agency_id", "organization_id"),
        indexes=("ix_audit_logs_event_hash", "ix_audit_logs_previous_hash", "ix_audit_logs_request_id", "ix_audit_logs_agency_id", "ix_audit_logs_organization_id", "ix_audit_logs_action_created"),
        foreign_keys=("fk_audit_logs_agency_id", "fk_audit_logs_organization_id"),
    )
    _drop_fields_if_present(
        "worker_jobs",
        columns=("last_heartbeat_at", "completed_at", "started_at", "idempotency_key", "correlation_id", "job_type"),
        indexes=("ix_worker_jobs_last_heartbeat_at", "ix_worker_jobs_idempotency_key", "ix_worker_jobs_correlation_id", "ix_worker_jobs_job_type"),
    )
    _drop_fields_if_present(
        "agencies",
        columns=("next_review_at", "review_reason", "reviewed_by"),
        indexes=("ix_agencies_next_review_at", "ix_agencies_reviewed_by"),
        foreign_keys=("fk_agencies_reviewed_by",),
    )
    _drop_fields_if_present(
        "users",
        columns=("retention_status", "consent_status", "locked_until", "login_failure_count", "last_login_at", "account_status_reason", "account_status"),
        indexes=("ix_users_locked_until", "ix_users_last_login_at", "ix_users_account_status"),
    )
    _drop_fields_if_present(
        "organizations",
        columns=("owner_user_id",),
        indexes=("ix_organizations_owner_user_id",),
        foreign_keys=("fk_organizations_owner_user_id",),
    )
    _drop_fields_if_present(
        "workflow_definitions",
        columns=("idempotency_scope", "timeout_seconds", "retry_policy", "error_policy", "test_mode", "approval_status", "owner_user_id"),
        indexes=("ix_workflow_definitions_approval_status", "ix_workflow_definitions_owner_user_id"),
        foreign_keys=("fk_workflow_definitions_owner_user_id",),
    )
