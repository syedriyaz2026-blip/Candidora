"""Seed the persisted universal role and subject catalogue.

Run after migrations in the target environment. The operation is idempotent
and does not delete or overwrite existing records.
"""

from backend.db import SessionLocal
from backend.universal_taxonomy import coverage_report, seed_universal_catalog


def main():
    with SessionLocal() as db:
        counts = seed_universal_catalog(db)
        db.commit()
        print({"seeded": counts, "coverage": coverage_report(db)})


if __name__ == "__main__":
    main()
