"""Exercise reversible migrations against only the workspace test database."""

import os
import sys
import time
from pathlib import Path

from alembic import command
from alembic.config import Config
from dotenv import dotenv_values
from sqlalchemy import create_engine, text
from sqlalchemy.schema import DropTable

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))

from scripts.migration_test_target import migration_test_target  # noqa: E402

# The rehearsal resets one shared local test database. Serialize concurrent
# local/CI invocations so two runners cannot interleave downgrade/upgrade DDL.
lock_path = root / ".runtime" / "mysql-migration-check.lock"
lock_path.parent.mkdir(parents=True, exist_ok=True)
lock_handle = lock_path.open("a+")
lock_handle.write("0")
lock_handle.flush()
lock_handle.seek(0)
deadline = time.monotonic() + 600
while True:
    try:
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(lock_handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(lock_handle.fileno(), fcntl.LOCK_NB | fcntl.LOCK_EX)
        break
    except (BlockingIOError, OSError):
        if time.monotonic() >= deadline:
            raise SystemExit("Timed out waiting for another local MySQL migration rehearsal")
        time.sleep(1)

test_url = migration_test_target(dotenv_values(root / ".env"), os.environ)
os.environ["DATABASE_URL"] = test_url.render_as_string(hide_password=False)
from backend import models  # noqa: E402, F401
from backend.db import Base  # noqa: E402

test_engine = create_engine(test_url)
with test_engine.begin() as connection:
    connection.execute(text("SET FOREIGN_KEY_CHECKS=0"))
    for table in reversed(list(Base.metadata.tables.values())):
        connection.execute(DropTable(table, if_exists=True))
    connection.execute(text("SET FOREIGN_KEY_CHECKS=1"))
    connection.execute(text("DROP TABLE IF EXISTS alembic_version"))
config = Config(str(root / "alembic.ini"))
command.upgrade(config, "head")
command.check(config)
if os.getenv("MIGRATION_ROLLBACK_CHECK", "").lower() in {"1", "true", "yes"}:
    command.downgrade(config, "base")
    command.upgrade(config, "head")
    command.check(config)
with test_engine.connect() as connection:
    precision = connection.execute(
        text(
            "SELECT DATETIME_PRECISION FROM information_schema.COLUMNS "
            "WHERE TABLE_SCHEMA='jobagent_test' AND TABLE_NAME='worker_jobs' "
            "AND COLUMN_NAME='available_at'"
        )
    ).scalar_one()
    assert precision == 6, "Worker timestamps must retain microseconds"
mode = (
    "upgrade, drift, rollback, re-upgrade and timestamp precision"
    if os.getenv("MIGRATION_ROLLBACK_CHECK", "").lower() in {"1", "true", "yes"}
    else "upgrade, drift and timestamp precision"
)
print(f"MySQL migration {mode} checks passed.")
