"""Persist the explainable match decision used for an application."""

from alembic import op
import sqlalchemy as sa


revision = "r12345678901"
down_revision = "q12345678901"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {column["name"] for column in inspector.get_columns("applications")}
    if "match_score" not in columns:
        op.add_column("applications", sa.Column("match_score", sa.Float(), nullable=True))
    if "match_decision" not in columns:
        op.add_column("applications", sa.Column("match_decision", sa.String(length=40), nullable=True))
    if "match_snapshot" not in columns:
        op.add_column("applications", sa.Column("match_snapshot", sa.JSON(), nullable=True))
    if "matched_job_version" not in columns:
        op.add_column("applications", sa.Column("matched_job_version", sa.Integer(), nullable=True))
    indexes = {index["name"] for index in inspector.get_indexes("applications")}
    if "ix_applications_match_decision" not in indexes:
        op.create_index("ix_applications_match_decision", "applications", ["match_decision"], unique=False)


def downgrade():
    op.drop_index("ix_applications_match_decision", table_name="applications")
    op.drop_column("applications", "matched_job_version")
    op.drop_column("applications", "match_snapshot")
    op.drop_column("applications", "match_decision")
    op.drop_column("applications", "match_score")
