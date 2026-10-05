import json
import sqlite3
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run_script(name: str, *args: str):
    return subprocess.run(
        [sys.executable, str(ROOT / "scripts" / name), *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )


def test_sqlite_backup_manifest_and_tamper_detection(tmp_path):
    source = tmp_path / "source.db"
    backup = tmp_path / "backup.db"
    with sqlite3.connect(source) as connection:
        connection.execute("CREATE TABLE records (value TEXT NOT NULL)")
        connection.execute("INSERT INTO records VALUES ('safe')")

    created = run_script("create-database-backup.py", f"sqlite:///{source}", str(backup))
    assert created.returncode == 0, created.stderr
    manifest = backup.with_suffix(".db.manifest.json")
    assert manifest.is_file()
    assert json.loads(created.stdout)["sha256"]

    verified = run_script("verify-database-backup.py", str(backup), str(manifest))
    assert verified.returncode == 0, verified.stdout
    with backup.open("ab") as stream:
        stream.write(b"tampered")
    rejected = run_script("verify-database-backup.py", str(backup), str(manifest))
    assert rejected.returncode == 1
    assert json.loads(rejected.stdout)["ok"] is False
