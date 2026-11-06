"""Track session activity for idle timeout enforcement."""

import sqlalchemy as sa
from alembic import op

revision = "b12345678901"
# Reconcile the existing statutory branch with the attendance migration
# already present in this working tree.
down_revision = ("z12345678901", "al12345678901")
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("sessions", sa.Column("last_activity_at", sa.DateTime(), nullable=True))
    op.create_index("ix_sessions_last_activity_at", "sessions", ["last_activity_at"], unique=False)


def downgrade():
    op.drop_index("ix_sessions_last_activity_at", table_name="sessions")
    op.drop_column("sessions", "last_activity_at")
