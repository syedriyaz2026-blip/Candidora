import importlib.util
import json
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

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


def _backup_module():
    spec = importlib.util.spec_from_file_location("backup_script", ROOT / "scripts/create-database-backup.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_mysql_missing_executable_does_not_leave_a_backup(tmp_path):
    backup = tmp_path / "missing-command.sql"
    result = run_script(
        "create-database-backup.py",
        "mysql+pymysql://backup@127.0.0.1/example",
        str(backup),
        "--dump-command",
        str(tmp_path / "absent-mysqldump.exe"),
    )
    assert result.returncode != 0
    assert not backup.exists()
    assert not backup.with_suffix(".sql.manifest.json").exists()


def test_mysql_timeout_removes_partial_dump(tmp_path, monkeypatch):
    module = _backup_module()
    backup = tmp_path / "partial.sql"

    def interrupted(command, **kwargs):
        kwargs["stdout"].write(b"partial SQL")
        raise subprocess.TimeoutExpired(command, 300)

    monkeypatch.setattr(module.subprocess, "run", interrupted)
    with pytest.raises(SystemExit, match="timed out"):
        module.mysql_backup("mysql+pymysql://backup@127.0.0.1/example", backup, "mysqldump")
    assert not backup.exists()


def test_mysql_backup_never_overwrites_existing_artifact(tmp_path):
    backup = tmp_path / "existing.sql"
    backup.write_bytes(b"verified previous backup")
    with pytest.raises(SystemExit, match="Refusing to overwrite"):
        _backup_module().mysql_backup("mysql+pymysql://backup@127.0.0.1/example", backup, "mysqldump")
    assert backup.read_bytes() == b"verified previous backup"
