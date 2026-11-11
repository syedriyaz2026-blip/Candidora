"""Scoped CRM operations for consented website leads."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from backend import models as m
from backend import schemas as s
from backend.db import get_db
from backend.security import audit, require_permission

router = APIRouter(prefix="/api/admin", tags=["Lead CRM"])


def _utc_naive(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.astimezone(timezone.utc).replace(tzinfo=None)


def _lead(row: m.MarketingLead) -> dict:
    return {
        "id": row.id,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
        "email": row.email,
        "name": row.name,
        "phone": row.phone,
        "company_name": row.company_name,
        "job_title": row.job_title,
        "lead_type": row.lead_type,
        "interested_in": row.interested_in,
        "source": row.source,
        "campaign": row.campaign,
        "landing_path": row.landing_path,
        "message": row.message,
        "consent": row.consent,
        "consent_version": row.consent_version,
        "status": row.status,
        "assigned_to_user_id": row.assigned_to_user_id,
        "next_follow_up_at": row.next_follow_up_at,
        "last_contacted_at": row.last_contacted_at,
        "converted_at": row.converted_at,
        "converted_entity_type": row.converted_entity_type,
        "converted_entity_id": row.converted_entity_id,
    }


def _activity(row: m.MarketingLeadActivity) -> dict:
    return {
        "id": row.id,
        "lead_id": row.lead_id,
        "actor_user_id": row.actor_user_id,
        "activity_type": row.activity_type,
        "note": row.note,
        "occurred_at": row.occurred_at,
        "created_at": row.created_at,
    }


def _get_lead(db: Session, lead_id: str) -> m.MarketingLead:
    row = db.get(m.MarketingLead, lead_id)
    if row is None:
        raise HTTPException(404, "Lead not found")
    return row


@router.get("/leads")
def list_leads(
    status: str | None = Query(default=None, max_length=30),
    lead_type: str | None = Query(default=None, max_length=30),
    assigned_to_user_id: str | None = Query(default=None, max_length=36),
    search: str | None = Query(default=None, max_length=160),
    page: int = Query(default=1, ge=1, le=10000),
    page_size: int = Query(default=25, ge=1, le=100),
    user=Depends(require_permission("leads.read")),
    db: Session = Depends(get_db),
):
    query = select(m.MarketingLead)
    if status:
        query = query.where(m.MarketingLead.status == status.upper())
    if lead_type:
        query = query.where(m.MarketingLead.lead_type == lead_type.upper())
    if assigned_to_user_id:
        query = query.where(m.MarketingLead.assigned_to_user_id == assigned_to_user_id)
    if search:
        term = f"%{search.strip()}%"
        query = query.where(
            or_(
                m.MarketingLead.name.ilike(term),
                m.MarketingLead.email.ilike(term),
                m.MarketingLead.company_name.ilike(term),
            )
        )
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.scalars(
        query.order_by(m.MarketingLead.created_at.desc(), m.MarketingLead.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return {"items": [_lead(row) for row in rows], "total": total, "page": page, "page_size": page_size}


@router.get("/leads/summary")
def lead_summary(
    user=Depends(require_permission("leads.read")),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(m.MarketingLead.status, func.count(m.MarketingLead.id)).group_by(m.MarketingLead.status)
    ).all()
    by_status = {status: count for status, count in rows}
    return {
        "total": sum(by_status.values()),
        "by_status": by_status,
        "unassigned": db.scalar(
            select(func.count(m.MarketingLead.id)).where(m.MarketingLead.assigned_to_user_id.is_(None))
        )
        or 0,
        "follow_ups_due": db.scalar(
            select(func.count(m.MarketingLead.id)).where(
                m.MarketingLead.next_follow_up_at.is_not(None),
                m.MarketingLead.next_follow_up_at <= m.utcnow(),
                m.MarketingLead.status.not_in(("WON", "LOST")),
            )
        )
        or 0,
    }


@router.get("/leads/{lead_id}")
def get_lead(
    lead_id: str,
    user=Depends(require_permission("leads.read")),
    db: Session = Depends(get_db),
):
    row = _get_lead(db, lead_id)
    activities = db.scalars(
        select(m.MarketingLeadActivity)
        .where(m.MarketingLeadActivity.lead_id == lead_id)
        .order_by(m.MarketingLeadActivity.occurred_at.desc(), m.MarketingLeadActivity.id.desc())
    ).all()
    return {**_lead(row), "activities": [_activity(activity) for activity in activities]}


@router.patch("/leads/{lead_id}")
def update_lead(
    lead_id: str,
    data: s.MarketingLeadUpdate,
    user=Depends(require_permission("leads.manage")),
    db: Session = Depends(get_db),
):
    row = _get_lead(db, lead_id)
    previous_status = row.status
    if data.assigned_to_user_id is not None:
        assignee = db.get(m.User, data.assigned_to_user_id)
        if not assignee or not assignee.active:
            raise HTTPException(422, "Assigned user is not active")
    if data.status == "WON" and not data.converted_entity_id:
        raise HTTPException(422, "A converted entity id is required when marking a lead won")
    conversion_type = (data.converted_entity_type or row.converted_entity_type or "").upper()
    if data.status == "WON":
        entity_models = {"ORGANIZATION": m.Organization, "AGENCY": m.Agency, "USER": m.User}
        model = entity_models.get(conversion_type)
        if model is None or db.get(model, data.converted_entity_id) is None:
            raise HTTPException(422, "Select an existing ORGANIZATION, AGENCY, or USER for lead conversion")
    if data.status is not None:
        row.status = data.status
        if data.status == "WON":
            row.converted_at = m.utcnow()
            row.converted_entity_type = conversion_type
            row.converted_entity_id = data.converted_entity_id
        elif data.status == "LOST":
            row.next_follow_up_at = None
    if "assigned_to_user_id" in data.model_fields_set:
        row.assigned_to_user_id = data.assigned_to_user_id
    if "next_follow_up_at" in data.model_fields_set:
        row.next_follow_up_at = _utc_naive(data.next_follow_up_at)
    if data.note.strip():
        db.add(
            m.MarketingLeadActivity(
                lead_id=row.id,
                actor_user_id=user.id,
                activity_type="NOTE",
                note=data.note.strip(),
            )
        )
    if data.status is not None and data.status != previous_status:
        db.add(
            m.MarketingLeadActivity(
                lead_id=row.id,
                actor_user_id=user.id,
                activity_type="STATUS_CHANGE",
                note=f"Status changed from {previous_status} to {row.status}",
                metadata_json={"previous_status": previous_status, "new_status": row.status},
            )
        )
    audit(db, user.id, "lead.updated", row.id, previous_status=previous_status, new_status=row.status)
    db.commit()
    return _lead(row)


@router.post("/leads/{lead_id}/activities", status_code=201)
def add_lead_activity(
    lead_id: str,
    data: s.MarketingLeadActivityCreate,
    user=Depends(require_permission("leads.manage")),
    db: Session = Depends(get_db),
):
    row = _get_lead(db, lead_id)
    occurred_at = _utc_naive(data.occurred_at) or m.utcnow()
    activity = m.MarketingLeadActivity(
        lead_id=row.id,
        actor_user_id=user.id,
        activity_type=data.activity_type,
        note=data.note.strip(),
        occurred_at=occurred_at,
    )
    db.add(activity)
    if data.activity_type in {"CALL", "EMAIL", "MEETING"}:
        row.last_contacted_at = occurred_at
        if row.status == "NEW":
            row.status = "CONTACTED"
    audit(db, user.id, "lead.activity_added", row.id, activity_type=data.activity_type)
    db.commit()
    return _activity(activity)


@router.get("/leads/{lead_id}/activities")
def list_lead_activities(
    lead_id: str,
    user=Depends(require_permission("leads.read")),
    db: Session = Depends(get_db),
):
    _get_lead(db, lead_id)
    rows = db.scalars(
        select(m.MarketingLeadActivity)
        .where(m.MarketingLeadActivity.lead_id == lead_id)
        .order_by(m.MarketingLeadActivity.occurred_at.desc(), m.MarketingLeadActivity.id.desc())
    ).all()
    return {"items": [_activity(row) for row in rows]}
