"""Add recoverable resume deletion timestamps."""

import sqlalchemy as sa
from alembic import op

revision = "o12345678901"
down_revision = "n12345678901"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("resumes", sa.Column("deleted_at", sa.DateTime(), nullable=True))
    op.create_index("ix_resumes_deleted_at", "resumes", ["deleted_at"])


def downgrade():
    op.drop_index("ix_resumes_deleted_at", table_name="resumes")
    op.drop_column("resumes", "deleted_at")
