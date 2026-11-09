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


def _reference(
    storage_key: str | None,
    *,
    source_type: str,
    source_id: str,
    document_category: str,
    retention_category: str,
    user_id: str | None = None,
    organization_id: str | None = None,
    agency_id: str | None = None,
    owner_type: str = "USER",
    owner_id: str | None = None,
    pending_cleanup: bool = False,
) -> dict[str, object] | None:
    if not storage_key:
        return None
    return {
        "key": storage_key,
        "source_type": source_type,
        "source_id": source_id,
        "document_category": document_category,
        "retention_category": retention_category,
        "user_id": user_id,
        "organization_id": organization_id,
        "agency_id": agency_id,
        "owner_type": owner_type,
        "owner_id": owner_id,
        "pending_cleanup": pending_cleanup,
    }


def _database_references(db: Session) -> list[dict[str, object]]:
    """Collect authoritative database references without guessing ownership."""
    references: list[dict[str, object]] = []

    for row in db.scalars(select(m.Resume)).all():
        item = _reference(
            row.storage_key,
            source_type="RESUME",
            source_id=row.id,
            document_category="resumes",
            retention_category="resumes",
            user_id=row.user_id,
            owner_id=row.user_id,
        )
        if item:
            references.append(item)
    for row in db.scalars(select(m.EmployeeDocument)).all():
        item = _reference(
            row.storage_key,
            source_type="EMPLOYEE_DOCUMENT",
            source_id=row.id,
            document_category="employee_documents",
            retention_category="employee_documents",
            organization_id=row.organization_id,
            owner_type="EMPLOYEE",
            owner_id=row.employee_id,
        )
        if item:
            references.append(item)
    for row in db.scalars(select(m.CandidateDocument)).all():
        item = _reference(
            row.storage_key,
            source_type="CANDIDATE_DOCUMENT",
            source_id=row.id,
            document_category="candidate_documents",
            retention_category="candidate_documents",
            user_id=row.candidate_user_id,
            owner_id=row.candidate_user_id,
        )
        if item:
            references.append(item)
    for row in db.scalars(select(m.ClientContract)).all():
        item = _reference(
            row.storage_key,
            source_type="CLIENT_CONTRACT",
            source_id=row.id,
            document_category="contracts",
            retention_category="contracts",
            organization_id=row.client_organization_id,
            agency_id=row.agency_id,
            owner_type="ORGANIZATION",
            owner_id=row.client_organization_id,
        )
        if item:
            references.append(item)
    for row in db.scalars(select(m.LegalHold)).all():
        item = _reference(
            row.storage_key,
            source_type="LEGAL_HOLD",
            source_id=row.id,
            document_category="legal_holds",
            retention_category="legal_holds",
            owner_type="LEGAL_HOLD",
            owner_id=row.id,
        )
        if item:
            references.append(item)
    for row in db.scalars(select(m.DataProcessingAgreement)).all():
        item = _reference(
            row.storage_key,
            source_type="DATA_PROCESSING_AGREEMENT",
            source_id=row.id,
            document_category="privacy",
            retention_category="privacy",
            organization_id=row.organization_id,
            owner_type="ORGANIZATION",
            owner_id=row.organization_id,
        )
        if item:
            references.append(item)
    for row in db.scalars(select(m.Invoice)).all():
        user_id = row.subscriber_id if row.subscriber_type == "user" else None
        organization_id = row.subscriber_id if row.subscriber_type == "organization" else None
        agency_id = row.subscriber_id if row.subscriber_type == "agency" else None
        item = _reference(
            row.pdf_storage_key,
            source_type="INVOICE",
            source_id=row.id,
            document_category="invoices",
            retention_category="billing",
            user_id=user_id,
            organization_id=organization_id,
            agency_id=agency_id,
            owner_type=row.subscriber_type.upper(),
            owner_id=row.subscriber_id,
        )
        if item:
            references.append(item)
    for row in db.scalars(select(m.TenantBranding)).all():
        for field, category in (("logo_storage_key", "branding"), ("favicon_storage_key", "branding")):
            item = _reference(
                getattr(row, field),
                source_type="TENANT_BRANDING",
                source_id=row.id,
                document_category=category,
                retention_category="branding",
                organization_id=row.organization_id,
                owner_type="ORGANIZATION",
                owner_id=row.organization_id,
            )
            if item:
                references.append(item)
    for row in db.scalars(select(m.StorageCleanup).where(m.StorageCleanup.status != "COMPLETED")).all():
        item = _reference(
            row.storage_key,
            source_type="STORAGE_CLEANUP",
            source_id=row.id,
            document_category="cleanup_pending",
            retention_category="cleanup_pending",
            owner_type="CLEANUP",
            owner_id=row.id,
            pending_cleanup=True,
        )
        if item:
            references.append(item)
    return references


def reconcile(db: Session, *, apply: bool = False, limit: int = 500) -> dict[str, object]:
    """Compare storage to authoritative references and optionally backfill manifests.

    ``apply`` only creates or refreshes manifests for objects that have a
    current database reference and can be decrypted.  Unknown, unreadable,
    deleted, and pending-cleanup objects are reported for human review and are
    never deleted or assigned automatically.
    """
    from backend import storage

    if limit < 1 or limit > 5000:
        raise ValueError("limit must be between 1 and 5000")
    objects = {str(item["key"]): item for item in storage.list_objects() if item.get("key")}
    references = _database_references(db)
    references_by_key: dict[str, dict[str, object]] = {}
    for item in references:
        references_by_key.setdefault(str(item["key"]), item)
    manifests = {row.storage_key: row for row in db.scalars(select(m.StorageManifest)).all()}
    active_manifest_keys = {key for key, row in manifests.items() if row.status == "ACTIVE"}
    deleted_manifest_keys = set(manifests) - active_manifest_keys
    object_keys = set(objects)
    referenced_keys = set(references_by_key)
    pending_keys = {str(item["key"]) for item in references if item.get("pending_cleanup")}
    missing_keys = sorted((referenced_keys | active_manifest_keys) - object_keys)
    unmanifested_keys = sorted(
        key for key in object_keys & referenced_keys if key not in manifests and key not in pending_keys
    )
    unreadable: list[dict[str, object]] = []
    registered: list[dict[str, object]] = []
    if apply:
        for key in unmanifested_keys:
            reference = references_by_key[key]
            try:
                content = storage.get(key)
            except Exception as error:  # noqa: BLE001 - report provider/decryption failures per object
                unreadable.append({"key": key, "error": str(error)[:300]})
                continue
            register(
                db,
                key,
                content,
                user_id=reference.get("user_id"),
                organization_id=reference.get("organization_id"),
                agency_id=reference.get("agency_id"),
                owner_type=str(reference.get("owner_type") or "USER"),
                owner_id=reference.get("owner_id"),
                source_type=str(reference["source_type"]),
                source_id=str(reference["source_id"]),
                document_category=str(reference["document_category"]),
                retention_category=str(reference["retention_category"]),
            )
            registered.append({"key": key, "source_type": reference["source_type"]})
        if registered:
            db.commit()

    orphaned = sorted(object_keys - referenced_keys - set(manifests) - pending_keys)
    result = {
        "dry_run": not apply,
        "objects_scanned": len(objects),
        "references_scanned": len(references),
        "manifest_rows": len(manifests),
        "missing": missing_keys[:limit],
        "unmanifested": unmanifested_keys[:limit],
        "registered": registered[:limit],
        "unreadable": unreadable[:limit],
        "orphaned": orphaned[:limit],
        "pending_cleanup": sorted(object_keys & pending_keys)[:limit],
        "deleted_manifest_objects": sorted(object_keys & deleted_manifest_keys)[:limit],
        "unreferenced_manifests": sorted(set(manifests) - referenced_keys)[:limit],
    }
    result["counts"] = {
        key: len(value) if isinstance(value, list) else value
        for key, value in result.items()
        if isinstance(value, list)
    }
    return result
