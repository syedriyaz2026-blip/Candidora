"""Add structured human review scores to interview assessments."""

import sqlalchemy as sa
from alembic import op

revision = "i12345678901"
down_revision = "h12345678901"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("interview_reviews", sa.Column("score", sa.Float(), nullable=True))


def downgrade():
    op.drop_column("interview_reviews", "score")
