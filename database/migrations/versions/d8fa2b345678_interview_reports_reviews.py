"""Persist evidence reports and recruiter review records."""

import sqlalchemy as sa
from alembic import op

revision = "d8fa2b345678"
down_revision = "c7f8192a3456"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "interview_reports",
        sa.Column("session_id", sa.String(length=36), nullable=False),
        sa.Column("questions", sa.JSON(), nullable=False),
        sa.Column("responses", sa.JSON(), nullable=False),
        sa.Column("assessment_results", sa.JSON(), nullable=False),
        sa.Column("job_requirements", sa.JSON(), nullable=False),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("unanswered", sa.JSON(), nullable=False),
        sa.Column("technical_errors", sa.JSON(), nullable=False),
        sa.Column("criteria_outcomes", sa.JSON(), nullable=False),
        # MySQL does not permit defaults on TEXT columns.
        sa.Column("objective_summary", sa.Text(), nullable=True),
        sa.Column("ai_summary", sa.Text(), nullable=True),
        sa.Column("ai_provider", sa.String(length=80), nullable=False, server_default="not-configured"),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["session_id"], ["interview_sessions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("session_id"),
    )
    op.create_index("ix_interview_reports_session_id", "interview_reports", ["session_id"], unique=False)
    op.create_table(
        "interview_reviews",
        sa.Column("session_id", sa.String(length=36), nullable=False),
        sa.Column("reviewer_user_id", sa.String(length=36), nullable=False),
        sa.Column("decision", sa.String(length=40), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("feedback", sa.Text(), nullable=True),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["session_id"], ["interview_sessions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reviewer_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_interview_reviews_session_id", "interview_reviews", ["session_id"], unique=False)
    op.create_index("ix_interview_reviews_reviewer_user_id", "interview_reviews", ["reviewer_user_id"], unique=False)


def downgrade():
    # Dropping each table removes its indexes after its foreign keys are
    # removed, which is required by MySQL for FK-supporting indexes.
    op.drop_table("interview_reviews")
    op.drop_table("interview_reports")
