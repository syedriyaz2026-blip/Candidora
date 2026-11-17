"""Privacy-first tenant patient support case workflows."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select

from backend import models as m
from backend import schemas as s
from backend.db import get_db
from backend.hr_access import organization_id_for
from backend.security import audit, public, require_organization_permission

router = APIRouter(prefix="/api/patient-support", tags=["Patient support"])


@router.get("/cases")
def cases(user=Depends(require_organization_permission("employees.read")), db=Depends(get_db)):
    organization_id = organization_id_for(user)
    rows = db.scalars(select(m.PatientSupportCase).where(m.PatientSupportCase.organization_id == organization_id).order_by(m.PatientSupportCase.updated_at.desc())).all()
    return {"items": [public(row) for row in rows], "total": len(rows), "bounded": True, "pii_stored": False}


@router.post("/cases", status_code=201)
def create_case(data: s.PatientSupportCaseInput, user=Depends(require_organization_permission("employees.manage")), db=Depends(get_db)):
    if not data.consent_recorded:
        raise HTTPException(422, "Recorded consent is required before creating a patient support case")
    organization_id = organization_id_for(user)
    if data.assigned_to_id and not db.scalar(select(m.User.id).where(m.User.id == data.assigned_to_id, m.User.organization_id == organization_id, m.User.active.is_(True))):
        raise HTTPException(422, "Assignee must be an active user in your organization")
    row = m.PatientSupportCase(organization_id=organization_id, **data.model_dump())
    db.add(row)
    db.flush()
    audit(db, user.id, "patient_support.case.created", row.id, service_type=row.service_type, consent_recorded=row.consent_recorded)
    db.commit()
    db.refresh(row)
    return public(row)


@router.post("/cases/{case_id}/transition")
def transition(case_id: str, data: s.PatientSupportTransitionInput, user=Depends(require_organization_permission("employees.manage")), db=Depends(get_db)):
    organization_id = organization_id_for(user)
    row = db.scalar(select(m.PatientSupportCase).where(m.PatientSupportCase.id == case_id, m.PatientSupportCase.organization_id == organization_id))
    if not row:
        raise HTTPException(404, "Patient support case not found")
    allowed = {"OPEN": {"IN_PROGRESS", "WAITING"}, "IN_PROGRESS": {"WAITING", "RESOLVED"}, "WAITING": {"IN_PROGRESS", "RESOLVED"}, "RESOLVED": {"CLOSED"}, "CLOSED": set()}
    if data.status not in allowed[row.status]:
        raise HTTPException(409, f"Cannot transition {row.status.lower()} case to {data.status.lower()}")
    row.status = data.status
    audit(db, user.id, "patient_support.case.transitioned", row.id, new_status=row.status, note=data.note)
    db.commit()
    db.refresh(row)
    return public(row)
