"""Compare object storage with database references and optionally backfill manifests."""

import argparse
import json
from pathlib import Path

from sqlalchemy import select

from backend import models as m
from backend import storage, storage_manifest
from backend.config import settings
from backend.db import SessionLocal


def local_keys(root: Path) -> set[str]:
    if not root.is_dir():
        return set()
    return {item.name for item in root.iterdir() if item.is_file()}


def s3_keys() -> set[str]:
    client = storage._client()
    keys: set[str] = set()
    response = client.list_objects_v2(Bucket=settings().s3_bucket)
    while True:
        keys.update(item["Key"] for item in response.get("Contents", []))
        if not response.get("IsTruncated"):
            return keys
        response = client.list_objects_v2(
            Bucket=settings().s3_bucket,
            ContinuationToken=response["NextContinuationToken"],
        )


def report(db, objects: set[str]) -> dict[str, list[str]]:
    referenced = set(db.scalars(select(m.Resume.storage_key)).all())
    referenced.update(
        db.scalars(select(m.StorageCleanup.storage_key).where(m.StorageCleanup.status != "COMPLETED")).all()
    )
    return {
        "missing": sorted(referenced - objects),
        "orphaned": sorted(objects - referenced),
        "referenced": sorted(referenced),
        "objects": sorted(objects),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Reconcile database storage references with object storage")
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON")
    parser.add_argument("--apply", action="store_true", help="Backfill manifests for referenced, readable objects")
    parser.add_argument("--limit", type=int, default=500, help="Maximum detail rows returned per category")
    args = parser.parse_args()
    with SessionLocal() as db:
        if args.apply:
            result = storage_manifest.reconcile(db, apply=True, limit=args.limit)
        else:
            result = storage_manifest.reconcile(db, apply=False, limit=args.limit)
    print(json.dumps(result, indent=2 if args.json else None))
    raise SystemExit(0)


if __name__ == "__main__":
    main()
