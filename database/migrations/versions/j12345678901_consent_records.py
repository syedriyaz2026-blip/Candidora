"""Add append-only purpose/version consent records."""

import sqlalchemy as sa
from alembic import op

revision = "j12345678901"
down_revision = "i12345678901"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "consent_records",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("purpose", sa.String(length=80), nullable=False),
        sa.Column("version", sa.String(length=40), nullable=False),
        sa.Column("action", sa.String(length=20), nullable=False),
        sa.Column("source", sa.String(length=40), nullable=False),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_consent_records_user_id", "consent_records", ["user_id"])
    op.create_index("ix_consent_records_created_at", "consent_records", ["created_at"])
    op.create_index(
        "ix_consent_records_user_purpose_created",
        "consent_records",
        ["user_id", "purpose", "created_at"],
    )


def downgrade():
    op.drop_index("ix_consent_records_user_purpose_created", table_name="consent_records")
    op.drop_index("ix_consent_records_created_at", table_name="consent_records")
    op.drop_index("ix_consent_records_user_id", table_name="consent_records")
    op.drop_table("consent_records")
