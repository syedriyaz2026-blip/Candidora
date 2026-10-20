"""Verify encrypted storage files against a previously generated manifest."""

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


def main():
    parser = argparse.ArgumentParser(description="Verify storage objects without modifying them")
    parser.add_argument("storage_path", type=Path)
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    root = args.storage_path.resolve()
    expected = json.loads(args.manifest.read_text(encoding="utf-8"))
    actual = {path.relative_to(root).as_posix(): path for path in root.rglob("*") if path.is_file()}
    expected_objects = {item["key"]: item for item in expected.get("objects", [])}
    missing = sorted(set(expected_objects) - set(actual))
    unexpected = sorted(set(actual) - set(expected_objects))
    changed = sorted(
        key
        for key, item in expected_objects.items()
        if key in actual and (actual[key].stat().st_size != item["bytes"] or checksum(actual[key]) != item["sha256"])
    )
    result = {
        "ok": not missing and not changed,
        "expected": len(expected_objects),
        "actual": len(actual),
        "missing": missing,
        "changed": changed,
        "unexpected": unexpected,
    }
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ok"] else 1)


if __name__ == "__main__":
    main()
