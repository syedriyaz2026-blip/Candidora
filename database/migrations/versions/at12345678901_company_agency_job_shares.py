"""Add explicit company hiring modes and revocable agency job shares."""

import sqlalchemy as sa
from alembic import op


revision = "at12345678901"
down_revision = "as12345678901"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("jobs") as batch:
        batch.add_column(
            sa.Column("hiring_mode", sa.String(length=30), nullable=False, server_default="DIRECT_AND_AGENCY")
        )
        batch.create_index("ix_jobs_hiring_mode", ["hiring_mode"], unique=False)

    op.create_table(
        "agency_job_shares",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("job_id", sa.String(length=36), nullable=False),
        sa.Column("organization_id", sa.String(length=36), nullable=False),
        sa.Column("agency_id", sa.String(length=36), nullable=False),
        sa.Column("contract_id", sa.String(length=36), nullable=False),
        sa.Column("shared_by_user_id", sa.String(length=36), nullable=False),
        sa.Column("accepted_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="PENDING"),
        sa.Column("permissions", sa.JSON(), nullable=False),
        sa.Column("max_submissions", sa.Integer(), nullable=True),
        sa.Column("submission_deadline", sa.DateTime(), nullable=True),
        sa.Column("accepted_at", sa.DateTime(), nullable=True),
        sa.Column("revoked_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["agency_id"], ["agencies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["contract_id"], ["client_contracts.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["shared_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["accepted_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("job_id", "agency_id"),
    )
    op.create_index("ix_agency_job_shares_job_id", "agency_job_shares", ["job_id"], unique=False)
    op.create_index("ix_agency_job_shares_created_at", "agency_job_shares", ["created_at"], unique=False)
    op.create_index("ix_agency_job_shares_organization_id", "agency_job_shares", ["organization_id"], unique=False)
    op.create_index("ix_agency_job_shares_agency_id", "agency_job_shares", ["agency_id"], unique=False)
    op.create_index("ix_agency_job_shares_contract_id", "agency_job_shares", ["contract_id"], unique=False)
    op.create_index("ix_agency_job_shares_shared_by_user_id", "agency_job_shares", ["shared_by_user_id"], unique=False)
    op.create_index("ix_agency_job_shares_accepted_by_user_id", "agency_job_shares", ["accepted_by_user_id"], unique=False)
    op.create_index("ix_agency_job_shares_status", "agency_job_shares", ["status"], unique=False)
    op.create_index("ix_agency_job_shares_submission_deadline", "agency_job_shares", ["submission_deadline"], unique=False)
    op.create_index("ix_agency_job_shares_agency_status", "agency_job_shares", ["agency_id", "status"], unique=False)
    op.create_index("ix_agency_job_shares_job_status", "agency_job_shares", ["job_id", "status"], unique=False)


def downgrade():
    op.drop_table("agency_job_shares")
    with op.batch_alter_table("jobs") as batch:
        batch.drop_index("ix_jobs_hiring_mode")
        batch.drop_column("hiring_mode")
