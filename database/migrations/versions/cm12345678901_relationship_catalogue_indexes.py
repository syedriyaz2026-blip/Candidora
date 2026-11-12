"""Repair catalogue/ledger indexes and the missing SQLite job-role foreign key."""

import sqlalchemy as sa
from alembic import op

revision = "cm12345678901"
down_revision = "cl12345678901"
branch_labels = None
depends_on = None

INDEXES = {
    "entity_relationships": (
        "created_at", "created_by_user_id", "relationship_type", "revoked_by_user_id",
        "scope_id", "scope_type", "status", "subject_id", "subject_type", "target_id", "target_type",
    ),
    "service_catalogue_items": ("created_at",),
    "service_entitlements": ("created_at",),
    "service_module_relationships": (
        "created_at", "relationship_type", "source_service_id", "status", "target_service_id",
    ),
}
LEGACY = {"ix_entity_relationships_created_by": "created_by_user_id",
          "ix_entity_relationships_revoked_by": "revoked_by_user_id"}


def repair_sqlite_job_role_link(*, remove=False):
    bind = op.get_bind()
    if bind.dialect.name != "sqlite":
        return
    name = "fk_jobs_universal_role_id"
    links = sa.inspect(bind).get_foreign_keys("jobs")
    exists = any(link["constrained_columns"] == ["universal_role_id"] for link in links)
    if exists == (not remove):
        return
    if not remove and bind.execute(sa.text(
        "SELECT jobs.id FROM jobs LEFT JOIN universal_job_roles roles "
        "ON roles.id = jobs.universal_role_id "
        "WHERE jobs.universal_role_id IS NOT NULL AND roles.id IS NULL LIMIT 1"
    )).first():
        raise RuntimeError("Repair orphaned job role references before upgrading; no records were changed")
    # Batch recreation must preserve applications and all other job children.
    enabled = bind.exec_driver_sql("PRAGMA foreign_keys").scalar()
    if enabled:
        with op.get_context().autocommit_block():
            bind.exec_driver_sql("PRAGMA foreign_keys=OFF")
    try:
        with op.batch_alter_table("jobs") as batch:
            if remove:
                batch.drop_constraint(name, type_="foreignkey")
            else:
                batch.create_foreign_key(name, "universal_job_roles", ["universal_role_id"], ["id"], ondelete="SET NULL")
        if bind.exec_driver_sql("PRAGMA foreign_key_check").first():
            raise RuntimeError("Job role migration found invalid foreign keys")
    finally:
        if enabled:
            with op.get_context().autocommit_block():
                bind.exec_driver_sql("PRAGMA foreign_keys=ON")


def upgrade():
    repair_sqlite_job_role_link()
    # Create replacement FK-supporting indexes before removing the old names.
    for table, columns in INDEXES.items():
        for column in columns:
            op.create_index(f"ix_{table}_{column}", table, [column])
    for name in LEGACY:
        op.drop_index(name, table_name="entity_relationships")


def downgrade():
    repair_sqlite_job_role_link(remove=True)
    for name, column in LEGACY.items():
        op.create_index(name, "entity_relationships", [column])
    for table, columns in reversed(tuple(INDEXES.items())):
        for column in reversed(columns):
            op.drop_index(f"ix_{table}_{column}", table_name=table)
