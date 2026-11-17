import importlib.util
import os
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import pytest
import sqlalchemy as sa
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory

from backend.db import Base

ROOT = Path(__file__).resolve().parents[1]


def test_support_migration_constraints_metadata_and_roundtrip(tmp_path):
    migrations = []
    for name in ("cl12345678901_support_desk", "cp12345678901_support_knowledge", "cq12345678901_support_sla", "cr12345678901_support_feedback", "cs12345678901_apprenticeships", "ct12345678901_international_mobility", "cu12345678901_gcc_engagements", "cv12345678901_managed_services", "cw12345678901_managed_incidents", "cx12345678901_integration_registry", "cy12345678901_patient_support"):
        spec = importlib.util.spec_from_file_location(name, ROOT / f"database/migrations/versions/{name}.py")
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        migrations.append(migration)
    engine = sa.create_engine(f"sqlite:///{(tmp_path / 'support-migration.db').as_posix()}")
    with engine.begin() as connection:
        connection.exec_driver_sql("PRAGMA foreign_keys=ON")
        for table in ("organizations", "users", "agencies"):
            connection.exec_driver_sql(f"CREATE TABLE {table} (id VARCHAR(36) PRIMARY KEY)")
            connection.exec_driver_sql(f"INSERT INTO {table} (id) VALUES ('parent')")
        context = MigrationContext.configure(
            connection,
            opts={
                "include_object": lambda obj, name, kind, reflected, compare_to: (
                    name.startswith("support_") if kind == "table" else True
                ),
                "compare_type": True,
            },
        )
        with Operations.context(context):
            for migration in migrations:
                migration.upgrade()
        assert compare_metadata(context, Base.metadata) == []
        insert = sa.text("""INSERT INTO support_tickets
            (id, created_at, updated_at, organization_id, agency_id, requester_id,
             subject, description, category, priority, status, version)
            VALUES (:id, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, :org, :agency, :requester,
                    'Subject', 'Description', 'OTHER', 'NORMAL', :status, 1)""")
        data = {"id": "ticket", "org": "parent", "agency": None, "requester": "parent", "status": "OPEN"}
        connection.execute(insert, data)
        for change in [{"status": "INVALID"}, {"requester": "missing"}, {"agency": "parent"}]:
            with pytest.raises(sa.exc.IntegrityError), connection.begin_nested():
                connection.execute(insert, {**data, "id": "invalid", **change})
        connection.exec_driver_sql("""INSERT INTO support_replies
            (id, created_at, updated_at, ticket_id, author_id, author_kind, body)
            VALUES ('reply', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, 'ticket', 'parent', 'REQUESTER', 'Message')""")
        connection.exec_driver_sql("DELETE FROM support_tickets WHERE id='ticket'")
        assert connection.exec_driver_sql("SELECT COUNT(*) FROM support_replies").scalar() == 0
        with Operations.context(context):
            migrations[10].downgrade()
            migrations[9].downgrade()
            migrations[8].downgrade()
            migrations[7].downgrade()
            migrations[6].downgrade()
            migrations[5].downgrade()
            migrations[4].downgrade()
            migrations[3].downgrade()
            migrations[2].downgrade()
            migrations[1].downgrade()
            migrations[0].downgrade()
            migrations[0].upgrade()
            migrations[1].upgrade()
            migrations[2].upgrade()
            migrations[3].upgrade()
            migrations[4].upgrade()
            migrations[5].upgrade()
            migrations[6].upgrade()
            migrations[7].upgrade()
            migrations[8].upgrade()
            migrations[9].upgrade()
            migrations[10].upgrade()
        assert compare_metadata(context, Base.metadata) == []
        assert connection.exec_driver_sql("SELECT COUNT(*) FROM users").scalar() == 1
        assert connection.exec_driver_sql("PRAGMA foreign_key_check").all() == []
    engine.dispose()


def test_combined_migration_chain_has_one_head_and_upgrades_on_isolated_database():
    script = ScriptDirectory.from_config(Config(str(ROOT / "alembic.ini")))
    assert script.get_heads() == ["cy12345678901"]
    assert script.get_revision("cm12345678901").down_revision == "cl12345678901"
    assert script.get_revision("cl12345678901").down_revision == "ck12345678901"
    assert script.get_revision("ck12345678901").down_revision == "cj12345678901"
    # Use a new file only under the repository's test directory; never read the application URL.
    target = ROOT / ".runtime/tests" / f"support-chain-{uuid4().hex}.db"
    target.parent.mkdir(parents=True, exist_ok=True)
    environment = {**os.environ, "DATABASE_URL": "sqlite:///" + target.as_posix(), "APP_ENV": "testing"}
    for arguments in [("upgrade", "head"), ("downgrade", "ck12345678901"), ("upgrade", "head"), ("check",)]:
        result = subprocess.run(
            [sys.executable, "-m", "alembic", *arguments],
            cwd=ROOT,
            env=environment,
            capture_output=True,
            text=True,
            timeout=180,
        )
        assert result.returncode == 0, result.stdout + result.stderr
    engine = sa.create_engine(environment["DATABASE_URL"])
    with engine.connect() as connection:
        assert connection.exec_driver_sql("SELECT version_num FROM alembic_version").scalar_one() == "cy12345678901"
        assert {"support_tickets", "support_replies"}.issubset(sa.inspect(connection).get_table_names())
        assert connection.exec_driver_sql("PRAGMA foreign_key_check").all() == []
    engine.dispose()
