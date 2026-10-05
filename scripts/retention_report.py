"""Produce a read-only retention eligibility report."""

import argparse
import json

from backend.db import SessionLocal
from backend.retention import report


def main() -> None:
    parser = argparse.ArgumentParser(description="Report retention candidates without deleting data")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    with SessionLocal() as db:
        result = report(db)
    print(json.dumps(result, indent=2 if args.json else None))


if __name__ == "__main__":
    main()
