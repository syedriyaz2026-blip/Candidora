"""Add explicit account types and moderated agency job postings."""

import sqlalchemy as sa
from alembic import op

revision = "7a2b3c4d5e6f"
down_revision = "5f1d6c7a8b90"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "agencies",
        sa.Column("owner_user_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="PENDING"),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("owner_user_id"),
    )
    op.create_index("ix_agencies_owner_user_id", "agencies", ["owner_user_id"], unique=False)
    op.create_index("ix_agencies_status", "agencies", ["status"], unique=False)
    op.create_table(
        "agency_members",
        sa.Column("agency_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("role", sa.String(length=30), nullable=False, server_default="RECRUITER"),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["agency_id"], ["agencies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("agency_id", "user_id"),
    )
    op.create_index("ix_agency_members_agency_id", "agency_members", ["agency_id"], unique=False)
    op.create_index("ix_agency_members_user_id", "agency_members", ["user_id"], unique=False)
    op.add_column("users", sa.Column("account_type", sa.String(length=20), nullable=False, server_default="candidate"))
    op.add_column(
        "users", sa.Column("agency_status", sa.String(length=30), nullable=False, server_default="NOT_APPLICABLE")
    )
    op.create_index("ix_users_agency_status", "users", ["agency_status"], unique=False)
    op.add_column("jobs", sa.Column("posting_type", sa.String(length=20), nullable=False, server_default="DISCOVERY"))
    op.add_column("jobs", sa.Column("approval_status", sa.String(length=30), nullable=False, server_default="APPROVED"))
    op.add_column("jobs", sa.Column("published_at", sa.DateTime(), nullable=True))
    op.add_column("jobs", sa.Column("agency_id", sa.String(length=36), nullable=True))
    with op.batch_alter_table("jobs") as batch:
        batch.create_foreign_key("fk_jobs_agency_id", "agencies", ["agency_id"], ["id"], ondelete="SET NULL")
    op.create_index("ix_jobs_agency_id", "jobs", ["agency_id"], unique=False)
    op.create_index("ix_jobs_approval_status", "jobs", ["approval_status"], unique=False)


def downgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    job_indexes = {index["name"] for index in inspector.get_indexes("jobs")}
    if "ix_jobs_approval_status" in job_indexes:
        op.drop_index("ix_jobs_approval_status", table_name="jobs")
    if bind.dialect.name != "sqlite" and "fk_jobs_agency_id" in {
        fk.get("name") for fk in inspector.get_foreign_keys("jobs")
    }:
        op.drop_constraint("fk_jobs_agency_id", "jobs", type_="foreignkey")
    if "ix_jobs_agency_id" in job_indexes:
        op.drop_index("ix_jobs_agency_id", table_name="jobs")
    job_columns = {column["name"] for column in inspector.get_columns("jobs")}
    for column_name in ("agency_id", "published_at", "approval_status", "posting_type"):
        if column_name in job_columns:
            op.drop_column("jobs", column_name)
    op.drop_table("agency_members")
    op.drop_table("agencies")
    op.drop_index("ix_users_agency_status", table_name="users")
    op.drop_column("users", "agency_status")
    op.drop_column("users", "account_type")
