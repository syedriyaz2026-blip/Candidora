"""Add privacy-minimal public marketing lead capture."""

import sqlalchemy as sa
from alembic import op

revision = "aa12345678901"
down_revision = "z12345678901"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "marketing_leads",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("email", sa.String(254), nullable=False),
        sa.Column("interested_in", sa.String(80), nullable=False, server_default=""),
        sa.Column("source", sa.String(200), nullable=False, server_default="/"),
        sa.Column("consent", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.create_index("ix_marketing_leads_email", "marketing_leads", ["email"])
    op.create_index("ix_marketing_leads_created_at", "marketing_leads", ["created_at"])


def downgrade():
    op.drop_table("marketing_leads")
