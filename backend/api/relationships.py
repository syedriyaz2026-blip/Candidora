"""Cross-module relationship graph APIs with record-level authorization."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select

from backend import models as m
from backend import schemas as s
from backend.db import get_db
from backend.relationship_engine import (
    can_access_relationship,
    create_relationship,
    relationship_payload,
    relationship_visibility_filter,
    revoke_relationship,
)
from backend.security import audit, current_user

router = APIRouter(prefix="/api/relationships", tags=["Relationships"])


@router.get("")
def list_relationships(
    subject_type: str | None = Query(default=None, max_length=40),
    subject_id: str | None = Query(default=None, max_length=36),
    target_type: str | None = Query(default=None, max_length=40),
    target_id: str | None = Query(default=None, max_length=36),
    relationship_type: str | None = Query(default=None, max_length=60),
    scope_type: str | None = Query(default=None, max_length=40),
    scope_id: str | None = Query(default=None, max_length=36),
    status: str = Query(default="ACTIVE", pattern="^(ACTIVE|REVOKED|EXPIRED|ALL)$"),
    user=Depends(current_user),
    db=Depends(get_db),
):
    statement = select(m.EntityRelationship).where(relationship_visibility_filter(db, user))
    if subject_type:
        statement = statement.where(m.EntityRelationship.subject_type == subject_type.upper())
    if subject_id:
        statement = statement.where(m.EntityRelationship.subject_id == subject_id)
    if target_type:
        statement = statement.where(m.EntityRelationship.target_type == target_type.upper())
    if target_id:
        statement = statement.where(m.EntityRelationship.target_id == target_id)
    if relationship_type:
        statement = statement.where(m.EntityRelationship.relationship_type == relationship_type.upper())
    if scope_type:
        statement = statement.where(m.EntityRelationship.scope_type == scope_type.upper())
    if scope_id:
        statement = statement.where(m.EntityRelationship.scope_id == scope_id)
    if status != "ALL":
        statement = statement.where(m.EntityRelationship.status == status)
    rows = db.scalars(
        statement.order_by(m.EntityRelationship.created_at.desc(), m.EntityRelationship.id.desc()).limit(200)
    ).all()
    visible = [row for row in rows if can_access_relationship(db, row, user)]
    return {"items": [relationship_payload(row) for row in visible], "total": len(visible), "bounded": True}


@router.get("/{relationship_id}")
def get_relationship(relationship_id: str, user=Depends(current_user), db=Depends(get_db)):
    row = db.get(m.EntityRelationship, relationship_id)
    if not row or not can_access_relationship(db, row, user):
        raise HTTPException(404, "Relationship not found")
    return relationship_payload(row)


@router.post("", status_code=201)
def add_relationship(data: s.RelationshipCreateInput, user=Depends(current_user), db=Depends(get_db)):
    row = create_relationship(db, data, user)
    audit(
        db,
        user.id,
        "relationship.created",
        row.id,
        organization_id=row.organization_id,
        agency_id=row.agency_id,
        subject_type=row.subject_type,
        subject_id=row.subject_id,
        relationship_type=row.relationship_type,
        target_type=row.target_type,
        relationship_target_id=row.target_id,
        scope_type=row.scope_type,
        scope_id=row.scope_id,
    )
    db.commit()
    return relationship_payload(row)


@router.post("/{relationship_id}/revoke")
def remove_relationship(
    relationship_id: str,
    data: s.RelationshipRevokeInput,
    user=Depends(current_user),
    db=Depends(get_db),
):
    row = db.get(m.EntityRelationship, relationship_id)
    if not row:
        raise HTTPException(404, "Relationship not found")
    revoke_relationship(db, row, user, data.reason)
    audit(
        db,
        user.id,
        "relationship.revoked",
        row.id,
        organization_id=row.organization_id,
        agency_id=row.agency_id,
        reason=data.reason,
    )
    db.commit()
    return relationship_payload(row)
