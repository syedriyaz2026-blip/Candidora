"""Allow company-owned jobs to issue offers without an agency."""

import sqlalchemy as sa
from alembic import op

revision = "v12345678901"
down_revision = "u12345678901"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("application_offers") as batch:
        batch.alter_column("agency_id", existing_type=sa.String(36), nullable=True)


def downgrade():
    with op.batch_alter_table("application_offers") as batch:
        batch.alter_column("agency_id", existing_type=sa.String(36), nullable=False)
