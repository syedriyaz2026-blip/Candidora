"""Allow notification links that contain signed workflow tokens."""

import sqlalchemy as sa
from alembic import op

revision = "l12345678901"
down_revision = "k12345678901"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("notifications") as batch:
        batch.alter_column("href", existing_type=sa.String(length=200), type_=sa.String(length=2048))


def downgrade():
    with op.batch_alter_table("notifications") as batch:
        batch.alter_column("href", existing_type=sa.String(length=2048), type_=sa.String(length=200))
