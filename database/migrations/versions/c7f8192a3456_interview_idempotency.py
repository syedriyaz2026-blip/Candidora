"""Add idempotency storage for interview completion callbacks."""

import sqlalchemy as sa
from alembic import op

revision = "c7f8192a3456"
down_revision = "b6f708192334"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("interview_sessions", sa.Column("completion_key", sa.String(length=100), nullable=True))
    op.create_unique_constraint("uq_interview_sessions_completion_key", "interview_sessions", ["completion_key"])


def downgrade():
    op.drop_constraint("uq_interview_sessions_completion_key", "interview_sessions", type_="unique")
    op.drop_column("interview_sessions", "completion_key")
