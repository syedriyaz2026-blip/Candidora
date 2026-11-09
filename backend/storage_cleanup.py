from datetime import timedelta

from sqlalchemy import select, update

from backend import models as m
from backend import storage
from backend.storage_manifest import mark_deleted


def enqueue(db, storage_key: str, reason: str) -> m.StorageCleanup:
    row = db.scalar(select(m.StorageCleanup).where(m.StorageCleanup.storage_key == storage_key))
    if row:
        if row.status in {"FAILED", "DEAD"}:
            row.status, row.error, row.available_at = "PENDING", None, m.utcnow()
        return row
    row = m.StorageCleanup(storage_key=storage_key, reason=reason)
    db.add(row)
    return row


def process(db, cleanup_id: str) -> bool:
    row = db.get(m.StorageCleanup, cleanup_id)
    if not row or row.status == "COMPLETED":
        return True
    claimed = db.execute(
        update(m.StorageCleanup)
        .where(m.StorageCleanup.id == cleanup_id, m.StorageCleanup.status.in_(["PENDING", "RETRY"]))
        .values(
            status="RUNNING", attempts=m.StorageCleanup.attempts + 1, lease_until=m.utcnow() + timedelta(minutes=30)
        )
    )
    db.commit()
    if not claimed.rowcount:
        return False
    try:
        storage.remove(row.storage_key)
        if storage.exists(row.storage_key):
            raise OSError("storage object remains after deletion")
        mark_deleted(db, row.storage_key)
        db.execute(
            update(m.StorageCleanup)
            .where(m.StorageCleanup.id == cleanup_id, m.StorageCleanup.status == "RUNNING")
            .values(status="COMPLETED", error=None, lease_until=None)
        )
        db.commit()
        return True
    except Exception as exc:
        db.rollback()
        row = db.get(m.StorageCleanup, cleanup_id)
        if not row:
            return False
        row.error = type(exc).__name__
        row.status = "RETRY" if row.attempts < row.max_attempts else "DEAD"
        row.available_at = m.utcnow() + timedelta(seconds=min(3600, 30 * 2**row.attempts))
        row.lease_until = None
        db.commit()
        return False
