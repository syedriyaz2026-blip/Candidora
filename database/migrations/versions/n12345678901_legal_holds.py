"""Add administrative legal holds for retention governance."""

import sqlalchemy as sa
from alembic import op

revision = "n12345678901"
down_revision = "m12345678901"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "legal_holds",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("subject_type", sa.String(length=20), nullable=False),
        sa.Column("subject_id", sa.String(length=36), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("released_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_legal_holds_created_at", "legal_holds", ["created_at"])
    op.create_index("ix_legal_holds_active", "legal_holds", ["active"])
    op.create_index("ix_legal_holds_subject_active", "legal_holds", ["subject_type", "subject_id", "active"])


def downgrade():
    op.drop_index("ix_legal_holds_subject_active", table_name="legal_holds")
    op.drop_index("ix_legal_holds_active", table_name="legal_holds")
    op.drop_index("ix_legal_holds_created_at", table_name="legal_holds")
    op.drop_table("legal_holds")
