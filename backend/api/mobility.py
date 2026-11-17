"""International recruitment mobility cases with explicit filing boundaries."""

from datetime import timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select

from backend import models as m
from backend import schemas as s
from backend.db import get_db
from backend.hr_access import organization_id_for
from backend.security import audit, public, require_organization_permission

router = APIRouter(prefix="/api/mobility", tags=["International recruitment"])


def _utc(value):
    return value.astimezone(timezone.utc).replace(tzinfo=None) if value else None


@router.get("/cases")
def cases(user=Depends(require_organization_permission("employees.read")), db=Depends(get_db)):
    organization_id = organization_id_for(user)
    rows = db.scalars(select(m.InternationalMobilityCase).where(m.InternationalMobilityCase.organization_id == organization_id).order_by(m.InternationalMobilityCase.updated_at.desc())).all()
    return {"items": [public(row) for row in rows], "total": len(rows), "bounded": True, "filing_verified": all(row.filing_verified for row in rows)}


@router.post("/cases", status_code=201)
def create_case(data: s.MobilityCaseInput, user=Depends(require_organization_permission("employees.manage")), db=Depends(get_db)):
    organization_id = organization_id_for(user)
    candidate = db.get(m.User, data.candidate_user_id)
    if not candidate:
        raise HTTPException(404, "Candidate user not found")
    if data.employee_id and not db.scalar(select(m.Employee.id).where(m.Employee.id == data.employee_id, m.Employee.organization_id == organization_id)):
        raise HTTPException(404, "Employee not found in your organization")
    if data.job_id and not db.scalar(select(m.Job.id).where(m.Job.id == data.job_id, m.Job.organization_id == organization_id)):
        raise HTTPException(404, "Job not found in your organization")
    row = m.InternationalMobilityCase(organization_id=organization_id, target_start_date=_utc(data.target_start_date), document_checklist={}, filing_verified=False, **data.model_dump(exclude={"target_start_date"}))
    db.add(row)
    db.flush()
    audit(db, user.id, "mobility.case.created", row.id, candidate_user_id=row.candidate_user_id, destination_country=row.destination_country)
    db.commit()
    db.refresh(row)
    return public(row)


@router.post("/cases/{case_id}/transition")
def transition(case_id: str, data: s.MobilityTransitionInput, user=Depends(require_organization_permission("employees.manage")), db=Depends(get_db)):
    organization_id = organization_id_for(user)
    row = db.scalar(select(m.InternationalMobilityCase).where(m.InternationalMobilityCase.id == case_id, m.InternationalMobilityCase.organization_id == organization_id))
    if not row:
        raise HTTPException(404, "Mobility case not found")
    allowed = {"DRAFT": {"DOCUMENTS_PENDING", "CANCELLED"}, "DOCUMENTS_PENDING": {"IN_REVIEW", "ON_HOLD", "CANCELLED"}, "IN_REVIEW": {"APPROVED", "ON_HOLD", "CANCELLED"}, "ON_HOLD": {"DOCUMENTS_PENDING", "IN_REVIEW", "CANCELLED"}, "APPROVED": {"COMPLETED", "CANCELLED"}, "COMPLETED": set(), "CANCELLED": set()}
    if data.status not in allowed[row.status]:
        raise HTTPException(409, f"Cannot transition a {row.status.lower()} mobility case to {data.status.lower()}")
    row.status = data.status
    audit(db, user.id, "mobility.case.transitioned", row.id, new_status=row.status, note=data.note, filing_verified=row.filing_verified)
    db.commit()
    db.refresh(row)
    return public(row)


@router.put("/cases/{case_id}/documents/{document_key}")
def update_document(case_id: str, document_key: str, data: s.MobilityDocumentInput, user=Depends(require_organization_permission("employees.manage")), db=Depends(get_db)):
    organization_id = organization_id_for(user)
    row = db.scalar(select(m.InternationalMobilityCase).where(m.InternationalMobilityCase.id == case_id, m.InternationalMobilityCase.organization_id == organization_id))
    if not row:
        raise HTTPException(404, "Mobility case not found")
    key = document_key.strip().lower().replace(" ", "_")
    if not key or len(key) > 80 or not all(character.isalnum() or character == "_" for character in key):
        raise HTTPException(422, "Document key must contain only letters, numbers, spaces, or underscores")
    checklist = dict(row.document_checklist or {})
    checklist[key] = {"status": data.document_status, "note": data.note, "updated_at": m.utcnow().isoformat()}
    row.document_checklist = checklist
    audit(db, user.id, "mobility.document.updated", row.id, document_key=key, document_status=data.document_status)
    db.commit()
    db.refresh(row)
    return {"case_id": row.id, "document_key": key, "document": checklist[key], "filing_verified": row.filing_verified}
