"""Enforce notification dedupe keys without discarding legacy notifications."""

import sqlalchemy as sa
from alembic import op

revision = "k12345678901"
down_revision = "j12345678901"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("notifications") as batch:
        batch.alter_column("dedupe_key", existing_type=sa.String(length=160), nullable=True)
    connection = op.get_bind()
    rows = connection.execute(
        sa.text(
            "SELECT id, user_id, dedupe_key FROM notifications "
            "WHERE dedupe_key IS NOT NULL AND dedupe_key <> '' ORDER BY created_at, id"
        )
    ).mappings()
    seen = set()
    for row in rows:
        key = (row["user_id"], row["dedupe_key"])
        if key in seen:
            connection.execute(
                sa.text("UPDATE notifications SET dedupe_key = NULL WHERE id = :id"),
                {"id": row["id"]},
            )
        else:
            seen.add(key)
    connection.execute(sa.text("UPDATE notifications SET dedupe_key = NULL WHERE dedupe_key = ''"))
    op.create_index("uq_notifications_user_dedupe", "notifications", ["user_id", "dedupe_key"], unique=True)


def downgrade():
    op.drop_index("uq_notifications_user_dedupe", table_name="notifications")
    with op.batch_alter_table("notifications") as batch:
        batch.alter_column("dedupe_key", existing_type=sa.String(length=160), nullable=False)
