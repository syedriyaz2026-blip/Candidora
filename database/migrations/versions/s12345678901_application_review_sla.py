"""Add an auditable due date for recruiter review of applications."""

import sqlalchemy as sa
from alembic import op

revision = "s12345678901"
down_revision = "r12345678901"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    if "review_due_at" not in {column["name"] for column in sa.inspect(bind).get_columns("applications")}:
        op.add_column("applications", sa.Column("review_due_at", sa.DateTime(), nullable=True))
    if "ix_applications_review_due_at" not in {index["name"] for index in sa.inspect(bind).get_indexes("applications")}:
        op.create_index("ix_applications_review_due_at", "applications", ["review_due_at"], unique=False)


def downgrade():
    op.drop_index("ix_applications_review_due_at", table_name="applications")
    op.drop_column("applications", "review_due_at")
