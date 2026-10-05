"""Align model indexes and nullable text contracts with the MySQL schema."""

import sqlalchemy as sa
from alembic import op

revision = "c1d2e3f4a567"
down_revision = "fabc45678901"
branch_labels = None
depends_on = None


CREATED_AT_INDEXES = (
    ("ix_agencies_created_at", "agencies"),
    ("ix_agency_members_created_at", "agency_members"),
    ("ix_application_decisions_created_at", "application_decisions"),
    ("ix_interview_events_created_at", "interview_events"),
    ("ix_interview_reports_created_at", "interview_reports"),
    ("ix_interview_reviews_created_at", "interview_reviews"),
    ("ix_interview_rounds_created_at", "interview_rounds"),
    ("ix_interview_sessions_created_at", "interview_sessions"),
    ("ix_notification_deliveries_created_at", "notification_deliveries"),
    ("ix_resume_parse_attempts_created_at", "resume_parse_attempts"),
    ("ix_workflow_definitions_created_at", "workflow_definitions"),
    ("ix_workflow_executions_created_at", "workflow_executions"),
)


def upgrade():
    for index_name, table_name in CREATED_AT_INDEXES:
        op.create_index(index_name, table_name, ["created_at"], unique=False)
    op.drop_index("ix_interview_rounds_job_active", table_name="interview_rounds")

    for table_name, column_name in (
        ("application_decisions", "reason"),
        ("interview_reports", "objective_summary"),
        ("interview_reports", "ai_summary"),
        ("interview_reviews", "feedback"),
    ):
        op.execute(sa.text(f"UPDATE {table_name} SET {column_name} = '' WHERE {column_name} IS NULL"))
        with op.batch_alter_table(table_name) as batch:
            batch.alter_column(column_name, existing_type=sa.Text(), nullable=False)


def downgrade():
    for table_name, column_name in (
        ("application_decisions", "reason"),
        ("interview_reports", "objective_summary"),
        ("interview_reports", "ai_summary"),
        ("interview_reviews", "feedback"),
    ):
        with op.batch_alter_table(table_name) as batch:
            batch.alter_column(column_name, existing_type=sa.Text(), nullable=True)
    op.create_index(
        "ix_interview_rounds_job_active",
        "interview_rounds",
        ["job_id", "active"],
        unique=False,
    )
    for index_name, table_name in reversed(CREATED_AT_INDEXES):
        op.drop_index(index_name, table_name=table_name)
