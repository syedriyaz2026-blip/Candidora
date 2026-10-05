"""Verify a database backup artifact against its checksum manifest."""

import argparse
import hashlib
import json
from pathlib import Path


def checksum(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify a database backup checksum")
    parser.add_argument("backup", type=Path)
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    expected = json.loads(args.manifest.read_text(encoding="utf-8"))
    actual = {"bytes": args.backup.stat().st_size, "sha256": checksum(args.backup)} if args.backup.is_file() else None
    result = {
        "ok": actual == {"bytes": expected.get("bytes"), "sha256": expected.get("sha256")},
        "expected": expected,
        "actual": actual,
    }
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ok"] else 1)


if __name__ == "__main__":
    main()
