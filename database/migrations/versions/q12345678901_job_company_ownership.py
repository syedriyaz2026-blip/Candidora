"""Track the company organization that owns a job posted by an agency."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

revision = "q12345678901"
down_revision = "p12345678901"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    columns = {column["name"] for column in inspect(bind).get_columns("jobs")}
    if "organization_id" not in columns:
        op.add_column("jobs", sa.Column("organization_id", sa.String(length=36), nullable=True))
    if bind.dialect.name != "sqlite" and "organization_id" not in {
        fk.get("name") for fk in inspect(bind).get_foreign_keys("jobs")
    }:
        op.create_foreign_key(
            "fk_jobs_organization_id", "jobs", "organizations", ["organization_id"], ["id"], ondelete="SET NULL"
        )
    if "ix_jobs_organization_id" not in {index["name"] for index in inspect(bind).get_indexes("jobs")}:
        op.create_index("ix_jobs_organization_id", "jobs", ["organization_id"], unique=False)


def downgrade():
    op.drop_index("ix_jobs_organization_id", table_name="jobs")
    bind = op.get_bind()
    if bind.dialect.name != "sqlite":
        op.drop_constraint("fk_jobs_organization_id", "jobs", type_="foreignkey")
    op.drop_column("jobs", "organization_id")
