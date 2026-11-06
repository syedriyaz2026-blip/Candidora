"""Add first-class, configurable recruitment stages per agency job."""

import sqlalchemy as sa
from alembic import op

revision = "g12345678901"
down_revision = "c1d2e3f4a567"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "recruitment_stages",
        sa.Column("job_id", sa.String(length=36), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("key", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("stage_type", sa.String(length=30), nullable=False, server_default="CUSTOM"),
        sa.Column("config", sa.JSON(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("job_id", "position"),
        sa.UniqueConstraint("job_id", "key"),
    )
    op.create_index("ix_recruitment_stages_job_id", "recruitment_stages", ["job_id"], unique=False)
    op.create_index("ix_recruitment_stages_active", "recruitment_stages", ["active"], unique=False)
    op.create_index("ix_recruitment_stages_created_at", "recruitment_stages", ["created_at"], unique=False)
    op.add_column("applications", sa.Column("stage_id", sa.String(length=36), nullable=True))
    op.create_index("ix_applications_stage_id", "applications", ["stage_id"], unique=False)
    with op.batch_alter_table("applications") as batch:
        batch.create_foreign_key(
            "fk_applications_stage_id", "recruitment_stages", ["stage_id"], ["id"], ondelete="SET NULL"
        )


def downgrade():
    with op.batch_alter_table("applications") as batch:
        batch.drop_constraint("fk_applications_stage_id", type_="foreignkey")
    op.drop_index("ix_applications_stage_id", table_name="applications")
    op.drop_column("applications", "stage_id")
    op.drop_table("recruitment_stages")
