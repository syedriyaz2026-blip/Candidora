"""Allow notification links that contain signed workflow tokens."""

import sqlalchemy as sa
from alembic import op

revision = "l12345678901"
down_revision = "k12345678901"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("notifications") as batch:
        batch.alter_column("href", existing_type=sa.String(length=200), type_=sa.String(length=2048), nullable=False)


def downgrade():
    connection = op.get_bind()
    long_links = connection.execute(
        sa.text("SELECT COUNT(*) FROM notifications WHERE LENGTH(href) > 200")
    ).scalar_one()
    if long_links:
        raise RuntimeError(
            f"Cannot downgrade notifications.href safely: {long_links} stored links exceed 200 characters"
        )
    with op.batch_alter_table("notifications") as batch:
        batch.alter_column("href", existing_type=sa.String(length=2048), type_=sa.String(length=200), nullable=False)
