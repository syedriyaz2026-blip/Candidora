"""Seed the directive-backed service marketplace into the configured database."""

from backend.db import SessionLocal
from backend.service_catalogue import seed_service_catalogue

if __name__ == "__main__":
    with SessionLocal() as db:
        result = seed_service_catalogue(db)
        db.commit()
    print(result)
