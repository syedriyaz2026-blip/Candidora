"""Add configurable leave-scheme rules."""

import sqlalchemy as sa
from alembic import op

revision = "ag12345678901"
down_revision = "af12345678901"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("leave_policies") as batch:
        batch.add_column(sa.Column("grant_frequency", sa.String(20), nullable=False, server_default="ANNUAL"))
        batch.add_column(sa.Column("carry_forward_days", sa.Float(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("weekend_rule", sa.String(30), nullable=False, server_default="CALENDAR_DAYS"))
        batch.add_column(sa.Column("prorate_enabled", sa.Boolean(), nullable=False, server_default=sa.false()))
        batch.add_column(sa.Column("year_end_action", sa.String(20), nullable=False, server_default="EXPIRE"))


def downgrade():
    with op.batch_alter_table("leave_policies") as batch:
        batch.drop_column("year_end_action")
        batch.drop_column("prorate_enabled")
        batch.drop_column("weekend_rule")
        batch.drop_column("carry_forward_days")
        batch.drop_column("grant_frequency")
