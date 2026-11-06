"""Persist human-issued offers and candidate responses."""

import sqlalchemy as sa
from alembic import op

revision = "h12345678901"
down_revision = "g12345678901"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "application_offers",
        sa.Column("application_id", sa.String(length=36), nullable=False),
        sa.Column("agency_id", sa.String(length=36), nullable=False),
        sa.Column("created_by_user_id", sa.String(length=36), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("salary", sa.Float(), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=False, server_default="INR"),
        sa.Column("start_date", sa.DateTime(), nullable=True),
        sa.Column("expires_at", sa.DateTime(), nullable=True),
        sa.Column("terms", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="SENT"),
        sa.Column("response_note", sa.Text(), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["application_id"], ["applications.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["agency_id"], ["agencies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("application_id"),
    )
    op.create_index("ix_application_offers_application_id", "application_offers", ["application_id"], unique=False)
    op.create_index("ix_application_offers_agency_id", "application_offers", ["agency_id"], unique=False)
    op.create_index(
        "ix_application_offers_created_by_user_id", "application_offers", ["created_by_user_id"], unique=False
    )
    op.create_index("ix_application_offers_status", "application_offers", ["status"], unique=False)
    op.create_index("ix_application_offers_created_at", "application_offers", ["created_at"], unique=False)


def downgrade():
    op.drop_table("application_offers")
