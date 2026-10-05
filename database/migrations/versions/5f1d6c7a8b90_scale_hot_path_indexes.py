"""Add tenant-aware indexes for high-volume list and worker queries."""

from alembic import op


revision = "5f1d6c7a8b90"
down_revision = "3e4527c71d2f"
branch_labels = None
depends_on = None


INDEXES = (
    ("ix_jobs_user_created", "jobs", ["user_id", "created_at"]),
    ("ix_matches_user_role_score", "job_matches", ["user_id", "role_id", "score"]),
    ("ix_applications_user_updated", "applications", ["user_id", "updated_at"]),
    ("ix_schedules_due", "scheduler_jobs", ["enabled", "next_run"]),
    ("ix_runs_user_created", "scheduler_runs", ["user_id", "created_at"]),
    ("ix_tasks_user_status", "worker_jobs", ["user_id", "status"]),
    ("ix_notifications_user_created", "notifications", ["user_id", "created_at"]),
)


def upgrade():
    for name, table, columns in INDEXES:
        op.create_index(name, table, columns, unique=False)


def downgrade():
    for name, table, _ in reversed(INDEXES):
        op.drop_index(name, table_name=table)
