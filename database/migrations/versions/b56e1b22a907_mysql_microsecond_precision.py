"""Preserve microseconds for queue eligibility and ordering on MySQL.

MySQL's default DATETIME rounds subsecond values. A task created at .7 seconds
could become eligible in the following second and be skipped by immediate runners.
Alembic does not detect fractional-second precision changes automatically.
"""

from alembic import op
from sqlalchemy.dialects.mysql import DATETIME

revision = "b56e1b22a907"
down_revision = "4d42807b190b"
branch_labels = None
depends_on = None

TABLES = (
    "users",
    "sessions",
    "auth_attempts",
    "user_profiles",
    "resumes",
    "resume_versions",
    "job_roles",
    "job_sources",
    "source_connections",
    "companies",
    "jobs",
    "job_source_mappings",
    "job_matches",
    "matching_configurations",
    "applications",
    "application_events",
    "answer_bank",
    "contacts",
    "email_templates",
    "email_messages",
    "email_events",
    "scheduler_jobs",
    "scheduler_runs",
    "worker_jobs",
    "notifications",
    "audit_logs",
    "system_settings",
    "usage_quotas",
    "service_heartbeats",
)
EXTRA = {
    "sessions": ["expires_at"],
    "job_sources": ["last_success"],
    "source_connections": ["tested_at"],
    "jobs": ["posted_at"],
    "applications": ["applied_at"],
    "contacts": ["follow_up_at"],
    "email_messages": ["scheduled_at", "sent_at"],
    "scheduler_jobs": ["next_run", "last_run"],
    "scheduler_runs": ["started_at", "ended_at"],
    "worker_jobs": ["available_at", "lease_until"],
    "service_heartbeats": ["seen_at"],
}


def change(precision):
    if op.get_bind().dialect.name != "mysql":
        return
    non_null = {"created_at", "updated_at", "expires_at", "next_run", "available_at", "seen_at"}
    for table in TABLES:
        for column in ["created_at", "updated_at", *EXTRA.get(table, [])]:
            op.alter_column(
                table,
                column,
                type_=DATETIME(fsp=precision),
                existing_type=DATETIME(),
                existing_nullable=column not in non_null,
            )


def upgrade():
    change(6)


def downgrade():
    change(0)
