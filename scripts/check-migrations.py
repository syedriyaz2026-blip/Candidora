"""Exercise reversible migrations against only the workspace test database."""

import os
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config
from dotenv import dotenv_values
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
values = dotenv_values(root / ".env")
source = make_url(values["DATABASE_URL"])
if (
    source.host != "127.0.0.1"
    or source.port != 28779
    or source.database != "jobagent"
    or source.get_backend_name() != "mysql"
):
    raise SystemExit("Migration reset is restricted to this workspace's local MySQL test database")
test_url = source.set(database="jobagent_test")
os.environ["DATABASE_URL"] = test_url.render_as_string(hide_password=False)
from backend import models  # noqa: E402, F401
from backend.db import Base  # noqa: E402

test_engine = create_engine(test_url)
with test_engine.begin() as connection:
    connection.execute(text("SET FOREIGN_KEY_CHECKS=0"))
    for table in reversed(list(Base.metadata.tables.values())):
        connection.execute(text(f"DROP TABLE IF EXISTS `{table.name.replace('`', '``')}`"))
    connection.execute(text("SET FOREIGN_KEY_CHECKS=1"))
    connection.execute(text("DROP TABLE IF EXISTS alembic_version"))
config = Config(str(root / "alembic.ini"))
command.upgrade(config, "head")
command.check(config)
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
print("MySQL migration upgrade, drift, downgrade, re-upgrade and timestamp precision checks passed.")
