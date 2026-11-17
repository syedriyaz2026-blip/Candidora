"""Tenant-scoped learning and employee training workflows."""

from datetime import timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select

from backend import models as m
from backend import schemas as s
from backend.db import get_db
from backend.hr_access import organization_id_for
from backend.security import audit, public, require_organization_permission

router = APIRouter(prefix="/api/learning", tags=["Learning and training"])


def _utc(value):
    return value.astimezone(timezone.utc).replace(tzinfo=None) if value else None


@router.get("/courses")
def courses(user=Depends(require_organization_permission("employees.read")), db=Depends(get_db)):
    organization_id = organization_id_for(user)
    rows = db.scalars(
        select(m.TrainingCourse)
        .where(m.TrainingCourse.organization_id == organization_id)
        .order_by(m.TrainingCourse.title)
        .limit(500)
    ).all()
    return {"items": [public(row) for row in rows], "total": len(rows), "bounded": True}


@router.post("/courses", status_code=201)
def create_course(data: s.TrainingCourseInput, user=Depends(require_organization_permission("employees.manage")), db=Depends(get_db)):
    organization_id = organization_id_for(user)
    if db.scalar(select(m.TrainingCourse.id).where(m.TrainingCourse.organization_id == organization_id, m.TrainingCourse.code == data.code)):
        raise HTTPException(409, "Course code already exists")
    row = m.TrainingCourse(organization_id=organization_id, **data.model_dump())
    db.add(row)
    db.flush()
    audit(db, user.id, "learning.course.created", row.id, code=row.code)
    db.commit()
    db.refresh(row)
    return public(row)


@router.get("/enrollments")
def enrollments(user=Depends(require_organization_permission("employees.read")), db=Depends(get_db)):
    organization_id = organization_id_for(user)
    rows = db.scalars(
        select(m.TrainingEnrollment)
        .where(m.TrainingEnrollment.organization_id == organization_id)
        .order_by(m.TrainingEnrollment.updated_at.desc())
        .limit(1000)
    ).all()
    return {"items": [public(row) for row in rows], "total": len(rows), "bounded": True}


@router.post("/enrollments", status_code=201)
def enroll(data: s.TrainingEnrollmentInput, user=Depends(require_organization_permission("employees.manage")), db=Depends(get_db)):
    organization_id = organization_id_for(user)
    course = db.scalar(select(m.TrainingCourse).where(m.TrainingCourse.id == data.course_id, m.TrainingCourse.organization_id == organization_id, m.TrainingCourse.active.is_(True)))
    employee = db.scalar(select(m.Employee).where(m.Employee.id == data.employee_id, m.Employee.organization_id == organization_id))
    if not course or not employee:
        raise HTTPException(404, "Course or employee not found in your organization")
    if db.scalar(select(m.TrainingEnrollment.id).where(m.TrainingEnrollment.course_id == course.id, m.TrainingEnrollment.employee_id == employee.id)):
        raise HTTPException(409, "Employee is already enrolled in this course")
    row = m.TrainingEnrollment(organization_id=organization_id, course_id=course.id, employee_id=employee.id, assigned_by_user_id=user.id, due_at=_utc(data.due_at))
    db.add(row)
    db.flush()
    audit(db, user.id, "learning.enrollment.created", row.id, course_id=course.id, employee_id=employee.id)
    db.commit()
    db.refresh(row)
    return public(row)


@router.post("/enrollments/{enrollment_id}/complete")
def complete(enrollment_id: str, user=Depends(require_organization_permission("employees.manage")), db=Depends(get_db)):
    organization_id = organization_id_for(user)
    row = db.scalar(select(m.TrainingEnrollment).where(m.TrainingEnrollment.id == enrollment_id, m.TrainingEnrollment.organization_id == organization_id))
    if not row:
        raise HTTPException(404, "Enrollment not found")
    if row.status == "COMPLETED":
        return public(row)
    if row.status == "CANCELLED":
        raise HTTPException(409, "Cancelled enrollment cannot be completed")
    row.status = "COMPLETED"
    row.completed_at = m.utcnow()
    audit(db, user.id, "learning.enrollment.completed", row.id)
    db.commit()
    db.refresh(row)
    return public(row)


@router.post("/enrollments/{enrollment_id}/start")
def start(enrollment_id: str, user=Depends(require_organization_permission("employees.manage")), db=Depends(get_db)):
    organization_id = organization_id_for(user)
    row = db.scalar(
        select(m.TrainingEnrollment).where(
            m.TrainingEnrollment.id == enrollment_id,
            m.TrainingEnrollment.organization_id == organization_id,
        )
    )
    if not row:
        raise HTTPException(404, "Enrollment not found")
    if row.status == "CANCELLED":
        raise HTTPException(409, "Cancelled enrollment cannot be started")
    if row.status == "COMPLETED":
        return public(row)
    row.status = "IN_PROGRESS"
    audit(db, user.id, "learning.enrollment.started", row.id)
    db.commit()
    db.refresh(row)
    return public(row)
