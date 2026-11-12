import importlib.util
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations


def migration_module():
    path = (
        Path(__file__).resolve().parents[1]
        / "database/migrations/versions/cm12345678901_relationship_catalogue_indexes.py"
    )
    spec = importlib.util.spec_from_file_location("schema_parity_migration", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("orphan", [False, True])
def test_sqlite_job_role_repair_preserves_existing_job_children(tmp_path, orphan):
    engine = sa.create_engine(f"sqlite:///{(tmp_path / 'job-role.db').as_posix()}")
    migration = migration_module()
    with engine.connect() as connection:
        connection.exec_driver_sql("PRAGMA foreign_keys=ON")
        connection.exec_driver_sql("CREATE TABLE universal_job_roles (id TEXT PRIMARY KEY)")
        connection.exec_driver_sql("CREATE TABLE jobs (id TEXT PRIMARY KEY, universal_role_id TEXT)")
        connection.exec_driver_sql(
            "CREATE TABLE job_children (id TEXT PRIMARY KEY, job_id TEXT REFERENCES jobs(id) ON DELETE CASCADE)"
        )
        if not orphan:
            connection.exec_driver_sql("INSERT INTO universal_job_roles VALUES ('role')")
        connection.exec_driver_sql("INSERT INTO jobs VALUES ('job', 'role')")
        connection.exec_driver_sql("INSERT INTO job_children VALUES ('application', 'job')")
        connection.commit()
        context = MigrationContext.configure(connection)
        with Operations.context(context), context.begin_transaction(_per_migration=True):
            if orphan:
                with pytest.raises(RuntimeError, match="orphaned"):
                    migration.repair_sqlite_job_role_link()
                assert sa.inspect(connection).get_foreign_keys("jobs") == []
            else:
                migration.repair_sqlite_job_role_link()
                assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
                with pytest.raises(sa.exc.IntegrityError), connection.begin_nested():
                    connection.exec_driver_sql("INSERT INTO jobs VALUES ('bad', 'missing')")
                connection.exec_driver_sql("DELETE FROM universal_job_roles WHERE id='role'")
                assert connection.exec_driver_sql("SELECT universal_role_id FROM jobs WHERE id='job'").scalar() is None
                migration.repair_sqlite_job_role_link(remove=True)
                migration.repair_sqlite_job_role_link()
            assert connection.exec_driver_sql("SELECT id FROM job_children").scalar_one() == "application"
            assert connection.exec_driver_sql("SELECT id FROM jobs").scalar_one() == "job"
            assert connection.exec_driver_sql("PRAGMA foreign_key_check").all() == []
    engine.dispose()
