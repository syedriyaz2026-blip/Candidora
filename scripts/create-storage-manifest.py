"""Create a checksum manifest for encrypted storage objects.

The command reads file metadata and ciphertext only. It never decrypts, copies,
deletes, or uploads objects; operators can use the manifest to verify an
approved backup artifact and an isolated restore.
"""

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


def checksum(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main():
    parser = argparse.ArgumentParser(description="Manifest encrypted storage objects without decrypting them")
    parser.add_argument("storage_path", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    root = args.storage_path.resolve()
    if not root.is_dir():
        raise SystemExit(f"Storage path is not a directory: {root}")
    files = []
    for path in sorted(item for item in root.rglob("*") if item.is_file()):
        files.append({"key": path.relative_to(root).as_posix(), "bytes": path.stat().st_size, "sha256": checksum(path)})
    manifest = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "storage_path": str(root),
        "object_count": len(files),
        "objects": files,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"object_count": len(files), "output": str(args.output.resolve())}))


if __name__ == "__main__":
    main()
