"""Initialize only the workspace's isolated MySQL instance; no global service changes."""

import subprocess
import sys
import time
from pathlib import Path

import pymysql
from dotenv import dotenv_values, set_key

ROOT = Path(__file__).resolve().parents[1]
env = dotenv_values(ROOT / ".env")
port = 28779


def configure():
    connection = None
    for _ in range(30):
        try:
            connection = pymysql.connect(host="127.0.0.1", port=port, user="root", password="", autocommit=True)
            break
        except pymysql.err.OperationalError:
            time.sleep(1)
    if connection is None:
        raise SystemExit("Workspace MySQL did not become available; check .runtime/mysql-local/server.log")
    with connection:
        with connection.cursor() as cursor:
            cursor.execute("SELECT @@datadir")
            data_dir = Path(cursor.fetchone()[0]).resolve()
            expected = (ROOT / ".runtime/mysql-local/data").resolve()
            if data_dir != expected:
                raise SystemExit("Refusing to configure a MySQL instance outside the expected workspace data directory")
            cursor.execute("CREATE DATABASE IF NOT EXISTS jobagent CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
            cursor.execute(
                "CREATE DATABASE IF NOT EXISTS jobagent_test CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            )
            cursor.execute(
                "CREATE USER IF NOT EXISTS 'jobagent'@'localhost' IDENTIFIED BY %s", (env["MYSQL_PASSWORD"],)
            )
            cursor.execute("GRANT ALL ON jobagent.* TO 'jobagent'@'localhost'")
            cursor.execute("GRANT ALL ON jobagent_test.* TO 'jobagent'@'localhost'")
            cursor.execute("ALTER USER 'root'@'localhost' IDENTIFIED BY %s", (env["MYSQL_ROOT_PASSWORD"],))
    url = f"mysql+pymysql://jobagent:{env['MYSQL_PASSWORD']}@127.0.0.1:{port}/jobagent?charset=utf8mb4"
    set_key(str(ROOT / ".env"), "DATABASE_URL", url, quote_mode="never")
    print("Workspace MySQL configured; root password secured. Credentials not printed.")
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=ROOT, check=True)
    subprocess.run([sys.executable, "-m", "alembic", "check"], cwd=ROOT, check=True)


if __name__ == "__main__":
    configure()
