"""Tenant-scoped GCC/Nano-GCC planning and delivery-stage records."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select

from backend import models as m
from backend import schemas as s
from backend.db import get_db
from backend.hr_access import organization_id_for
from backend.security import audit, public, require_organization_permission

router = APIRouter(prefix="/api/gcc", tags=["GCC management"])


@router.get("/engagements")
def engagements(user=Depends(require_organization_permission("employees.read")), db=Depends(get_db)):
    organization_id = organization_id_for(user)
    rows = db.scalars(select(m.GccEngagement).where(m.GccEngagement.organization_id == organization_id).order_by(m.GccEngagement.updated_at.desc())).all()
    return {"items": [public(row) for row in rows], "total": len(rows), "bounded": True, "provider_verified": all(row.provider_verified for row in rows)}


@router.post("/engagements", status_code=201)
def create_engagement(data: s.GccEngagementInput, user=Depends(require_organization_permission("employees.manage")), db=Depends(get_db)):
    organization_id = organization_id_for(user)
    row = m.GccEngagement(organization_id=organization_id, planned_start_date=data.planned_start_date, provider_verified=False, **data.model_dump(exclude={"planned_start_date"}))
    db.add(row)
    db.flush()
    audit(db, user.id, "gcc.engagement.created", row.id, operating_country=row.operating_country)
    db.commit()
    db.refresh(row)
    return public(row)


@router.post("/engagements/{engagement_id}/transition")
def transition(engagement_id: str, data: s.GccTransitionInput, user=Depends(require_organization_permission("employees.manage")), db=Depends(get_db)):
    organization_id = organization_id_for(user)
    row = db.scalar(select(m.GccEngagement).where(m.GccEngagement.id == engagement_id, m.GccEngagement.organization_id == organization_id))
    if not row:
        raise HTTPException(404, "GCC engagement not found")
    stages = ["FEASIBILITY", "SETUP", "STAFFING", "OPERATIONS", "BOT_TRANSITION", "CLOSED"]
    if data.stage != "CLOSED" and stages.index(data.stage) < stages.index(row.stage):
        raise HTTPException(409, "GCC engagement stages cannot move backwards")
    if row.stage == "CLOSED" and data.stage != "CLOSED":
        raise HTTPException(409, "Closed GCC engagements cannot be reopened")
    row.stage = data.stage
    audit(db, user.id, "gcc.engagement.transitioned", row.id, stage=row.stage, note=data.note)
    db.commit()
    db.refresh(row)
    return public(row)
