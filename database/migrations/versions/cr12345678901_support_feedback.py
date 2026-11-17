"""Add one-time post-resolution support feedback."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.mysql import DATETIME

revision = "cr12345678901"
down_revision = "cq12345678901"
branch_labels = None
depends_on = None


def upgrade():
    timestamp = sa.DateTime().with_variant(DATETIME(fsp=6), "mysql")
    op.create_table(
        "support_feedback",
        sa.Column("id", sa.String(36), primary_key=True), sa.Column("created_at", timestamp, nullable=False),
        sa.Column("updated_at", timestamp, nullable=False),
        sa.Column("ticket_id", sa.String(36), sa.ForeignKey("support_tickets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("requester_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("rating", sa.Integer(), nullable=False), sa.Column("comment", sa.String(1000), nullable=False, server_default=""),
        sa.UniqueConstraint("ticket_id"), sa.CheckConstraint("rating BETWEEN 1 AND 5", name="ck_support_feedback_rating"),
    )
    for name, columns in {
        "ix_support_feedback_created_at": ["created_at"], "ix_support_feedback_ticket_id": ["ticket_id"],
        "ix_support_feedback_requester_id": ["requester_id"], "ix_support_feedback_created": ["created_at"],
    }.items():
        op.create_index(name, "support_feedback", columns)


def downgrade():
    op.drop_table("support_feedback")
