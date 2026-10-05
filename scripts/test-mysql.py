"""Run destructive schema tests only against the explicitly isolated jobagent_test database."""

import os
import subprocess
import sys
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy.engine import make_url

root = Path(__file__).resolve().parents[1]
values = dotenv_values(root / ".env")
url = make_url(values["DATABASE_URL"])
if url.get_backend_name() != "mysql" or url.host != "127.0.0.1" or url.port != 13367 or url.database != "jobagent":
    raise SystemExit("Expected the workspace-local MySQL instance on port 13367")
test_url = url.set(database="jobagent_test")
child_env = {**os.environ, "TEST_DATABASE_URL": test_url.render_as_string(hide_password=False)}
result = subprocess.run(
    [sys.executable, "-m", "pytest", "--basetemp=.runtime/pytest-mysql", "--junitxml=.runtime/mysql-test-results.xml"],
    cwd=root,
    env=child_env,
)
raise SystemExit(result.returncode)
