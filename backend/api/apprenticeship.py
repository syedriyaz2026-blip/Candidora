"""Tenant-scoped apprenticeship programme and agreement workflows."""

from datetime import timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select

from backend import models as m
from backend import schemas as s
from backend.db import get_db
from backend.hr_access import organization_id_for
from backend.security import audit, public, require_organization_permission

router = APIRouter(prefix="/api/apprenticeships", tags=["Apprenticeships"])


def _utc(value):
    return value.astimezone(timezone.utc).replace(tzinfo=None) if value else None


@router.get("/programs")
def programs(user=Depends(require_organization_permission("employees.read")), db=Depends(get_db)):
    organization_id = organization_id_for(user)
    rows = db.scalars(select(m.ApprenticeshipProgram).where(m.ApprenticeshipProgram.organization_id == organization_id).order_by(m.ApprenticeshipProgram.title)).all()
    return {"items": [public(row) for row in rows], "total": len(rows), "bounded": True}


@router.post("/programs", status_code=201)
def create_program(data: s.ApprenticeshipProgramInput, user=Depends(require_organization_permission("employees.manage")), db=Depends(get_db)):
    organization_id = organization_id_for(user)
    if db.scalar(select(m.ApprenticeshipProgram.id).where(m.ApprenticeshipProgram.organization_id == organization_id, m.ApprenticeshipProgram.code == data.code)):
        raise HTTPException(409, "Programme code already exists")
    row = m.ApprenticeshipProgram(organization_id=organization_id, **data.model_dump())
    db.add(row)
    db.flush()
    audit(db, user.id, "apprenticeship.program.created", row.id, code=row.code)
    db.commit()
    db.refresh(row)
    return public(row)


@router.get("/agreements")
def agreements(user=Depends(require_organization_permission("employees.read")), db=Depends(get_db)):
    organization_id = organization_id_for(user)
    rows = db.scalars(select(m.ApprenticeshipAgreement).where(m.ApprenticeshipAgreement.organization_id == organization_id).order_by(m.ApprenticeshipAgreement.updated_at.desc())).all()
    return {"items": [public(row) for row in rows], "total": len(rows), "bounded": True, "external_filing_verified": False}


@router.post("/agreements", status_code=201)
def create_agreement(data: s.ApprenticeshipAgreementInput, user=Depends(require_organization_permission("employees.manage")), db=Depends(get_db)):
    organization_id = organization_id_for(user)
    program = db.scalar(select(m.ApprenticeshipProgram).where(m.ApprenticeshipProgram.id == data.program_id, m.ApprenticeshipProgram.organization_id == organization_id, m.ApprenticeshipProgram.active.is_(True)))
    employee = db.scalar(select(m.Employee).where(m.Employee.id == data.employee_id, m.Employee.organization_id == organization_id))
    if not program or not employee:
        raise HTTPException(404, "Active programme or employee not found in your organization")
    if data.training_course_id and not db.scalar(select(m.TrainingCourse.id).where(m.TrainingCourse.id == data.training_course_id, m.TrainingCourse.organization_id == organization_id, m.TrainingCourse.active.is_(True))):
        raise HTTPException(404, "Training course not found in your organization")
    if db.scalar(select(m.ApprenticeshipAgreement.id).where(m.ApprenticeshipAgreement.program_id == program.id, m.ApprenticeshipAgreement.employee_id == employee.id)):
        raise HTTPException(409, "Employee already has an agreement for this programme")
    row = m.ApprenticeshipAgreement(organization_id=organization_id, program_id=program.id, employee_id=employee.id, start_date=_utc(data.start_date), end_date=_utc(data.end_date), **data.model_dump(exclude={"program_id", "employee_id", "start_date", "end_date"}))
    db.add(row)
    db.flush()
    audit(db, user.id, "apprenticeship.agreement.created", row.id, program_id=program.id, employee_id=employee.id)
    db.commit()
    db.refresh(row)
    return public(row)


@router.post("/agreements/{agreement_id}/transition")
def transition(agreement_id: str, data: s.ApprenticeshipTransitionInput, user=Depends(require_organization_permission("employees.manage")), db=Depends(get_db)):
    organization_id = organization_id_for(user)
    row = db.scalar(select(m.ApprenticeshipAgreement).where(m.ApprenticeshipAgreement.id == agreement_id, m.ApprenticeshipAgreement.organization_id == organization_id))
    if not row:
        raise HTTPException(404, "Apprenticeship agreement not found")
    allowed = {"DRAFT": {"ACTIVE", "TERMINATED"}, "ACTIVE": {"COMPLETED", "TERMINATED"}, "COMPLETED": set(), "TERMINATED": set()}
    if data.status not in allowed[row.status]:
        raise HTTPException(409, f"Cannot transition an {row.status.lower()} agreement to {data.status.lower()}")
    if data.status == "ACTIVE" and row.training_course_id:
        if not db.scalar(select(m.TrainingEnrollment.id).where(m.TrainingEnrollment.course_id == row.training_course_id, m.TrainingEnrollment.employee_id == row.employee_id)):
            db.add(m.TrainingEnrollment(organization_id=organization_id, course_id=row.training_course_id, employee_id=row.employee_id, assigned_by_user_id=user.id, due_at=row.end_date))
    row.status = data.status
    audit(db, user.id, "apprenticeship.agreement.transitioned", row.id, new_status=row.status, note=data.note)
    db.commit()
    db.refresh(row)
    return public(row)
