"""Add tenant-scoped dynamic form definitions."""

import sqlalchemy as sa
from alembic import op

revision = "al12345678901"
down_revision = "ak12345678901"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "form_definitions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column(
            "organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("code", sa.String(60), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("fields", sa.JSON(), nullable=False),
        sa.Column("validations", sa.JSON(), nullable=False),
        sa.Column("transitions", sa.JSON(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.UniqueConstraint("organization_id", "code"),
    )
    op.create_index("ix_form_definitions_organization_id", "form_definitions", ["organization_id"])
    op.create_index("ix_form_definitions_active", "form_definitions", ["active"])
    op.create_table(
        "form_submissions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column(
            "organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("form_id", sa.String(36), sa.ForeignKey("form_definitions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("values", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(40), nullable=False, server_default="SUBMITTED"),
        sa.Column("submitted_by", sa.String(36), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("review_note", sa.Text(), nullable=False, server_default=""),
    )
    op.create_index("ix_form_submissions_organization_id", "form_submissions", ["organization_id"])
    op.create_index("ix_form_submissions_form_id", "form_submissions", ["form_id"])
    op.create_index("ix_form_submissions_submitted_by", "form_submissions", ["submitted_by"])
    op.create_index("ix_form_submissions_status", "form_submissions", ["status"])


def downgrade():
    op.drop_table("form_submissions")
    op.drop_table("form_definitions")
