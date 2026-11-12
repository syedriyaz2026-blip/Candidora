"""Create a portable database backup artifact without modifying the source database.

SQLite databases are copied with SQLite's online backup API. MySQL databases are
exported with ``mysqldump``. The output is accompanied by a SHA-256 manifest so
an operator can verify the artifact before attempting an isolated restore.
"""

import argparse
import hashlib
import json
import os
import sqlite3
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote, urlparse


def checksum(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sqlite_backup(source: Path, destination: Path) -> None:
    source_db = sqlite3.connect(f"file:{source.resolve()}?mode=ro", uri=True)
    target_db = sqlite3.connect(destination)
    try:
        source_db.backup(target_db)
    finally:
        target_db.close()
        source_db.close()


def mysql_backup(database_url: str, destination: Path, dump_command: str) -> None:
    parsed = urlparse(database_url)
    if parsed.scheme not in {"mysql", "mysql+pymysql"} or not parsed.hostname or not parsed.path:
        raise SystemExit("DATABASE_URL must be mysql+pymysql://... for a MySQL backup")
    command = [dump_command, "--single-transaction", "--routines", "--triggers", "--hex-blob"]
    if parsed.port:
        command += ["--port", str(parsed.port)]
    command += ["--host", parsed.hostname]
    if parsed.username:
        command += ["--user", unquote(parsed.username)]
    command += [unquote(parsed.path.lstrip("/"))]
    environment = os.environ.copy()
    if parsed.password:
        environment["MYSQL_PWD"] = unquote(parsed.password)
    created = False
    try:
        with destination.open("xb") as output:
            created = True
            result = subprocess.run(command, stdout=output, stderr=subprocess.PIPE, env=environment, timeout=300)
    except FileExistsError as exc:
        raise SystemExit(f"Refusing to overwrite existing backup: {destination}") from exc
    except (OSError, subprocess.TimeoutExpired) as exc:
        # A failed launch or interrupted dump is not a usable backup. Remove
        # only this invocation's incomplete artifact after its handle closes.
        if created:
            destination.unlink(missing_ok=True)
        if isinstance(exc, subprocess.TimeoutExpired):
            raise SystemExit("mysqldump timed out; incomplete backup removed") from exc
        raise SystemExit(f"Backup command could not run: {dump_command}") from exc
    if result.returncode:
        destination.unlink(missing_ok=True)
        raise SystemExit(
            f"mysqldump failed with exit code {result.returncode}: {result.stderr.decode(errors='replace')[:500]}"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Create and checksum a database backup artifact")
    parser.add_argument("database_url", help="SQLAlchemy URL; credentials are never written to the manifest")
    parser.add_argument("output", type=Path, help="Backup file to create")
    parser.add_argument("--dump-command", default="mysqldump", help="MySQL dump executable")
    args = parser.parse_args()
    args.output = args.output.resolve()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.output.exists():
        raise SystemExit(f"Refusing to overwrite existing backup: {args.output}")
    parsed = urlparse(args.database_url)
    if parsed.scheme == "sqlite":
        source = Path(parsed.path[1:] if not parsed.netloc and parsed.path.startswith("/") else parsed.path)
        if not source.is_absolute():
            source = Path.cwd() / source
        if not source.is_file():
            raise SystemExit(f"SQLite database does not exist: {source.resolve()}")
        sqlite_backup(source, args.output)
        kind = "sqlite-online-backup"
    elif parsed.scheme in {"mysql", "mysql+pymysql"}:
        mysql_backup(args.database_url, args.output, args.dump_command)
        kind = "mysql-logical-dump"
    else:
        raise SystemExit("Only sqlite:// and mysql+pymysql:// database URLs are supported")
    manifest = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "kind": kind,
        "bytes": args.output.stat().st_size,
        "sha256": checksum(args.output),
    }
    manifest_path = args.output.with_suffix(args.output.suffix + ".manifest.json")
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "backup": str(args.output),
                "manifest": str(manifest_path),
                "bytes": manifest["bytes"],
                "sha256": manifest["sha256"],
            }
        )
    )


if __name__ == "__main__":
    main()
