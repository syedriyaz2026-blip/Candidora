"""Durable object ownership and byte-accounting helpers."""

import hashlib

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend import models as m


def register(
    db: Session,
    storage_key: str,
    content: bytes,
    *,
    user_id: str | None = None,
    organization_id: str | None = None,
    agency_id: str | None = None,
    owner_type: str = "USER",
    owner_id: str | None = None,
    source_type: str = "UNKNOWN",
    source_id: str | None = None,
    document_category: str = "uncategorized",
    retention_category: str = "documents",
) -> m.StorageManifest:
    """Create or refresh the manifest row for an object in the same transaction."""
    row = db.scalar(select(m.StorageManifest).where(m.StorageManifest.storage_key == storage_key))
    values = {
        "user_id": user_id,
        "organization_id": organization_id,
        "agency_id": agency_id,
        "owner_type": owner_type,
        "owner_id": owner_id,
        "source_type": source_type,
        "source_id": source_id,
        "document_category": document_category,
        "retention_category": retention_category,
        "byte_size": len(content),
        "content_sha256": hashlib.sha256(content).hexdigest(),
        "status": "ACTIVE",
        "deleted_at": None,
    }
    if row:
        for key, value in values.items():
            setattr(row, key, value)
        return row
    row = m.StorageManifest(storage_key=storage_key, **values)
    db.add(row)
    return row


def mark_deleted(db: Session, storage_key: str) -> None:
    """Retain the manifest as deletion evidence after the object is removed."""
    rows = db.scalars(select(m.StorageManifest).where(m.StorageManifest.storage_key == storage_key)).all()
    for row in rows:
        row.status = "DELETED"
        row.deleted_at = m.utcnow()


def usage(db: Session, organization_ids: set[str] | None = None) -> dict:
    query = select(
        m.StorageManifest.organization_id,
        m.StorageManifest.user_id,
        m.StorageManifest.document_category,
        func.count().label("objects"),
        func.coalesce(func.sum(m.StorageManifest.byte_size), 0).label("bytes"),
    ).where(m.StorageManifest.status == "ACTIVE")
    if organization_ids is not None:
        query = query.where(m.StorageManifest.organization_id.in_(organization_ids))
    rows = db.execute(
        query.group_by(
            m.StorageManifest.organization_id,
            m.StorageManifest.user_id,
            m.StorageManifest.document_category,
        )
    ).all()
    return {
        "objects": sum(row.objects for row in rows),
        "bytes": sum(row.bytes for row in rows),
        "by_category": [
            {
                "organization_id": row.organization_id,
                "user_id": row.user_id,
                "category": row.document_category,
                "objects": row.objects,
                "bytes": row.bytes,
            }
            for row in rows
        ],
    }
