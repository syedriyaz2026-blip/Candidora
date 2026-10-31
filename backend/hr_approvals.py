"""Approval queueing for organization-scoped HR workflows."""

from sqlalchemy import select

from backend import models as m
from backend.rbac import user_has_permission
from backend.services import notify


def queue_approval(
    db,
    user_id: str,
    organization_id: str,
    request_type: str,
    target_type: str,
    target_id: str,
    reason: str,
    payload: dict | None = None,
):
    """Create one pending approval and notify eligible organization members."""
    existing = db.scalar(
        select(m.ApprovalRequest).where(
            m.ApprovalRequest.organization_id == organization_id,
            m.ApprovalRequest.target_type == target_type,
            m.ApprovalRequest.target_id == target_id,
            m.ApprovalRequest.status == "PENDING",
        )
    )
    if existing:
        return existing
    row = m.ApprovalRequest(
        organization_id=organization_id,
        requester_id=user_id,
        request_type=request_type,
        target_type=target_type,
        target_id=target_id,
        reason=reason,
        payload=payload or {},
    )
    db.add(row)
    members = db.scalars(
        select(m.User).where(m.User.organization_id == organization_id, m.User.active.is_(True), m.User.id != user_id)
    ).all()
    for member in members:
        if not user_has_permission(db, member.id, "approvals.manage"):
            continue
        notify(
            db,
            member.id,
            f"{request_type.title()} approval needed",
            reason or f"A {request_type.lower()} request needs your review.",
            "/hr",
            "approval",
        )
    return row
