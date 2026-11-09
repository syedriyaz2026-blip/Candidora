"""Expand public marketing leads into a scoped CRM pipeline."""

import sqlalchemy as sa
from alembic import op

revision = "be12345678901"
down_revision = "bd12345678901"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_columns = {column["name"] for column in inspector.get_columns("marketing_leads")}
    additions = [
        ("name", sa.Column("name", sa.String(160), nullable=False, server_default="")),
        ("phone", sa.Column("phone", sa.String(40), nullable=False, server_default="")),
        ("company_name", sa.Column("company_name", sa.String(160), nullable=False, server_default="")),
        ("job_title", sa.Column("job_title", sa.String(160), nullable=False, server_default="")),
        ("lead_type", sa.Column("lead_type", sa.String(30), nullable=False, server_default="GENERAL")),
        ("campaign", sa.Column("campaign", sa.String(120), nullable=False, server_default="")),
        ("landing_path", sa.Column("landing_path", sa.String(500), nullable=False, server_default="/")),
        # MySQL rejects server defaults on TEXT and JSON. Add nullable, then
        # backfill and tighten the TEXT column below.
        ("message", sa.Column("message", sa.Text(), nullable=True)),
        ("consent_version", sa.Column("consent_version", sa.String(40), nullable=False, server_default="website-v1")),
        ("status", sa.Column("status", sa.String(30), nullable=False, server_default="NEW")),
        ("assigned_to_user_id", sa.Column("assigned_to_user_id", sa.String(36), nullable=True)),
        ("next_follow_up_at", sa.Column("next_follow_up_at", sa.DateTime(), nullable=True)),
        ("last_contacted_at", sa.Column("last_contacted_at", sa.DateTime(), nullable=True)),
        ("converted_at", sa.Column("converted_at", sa.DateTime(), nullable=True)),
        ("converted_entity_type", sa.Column("converted_entity_type", sa.String(30), nullable=True)),
        ("converted_entity_id", sa.Column("converted_entity_id", sa.String(36), nullable=True)),
        ("metadata_json", sa.Column("metadata_json", sa.JSON(), nullable=True)),
    ]
    with op.batch_alter_table("marketing_leads") as batch:
        for name, column in additions:
            if name not in existing_columns:
                batch.add_column(column)
        foreign_keys = {foreign_key.get("name") for foreign_key in inspector.get_foreign_keys("marketing_leads")}
        if "fk_marketing_leads_assigned_to_user_id" not in foreign_keys:
            batch.create_foreign_key(
                "fk_marketing_leads_assigned_to_user_id",
                "users",
                ["assigned_to_user_id"],
                ["id"],
                ondelete="SET NULL",
            )

    # Preserve the ORM contract without relying on a MySQL-incompatible
    # server default for TEXT. This also handles existing lead rows safely.
    op.execute(sa.text("UPDATE marketing_leads SET message = :empty WHERE message IS NULL").bindparams(empty=""))
    with op.batch_alter_table("marketing_leads") as batch:
        batch.alter_column("message", existing_type=sa.Text(), nullable=False)

    indexes = {index["name"] for index in inspector.get_indexes("marketing_leads")}
    for name, columns in (
        ("ix_marketing_leads_status_created", ["status", "created_at"]),
        ("ix_marketing_leads_type_status", ["lead_type", "status"]),
        ("ix_marketing_leads_assignee_follow_up", ["assigned_to_user_id", "next_follow_up_at"]),
        ("ix_marketing_leads_lead_type", ["lead_type"]),
        ("ix_marketing_leads_status", ["status"]),
        ("ix_marketing_leads_assigned_to_user_id", ["assigned_to_user_id"]),
        ("ix_marketing_leads_next_follow_up_at", ["next_follow_up_at"]),
    ):
        if name not in indexes:
            op.create_index(name, "marketing_leads", columns, unique=False)

    if "marketing_lead_activities" not in inspector.get_table_names():
        op.create_table(
            "marketing_lead_activities",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column(
                "lead_id",
                sa.String(36),
                sa.ForeignKey("marketing_leads.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "actor_user_id",
                sa.String(36),
                sa.ForeignKey("users.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("activity_type", sa.String(30), nullable=False),
            sa.Column("note", sa.Text(), nullable=False),
            sa.Column("occurred_at", sa.DateTime(), nullable=False),
            sa.Column("metadata_json", sa.JSON(), nullable=False),
        )
        op.create_index(
            "ix_marketing_lead_activities_lead_occurred",
            "marketing_lead_activities",
            ["lead_id", "occurred_at"],
            unique=False,
        )
        for name, columns in (
            ("ix_marketing_lead_activities_created_at", ["created_at"]),
            ("ix_marketing_lead_activities_lead_id", ["lead_id"]),
            ("ix_marketing_lead_activities_actor_user_id", ["actor_user_id"]),
            ("ix_marketing_lead_activities_activity_type", ["activity_type"]),
            ("ix_marketing_lead_activities_occurred_at", ["occurred_at"]),
        ):
            op.create_index(name, "marketing_lead_activities", columns, unique=False)

    # The ORM models storage_key as a unique constraint, so the duplicate
    # explicit index from the older governance migration is not part of the
    # canonical schema and causes Alembic drift on SQLite.
    storage_indexes = {index["name"] for index in sa.inspect(bind).get_indexes("storage_manifests")}
    if "ix_storage_manifests_storage_key" in storage_indexes:
        op.drop_index("ix_storage_manifests_storage_key", table_name="storage_manifests")


def downgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "marketing_lead_activities" in inspector.get_table_names():
        op.drop_table("marketing_lead_activities")

    # MySQL will not drop an index that backs a foreign key. Remove the
    # assignee constraint before dropping the assignee indexes below.
    foreign_keys = {foreign_key.get("name") for foreign_key in inspector.get_foreign_keys("marketing_leads")}
    if "fk_marketing_leads_assigned_to_user_id" in foreign_keys:
        with op.batch_alter_table("marketing_leads") as batch:
            batch.drop_constraint("fk_marketing_leads_assigned_to_user_id", type_="foreignkey")

    indexes = {index["name"] for index in inspector.get_indexes("marketing_leads")}
    for name in (
        "ix_marketing_leads_next_follow_up_at",
        "ix_marketing_leads_assigned_to_user_id",
        "ix_marketing_leads_status",
        "ix_marketing_leads_lead_type",
        "ix_marketing_leads_assignee_follow_up",
        "ix_marketing_leads_type_status",
        "ix_marketing_leads_status_created",
    ):
        if name in indexes:
            op.drop_index(name, table_name="marketing_leads")
    columns = {column["name"] for column in inspector.get_columns("marketing_leads")}
    with op.batch_alter_table("marketing_leads") as batch:
        for name in (
            "metadata_json",
            "converted_entity_id",
            "converted_entity_type",
            "converted_at",
            "last_contacted_at",
            "next_follow_up_at",
            "assigned_to_user_id",
            "status",
            "consent_version",
            "message",
            "landing_path",
            "campaign",
            "lead_type",
            "job_title",
            "company_name",
            "phone",
            "name",
        ):
            if name in columns:
                batch.drop_column(name)
    storage_indexes = {index["name"] for index in sa.inspect(bind).get_indexes("storage_manifests")}
    if "ix_storage_manifests_storage_key" not in storage_indexes:
        op.create_index("ix_storage_manifests_storage_key", "storage_manifests", ["storage_key"], unique=True)
