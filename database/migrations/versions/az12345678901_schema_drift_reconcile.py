"""Reconcile remaining ORM/schema drift on local databases."""

import sqlalchemy as sa
from alembic import op


revision = "az12345678901"
down_revision = "ay12345678901"
branch_labels = None
depends_on = None


def _indexes(bind, table):
    return {item["name"] for item in sa.inspect(bind).get_indexes(table)}


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    index_specs = (
        ("ix_agency_job_shares_agency_status", "agency_job_shares", ["agency_id", "status"]),
        ("ix_agency_job_shares_created_at", "agency_job_shares", ["created_at"]),
        ("ix_agency_job_shares_job_status", "agency_job_shares", ["job_id", "status"]),
        ("ix_offer_approvals_created_at", "offer_approvals", ["created_at"]),
    )
    for name, table, columns in index_specs:
        if name not in _indexes(bind, table):
            op.create_index(name, table, columns, unique=False)

    interview_columns = {item["name"] for item in inspector.get_columns("interview_reviews")}
    if "scorecard" not in interview_columns:
        op.add_column("interview_reviews", sa.Column("scorecard", sa.JSON(), nullable=False))
    if "conflict_declared" not in interview_columns:
        op.add_column("interview_reviews", sa.Column("conflict_declared", sa.Boolean(), nullable=False, server_default=sa.false()))

    # Existing MySQL rows can contain NULL from older migrations. Normalize
    # before enforcing the model's non-null contract; JSON defaults stay in
    # application code because MySQL does not allow JSON column defaults.
    op.execute(sa.text("UPDATE agency_consent_requests SET consent_types = '[]' WHERE consent_types IS NULL"))
    op.execute(sa.text("UPDATE workflow_definitions SET error_policy = '{}' WHERE error_policy IS NULL"))
    op.execute(sa.text("UPDATE workflow_definitions SET retry_policy = '{}' WHERE retry_policy IS NULL"))
    with op.batch_alter_table("agency_consent_requests") as batch:
        batch.alter_column("consent_types", existing_type=sa.JSON(), nullable=False)
    with op.batch_alter_table("workflow_definitions") as batch:
        batch.alter_column("error_policy", existing_type=sa.JSON(), nullable=False)
        batch.alter_column("retry_policy", existing_type=sa.JSON(), nullable=False)

    for item in inspector.get_indexes("security_events"):
        if item["name"] == "event_hash" and item.get("unique"):
            op.drop_index("event_hash", table_name="security_events")
            break


def downgrade():
    bind = op.get_bind()
    for name, table, _ in (
        ("ix_offer_approvals_created_at", "offer_approvals", []),
        ("ix_agency_job_shares_job_status", "agency_job_shares", []),
        ("ix_agency_job_shares_created_at", "agency_job_shares", []),
        ("ix_agency_job_shares_agency_status", "agency_job_shares", []),
    ):
        if name in _indexes(bind, table):
            op.drop_index(name, table_name=table)
    with op.batch_alter_table("workflow_definitions") as batch:
        batch.alter_column("retry_policy", existing_type=sa.JSON(), nullable=True)
        batch.alter_column("error_policy", existing_type=sa.JSON(), nullable=True)
    with op.batch_alter_table("agency_consent_requests") as batch:
        batch.alter_column("consent_types", existing_type=sa.JSON(), nullable=True)
    inspector = sa.inspect(bind)
    columns = {item["name"] for item in inspector.get_columns("interview_reviews")}
    if "conflict_declared" in columns:
        op.drop_column("interview_reviews", "conflict_declared")
    if "scorecard" in columns:
        op.drop_column("interview_reviews", "scorecard")
