"""Add versioned resume parsing and explainable match provenance."""

import sqlalchemy as sa
from alembic import op

revision = "9c4d5e6f7081"
down_revision = "8b3c4d5e6f70"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "resume_versions", sa.Column("status", sa.String(length=30), nullable=False, server_default="COMPLETED")
    )
    op.add_column("resume_versions", sa.Column("error", sa.String(length=500), nullable=True))
    op.add_column("resume_versions", sa.Column("parsed", sa.JSON(), nullable=False, server_default=sa.text("('{}')")))
    op.create_table(
        "resume_parse_attempts",
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("parser_version", sa.String(length=30), nullable=False, server_default="structured-v2"),
        sa.Column("error", sa.String(length=500), nullable=True),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_resume_parse_attempts_status", "resume_parse_attempts", ["status"], unique=False)
    op.create_index("ix_resume_parse_attempts_user_id", "resume_parse_attempts", ["user_id"], unique=False)
    op.add_column("jobs", sa.Column("requirements", sa.JSON(), nullable=False, server_default=sa.text("('{}')")))
    op.add_column("jobs", sa.Column("requirements_version", sa.Integer(), nullable=False, server_default="1"))
    op.add_column("job_matches", sa.Column("resume_version_id", sa.String(length=36), nullable=True))
    op.add_column("job_matches", sa.Column("job_version", sa.Integer(), nullable=False, server_default="1"))
    op.add_column(
        "job_matches", sa.Column("engine_version", sa.String(length=30), nullable=False, server_default="rules-v2")
    )
    op.add_column("job_matches", sa.Column("input_hash", sa.String(length=64), nullable=False, server_default=""))
    with op.batch_alter_table("job_matches") as batch:
        batch.create_foreign_key(
            "fk_job_matches_resume_version", "resume_versions", ["resume_version_id"], ["id"], ondelete="SET NULL"
        )


def downgrade():
    with op.batch_alter_table("job_matches") as batch:
        batch.drop_constraint("fk_job_matches_resume_version", type_="foreignkey")
    for name in ("input_hash", "engine_version", "job_version", "resume_version_id"):
        op.drop_column("job_matches", name)
    op.drop_column("jobs", "requirements_version")
    op.drop_column("jobs", "requirements")
    op.drop_table("resume_parse_attempts")
    for name in ("parsed", "error", "status"):
        op.drop_column("resume_versions", name)
