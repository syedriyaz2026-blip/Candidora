"""Tenant-scoped IT/offshore/managed-service engagement workflows."""

from datetime import timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select

from backend import models as m
from backend import schemas as s
from backend.db import get_db
from backend.hr_access import organization_id_for
from backend.security import audit, public, require_organization_permission

router = APIRouter(prefix="/api/managed-services", tags=["Managed services"])


def _utc(value):
    return value.astimezone(timezone.utc).replace(tzinfo=None) if value else None


@router.get("/engagements")
def engagements(user=Depends(require_organization_permission("employees.read")), db=Depends(get_db)):
    organization_id = organization_id_for(user)
    rows = db.scalars(select(m.ManagedServiceEngagement).where(m.ManagedServiceEngagement.organization_id == organization_id).order_by(m.ManagedServiceEngagement.updated_at.desc())).all()
    return {"items": [public(row) for row in rows], "total": len(rows), "bounded": True}


@router.post("/engagements", status_code=201)
def create_engagement(data: s.ManagedServiceInput, user=Depends(require_organization_permission("employees.manage")), db=Depends(get_db)):
    organization_id = organization_id_for(user)
    if data.client_organization_id and not db.get(m.Organization, data.client_organization_id):
        raise HTTPException(404, "Client organization not found")
    if data.project_id and not db.scalar(select(m.EmployeeProject.id).where(m.EmployeeProject.id == data.project_id, m.EmployeeProject.organization_id == organization_id)):
        raise HTTPException(404, "Project not found in your organization")
    row = m.ManagedServiceEngagement(organization_id=organization_id, start_date=_utc(data.start_date), end_date=_utc(data.end_date), **data.model_dump(exclude={"start_date", "end_date"}))
    db.add(row)
    db.flush()
    audit(db, user.id, "managed_service.engagement.created", row.id, service_type=row.service_type)
    db.commit()
    db.refresh(row)
    return public(row)


@router.post("/engagements/{engagement_id}/transition")
def transition(engagement_id: str, data: s.ManagedServiceTransitionInput, user=Depends(require_organization_permission("employees.manage")), db=Depends(get_db)):
    organization_id = organization_id_for(user)
    row = db.scalar(select(m.ManagedServiceEngagement).where(m.ManagedServiceEngagement.id == engagement_id, m.ManagedServiceEngagement.organization_id == organization_id))
    if not row:
        raise HTTPException(404, "Managed-service engagement not found")
    allowed = {"PLANNED": {"ACTIVE", "CANCELLED"}, "ACTIVE": {"PAUSED", "COMPLETED", "CANCELLED"}, "PAUSED": {"ACTIVE", "COMPLETED", "CANCELLED"}, "COMPLETED": set(), "CANCELLED": set()}
    if data.status not in allowed[row.status]:
        raise HTTPException(409, f"Cannot transition {row.status.lower()} engagement to {data.status.lower()}")
    row.status = data.status
    audit(db, user.id, "managed_service.engagement.transitioned", row.id, new_status=row.status, note=data.note)
    db.commit()
    db.refresh(row)
    return public(row)


@router.get("/incidents")
def incidents(user=Depends(require_organization_permission("employees.read")), db=Depends(get_db)):
    organization_id = organization_id_for(user)
    rows = db.scalars(select(m.ManagedServiceIncident).where(m.ManagedServiceIncident.organization_id == organization_id).order_by(m.ManagedServiceIncident.updated_at.desc())).all()
    return {"items": [public(row) for row in rows], "total": len(rows), "bounded": True}


@router.post("/incidents", status_code=201)
def create_incident(data: s.ManagedIncidentInput, user=Depends(require_organization_permission("employees.manage")), db=Depends(get_db)):
    organization_id = organization_id_for(user)
    engagement = db.scalar(select(m.ManagedServiceEngagement).where(m.ManagedServiceEngagement.id == data.engagement_id, m.ManagedServiceEngagement.organization_id == organization_id))
    if not engagement:
        raise HTTPException(404, "Managed-service engagement not found")
    if data.assigned_to_id and not db.scalar(select(m.User.id).where(m.User.id == data.assigned_to_id, m.User.organization_id == organization_id, m.User.active.is_(True))):
        raise HTTPException(422, "Assignee must be an active user in your organization")
    row = m.ManagedServiceIncident(organization_id=organization_id, **data.model_dump())
    db.add(row)
    db.flush()
    audit(db, user.id, "managed_service.incident.created", row.id, engagement_id=row.engagement_id, severity=row.severity)
    db.commit()
    db.refresh(row)
    return public(row)


@router.post("/incidents/{incident_id}/transition")
def transition_incident(incident_id: str, data: s.ManagedIncidentTransitionInput, user=Depends(require_organization_permission("employees.manage")), db=Depends(get_db)):
    organization_id = organization_id_for(user)
    row = db.scalar(select(m.ManagedServiceIncident).where(m.ManagedServiceIncident.id == incident_id, m.ManagedServiceIncident.organization_id == organization_id))
    if not row:
        raise HTTPException(404, "Managed-service incident not found")
    allowed = {"OPEN": {"IN_PROGRESS", "RESOLVED"}, "IN_PROGRESS": {"RESOLVED"}, "RESOLVED": {"CLOSED"}, "CLOSED": set()}
    if data.status not in allowed[row.status]:
        raise HTTPException(409, f"Cannot transition {row.status.lower()} incident to {data.status.lower()}")
    row.status = data.status
    if data.status == "RESOLVED":
        row.resolved_at = m.utcnow()
    audit(db, user.id, "managed_service.incident.transitioned", row.id, new_status=row.status, note=data.note)
    db.commit()
    db.refresh(row)
    return public(row)
