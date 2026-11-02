"""Restart an already-initialized portable MySQL inside this workspace, if needed."""

import socket
import subprocess
import time
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy.engine import make_url

root = Path(__file__).resolve().parents[1]
values = dotenv_values(root / ".env")
url = make_url(values.get("DATABASE_URL", "sqlite:///local.db"))
if url.get_backend_name() != "mysql" or url.host != "127.0.0.1" or url.port != 28779:
    raise SystemExit(0)


def ready():
    try:
        with socket.create_connection(("127.0.0.1", 28779), timeout=1):
            return True
    except OSError:
        return False


if ready():
    print("Configured local database port is available.")
    raise SystemExit(0)
base = root / ".runtime/mysql-local/mysql-8.4.10-winx64"
data = root / ".runtime/mysql-local/data"
executable = base / "bin/mysqld.exe"
if not executable.is_file() or not (data / "auto.cnf").is_file():
    raise SystemExit("Start your configured MySQL service. No initialized workspace portable instance was found.")
subprocess.Popen(
    [
        str(executable),
        "--no-defaults",
        f"--basedir={base.as_posix()}",
        f"--datadir={data.as_posix()}",
        "--bind-address=127.0.0.1",
        "--port=28779",
        "--mysqlx=0",
        f"--log-error={(root / '.runtime/mysql-local/server.log').as_posix()}",
        f"--pid-file={(root / '.runtime/mysql-local/mysql.pid').as_posix()}",
    ],
    cwd=root,
    creationflags=subprocess.CREATE_NO_WINDOW,
)
for _ in range(30):
    if ready():
        print("Workspace portable MySQL started on 127.0.0.1:28779.")
        raise SystemExit(0)
    time.sleep(1)
raise SystemExit("MySQL did not become ready; check .runtime/mysql-local/server.log")
