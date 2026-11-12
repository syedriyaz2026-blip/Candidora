"""Allow distinct interview attempts without discarding historical evidence."""

from contextlib import contextmanager

import sqlalchemy as sa
from alembic import op

revision = "ck12345678901"
down_revision = "cj12345678901"
branch_labels = None
depends_on = None

ATTEMPT_CONSTRAINT = "uq_interview_sessions_attempt"
LEGACY_CONSTRAINT = "uq_interview_sessions_application_id_round_id"
NAMING = {"uq": "uq_%(table_name)s_%(column_0_name)s_%(column_1_name)s"}


@contextmanager
def preserve_children():
    """SQLite batch recreation must not cascade-delete session children."""
    bind = op.get_bind()
    sqlite = bind.dialect.name == "sqlite"
    enabled = bind.exec_driver_sql("PRAGMA foreign_keys").scalar() if sqlite else False
    if enabled:
        with op.get_context().autocommit_block():
            bind.exec_driver_sql("PRAGMA foreign_keys=OFF")
    try:
        yield
        if sqlite and bind.exec_driver_sql("PRAGMA foreign_key_check").first():
            raise RuntimeError("Interview migration found invalid foreign keys")
    finally:
        if enabled:
            with op.get_context().autocommit_block():
                bind.exec_driver_sql("PRAGMA foreign_keys=ON")


def upgrade():
    constraints = sa.inspect(op.get_bind()).get_unique_constraints("interview_sessions")
    legacy = next((item for item in constraints if set(item["column_names"]) == {"application_id", "round_id"}), None)
    with preserve_children(), op.batch_alter_table("interview_sessions", naming_convention=NAMING) as batch:
        # Create first so MySQL retains an index supporting application_id's FK.
        batch.create_unique_constraint(ATTEMPT_CONSTRAINT, ["application_id", "round_id", "attempt"])
        if legacy:
            batch.drop_constraint(legacy["name"] or LEGACY_CONSTRAINT, type_="unique")


def downgrade():
    duplicate = op.get_bind().execute(sa.text(
        "SELECT application_id FROM interview_sessions GROUP BY application_id, round_id HAVING COUNT(*) > 1"
    )).first()
    if duplicate:
        raise RuntimeError("Cannot downgrade interview attempts while retry history exists; preserve or archive it explicitly")
    with preserve_children(), op.batch_alter_table("interview_sessions", naming_convention=NAMING) as batch:
        batch.create_unique_constraint(LEGACY_CONSTRAINT, ["application_id", "round_id"])
        batch.drop_constraint(ATTEMPT_CONSTRAINT, type_="unique")
