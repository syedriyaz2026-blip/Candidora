"""Local, organization-scoped vendor audit register and review workflow."""

import copy
from datetime import datetime
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException

from backend import models as m
from backend.db import get_db
from backend.hr_access import organization_id_for
from backend.security import audit, require_permission

router = APIRouter(prefix="/api/vendor-audits", tags=["Vendor audit"])


def _state(db, user):
    org = db.get(m.Organization, organization_id_for(user))
    if not org:
        raise HTTPException(404, "Organization not found")
    metadata = dict(org.org_metadata or {})
    return org, metadata, copy.deepcopy(metadata.get("vendor_audit") or {"vendors": [], "schedules": []})


def _vendor(state, vendor_id):
    return next((row for row in state.get("vendors", []) if row.get("id") == vendor_id), None)


@router.get("/vendors")
def list_vendors(user=Depends(require_permission("employees.read")), db=Depends(get_db)):
    _, _, state = _state(db, user)
    return {"items": state.get("vendors", []), "total": len(state.get("vendors", [])), "local_only": True}


@router.post("/vendors", status_code=201)
def create_vendor(data: dict, user=Depends(require_permission("employees.manage")), db=Depends(get_db)):
    org, metadata, state = _state(db, user)
    name = str(data.get("name") or data.get("vendor_name") or "").strip()
    if not name:
        raise HTTPException(422, "Vendor name is required")
    row = {"id": str(uuid4()), "name": name, "code": str(data.get("code") or "").strip(),
           "status": "DRAFT", "contact": data.get("contact") or {}, "documents": [], "activities": [],
           "comments": [], "compliance": data.get("compliance") or {}, "created_at": datetime.utcnow().isoformat()}
    state.setdefault("vendors", []).append(row)
    org.org_metadata = {**metadata, "vendor_audit": state}
    audit(db, user.id, "vendor_audit.vendor.created", row["id"], name=name)
    db.commit()
    return row


@router.put("/vendors/{vendor_id}")
def update_vendor(vendor_id: str, data: dict, user=Depends(require_permission("employees.manage")), db=Depends(get_db)):
    org, metadata, state = _state(db, user)
    row = _vendor(state, vendor_id)
    if not row:
        raise HTTPException(404, "Vendor not found")
    for field in ("name", "code", "status", "contact", "compliance"):
        if field in data:
            row[field] = data[field]
    row["updated_at"] = datetime.utcnow().isoformat()
    org.org_metadata = {**metadata, "vendor_audit": state}
    audit(db, user.id, "vendor_audit.vendor.updated", vendor_id)
    db.commit()
    return row


@router.get("/dashboard")
def vendor_dashboard(user=Depends(require_permission("employees.read")), db=Depends(get_db)):
    _, _, state = _state(db, user)
    vendors = state.get("vendors", [])
    return {"vendors": len(vendors), "draft": sum(v.get("status") == "DRAFT" for v in vendors),
            "in_review": sum(v.get("status") == "IN_REVIEW" for v in vendors),
            "finalized": sum(v.get("status") == "FINALIZED" for v in vendors),
            "pending_activities": sum(sum(a.get("status") == "PENDING" for a in v.get("activities", [])) for v in vendors),
            "local_only": True}


@router.post("/vendors/{vendor_id}/documents", status_code=201)
def add_vendor_document(vendor_id: str, data: dict, user=Depends(require_permission("employees.manage")), db=Depends(get_db)):
    org, metadata, state = _state(db, user)
    row = _vendor(state, vendor_id)
    if not row:
        raise HTTPException(404, "Vendor not found")
    document = {"id": str(uuid4()), "name": str(data.get("name") or data.get("file_name") or "document"),
                "document_type": str(data.get("document_type") or "GENERAL"), "status": "PENDING",
                "content_base64": data.get("content_base64"), "created_at": datetime.utcnow().isoformat()}
    row.setdefault("documents", []).append(document)
    org.org_metadata = {**metadata, "vendor_audit": state}
    audit(db, user.id, "vendor_audit.document.uploaded", document["id"], vendor_id=vendor_id)
    db.commit()
    return {k: v for k, v in document.items() if k != "content_base64"}


@router.post("/vendors/{vendor_id}/documents/bulk", status_code=201)
def add_vendor_documents_bulk(vendor_id: str, data: dict, user=Depends(require_permission("employees.manage")), db=Depends(get_db)):
    files = data.get("documents") or []
    created = [add_vendor_document(vendor_id, item, user, db) for item in files]
    return {"items": created, "count": len(created), "local_only": True}


@router.delete("/vendors/{vendor_id}/documents/{document_id}")
def delete_vendor_document(vendor_id: str, document_id: str, user=Depends(require_permission("employees.manage")), db=Depends(get_db)):
    org, metadata, state = _state(db, user)
    row = _vendor(state, vendor_id)
    if not row:
        raise HTTPException(404, "Vendor not found")
    before = len(row.get("documents", []))
    row["documents"] = [item for item in row.get("documents", []) if item.get("id") != document_id]
    if len(row["documents"]) == before:
        raise HTTPException(404, "Vendor document not found")
    org.org_metadata = {**metadata, "vendor_audit": state}
    audit(db, user.id, "vendor_audit.document.deleted", document_id, vendor_id=vendor_id)
    db.commit()
    return {"id": document_id, "deleted": True, "local_only": True}


@router.get("/vendors/{vendor_id}/activities")
def vendor_activities(vendor_id: str, user=Depends(require_permission("employees.read")), db=Depends(get_db)):
    _, _, state = _state(db, user)
    row = _vendor(state, vendor_id)
    if not row:
        raise HTTPException(404, "Vendor not found")
    return {"items": row.get("activities", []), "pending": sum(item.get("status") == "PENDING" for item in row.get("activities", [])), "local_only": True}


@router.post("/vendors/{vendor_id}/activities", status_code=201)
def create_vendor_activity(vendor_id: str, data: dict, user=Depends(require_permission("employees.manage")), db=Depends(get_db)):
    org, metadata, state = _state(db, user)
    row = _vendor(state, vendor_id)
    if not row:
        raise HTTPException(404, "Vendor not found")
    activity = {"id": str(uuid4()), "name": str(data.get("name") or data.get("activity") or "Audit activity"), "status": "PENDING", "due_date": data.get("due_date"), "details": data.get("details") or {}, "created_at": datetime.utcnow().isoformat()}
    row.setdefault("activities", []).append(activity)
    org.org_metadata = {**metadata, "vendor_audit": state}
    audit(db, user.id, "vendor_audit.activity.created", activity["id"], vendor_id=vendor_id)
    db.commit()
    return activity


@router.post("/vendors/{vendor_id}/activities/{activity_id}/decision")
def decide_vendor_activity(vendor_id: str, activity_id: str, data: dict, user=Depends(require_permission("employees.manage")), db=Depends(get_db)):
    org, metadata, state = _state(db, user)
    row = _vendor(state, vendor_id)
    activity = next((item for item in (row or {}).get("activities", []) if item.get("id") == activity_id), None)
    if not activity:
        raise HTTPException(404, "Vendor activity not found")
    decision = str(data.get("decision") or "").upper()
    if decision not in {"COMPLETED", "REJECTED", "PENDING"}:
        raise HTTPException(422, "Unsupported activity decision")
    activity.update(status=decision, note=str(data.get("note") or ""), decided_by=user.id, decided_at=datetime.utcnow().isoformat())
    org.org_metadata = {**metadata, "vendor_audit": state}
    audit(db, user.id, "vendor_audit.activity.decided", activity_id, decision=decision)
    db.commit()
    return activity


@router.get("/summary")
def vendor_summary(user=Depends(require_permission("employees.read")), db=Depends(get_db)):
    _, _, state = _state(db, user)
    vendors = state.get("vendors", [])
    return {"items": [{"vendor_id": row["id"], "vendor": row["name"], "status": row.get("status"), "activities": len(row.get("activities", [])), "documents": len(row.get("documents", [])), "comments": len(row.get("comments", []))} for row in vendors], "local_only": True}


@router.get("/reports/export")
def export_vendor_report(user=Depends(require_permission("employees.read")), db=Depends(get_db)):
    result = vendor_summary(user, db)
    result["report_type"] = "CONSOLIDATED_VENDOR_AUDIT"
    return result


@router.post("/vendors/{vendor_id}/comments", status_code=201)
def add_vendor_comment(vendor_id: str, data: dict, user=Depends(require_permission("employees.manage")), db=Depends(get_db)):
    org, metadata, state = _state(db, user)
    row = _vendor(state, vendor_id)
    if not row:
        raise HTTPException(404, "Vendor not found")
    comment = {"id": str(uuid4()), "text": str(data.get("text") or data.get("comment") or "").strip(), "author_id": user.id, "created_at": datetime.utcnow().isoformat()}
    if not comment["text"]:
        raise HTTPException(422, "Comment text is required")
    row.setdefault("comments", []).append(comment)
    org.org_metadata = {**metadata, "vendor_audit": state}
    audit(db, user.id, "vendor_audit.comment.added", vendor_id)
    db.commit()
    return comment


@router.post("/vendors/{vendor_id}/review")
def review_vendor(vendor_id: str, data: dict, user=Depends(require_permission("employees.manage")), db=Depends(get_db)):
    org, metadata, state = _state(db, user)
    row = _vendor(state, vendor_id)
    if not row:
        raise HTTPException(404, "Vendor not found")
    decision = str(data.get("decision") or "").upper()
    if decision not in {"APPROVED", "REJECTED", "RETURNED"}:
        raise HTTPException(422, "Decision must be APPROVED, REJECTED, or RETURNED")
    row["review"] = {"decision": decision, "note": str(data.get("note") or ""), "reviewed_by": user.id, "reviewed_at": datetime.utcnow().isoformat()}
    row["status"] = "IN_REVIEW" if decision == "RETURNED" else decision
    org.org_metadata = {**metadata, "vendor_audit": state}
    audit(db, user.id, "vendor_audit.vendor.reviewed", vendor_id, decision=decision)
    db.commit()
    return row


@router.post("/vendors/{vendor_id}/finalize")
def finalize_vendor(vendor_id: str, data: dict | None = None, user=Depends(require_permission("employees.manage")), db=Depends(get_db)):
    org, metadata, state = _state(db, user)
    row = _vendor(state, vendor_id)
    if not row:
        raise HTTPException(404, "Vendor not found")
    if row.get("status") != "APPROVED":
        raise HTTPException(409, "Vendor must be approved before finalization")
    row["status"] = "FINALIZED"
    row["finalized_at"] = datetime.utcnow().isoformat()
    row["finalized_by"] = user.id
    org.org_metadata = {**metadata, "vendor_audit": state}
    audit(db, user.id, "vendor_audit.vendor.finalized", vendor_id)
    db.commit()
    return row


@router.post("/schedules", status_code=201)
def schedule_audit(data: dict, user=Depends(require_permission("employees.manage")), db=Depends(get_db)):
    org, metadata, state = _state(db, user)
    schedule = {"id": str(uuid4()), "vendor_id": data.get("vendor_id"), "scheduled_for": data.get("scheduled_for"), "scope": data.get("scope") or {}, "status": "SCHEDULED", "created_by": user.id}
    if schedule["vendor_id"] and not _vendor(state, schedule["vendor_id"]):
        raise HTTPException(404, "Vendor not found")
    state.setdefault("schedules", []).append(schedule)
    org.org_metadata = {**metadata, "vendor_audit": state}
    audit(db, user.id, "vendor_audit.schedule.created", schedule["id"])
    db.commit()
    return schedule


@router.get("/compliance/{vendor_id}")
def get_compliance(vendor_id: str, user=Depends(require_permission("employees.read")), db=Depends(get_db)):
    _, _, state = _state(db, user)
    row = _vendor(state, vendor_id)
    if not row:
        raise HTTPException(404, "Vendor not found")
    return {"vendor_id": vendor_id, "compliance": row.get("compliance") or {}, "local_only": True}


@router.put("/compliance/{vendor_id}")
def save_compliance(vendor_id: str, data: dict, user=Depends(require_permission("employees.manage")), db=Depends(get_db)):
    org, metadata, state = _state(db, user)
    row = _vendor(state, vendor_id)
    if not row:
        raise HTTPException(404, "Vendor not found")
    row["compliance"] = {**(row.get("compliance") or {}), **data}
    org.org_metadata = {**metadata, "vendor_audit": state}
    audit(db, user.id, "vendor_audit.compliance.saved", vendor_id)
    db.commit()
    return {"vendor_id": vendor_id, "compliance": row["compliance"], "local_only": True}
