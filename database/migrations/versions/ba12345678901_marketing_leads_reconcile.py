"""Ensure the public marketing lead table exists on locally bootstrapped databases."""

import sqlalchemy as sa
from alembic import op


revision = "ba12345678901"
down_revision = "az12345678901"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    if "marketing_leads" in sa.inspect(bind).get_table_names():
        return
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
    op.create_index("ix_marketing_leads_email", "marketing_leads", ["email"], unique=False)
    op.create_index("ix_marketing_leads_created_at", "marketing_leads", ["created_at"], unique=False)


def downgrade():
    bind = op.get_bind()
    if "marketing_leads" in sa.inspect(bind).get_table_names():
        op.drop_table("marketing_leads")
