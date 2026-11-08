"""Offer approval chain and role checks for company-owned offers."""

from fastapi import HTTPException
from sqlalchemy import select

from backend import models as m
from backend.rbac import user_has_role

OFFER_APPROVAL_STAGES = ("RECRUITER", "HIRING_MANAGER", "FINANCE", "HR")
STAGE_ROLES = {
    "RECRUITER": {"company_user", "company_admin", "hr_admin", "manager", "admin", "super_admin"},
    "HIRING_MANAGER": {"manager", "company_admin", "hr_admin", "admin", "super_admin"},
    "FINANCE": {"company_admin", "hr_admin", "admin", "super_admin"},
    "HR": {"hr_admin", "company_admin", "admin", "super_admin"},
}


def can_decide_offer_stage(db, user_id: str, stage: str) -> bool:
    return any(user_has_role(db, user_id, role) for role in STAGE_ROLES[stage])


def ensure_offer_approval_chain(db, offer: m.Offer, organization_id: str, requester_id: str):
    existing = db.scalars(select(m.OfferApproval).where(m.OfferApproval.offer_id == offer.id)).all()
    if existing:
        return existing
    rows = [
        m.OfferApproval(
            offer_id=offer.id,
            organization_id=organization_id,
            stage=stage,
            status="PENDING",
            requested_by=requester_id,
        )
        for stage in OFFER_APPROVAL_STAGES
    ]
    db.add_all(rows)
    offer.approval_status = "PENDING"
    offer.approval_history = [
        {"stage": stage, "status": "PENDING", "requested_by": requester_id} for stage in OFFER_APPROVAL_STAGES
    ]
    db.flush()
    return rows


def current_offer_approval(db, offer: m.Offer) -> m.OfferApproval | None:
    return db.scalar(
        select(m.OfferApproval)
        .where(m.OfferApproval.offer_id == offer.id, m.OfferApproval.status == "PENDING")
        .order_by(m.OfferApproval.created_at)
    )


def approval_chain_complete(db, offer: m.Offer) -> bool:
    rows = db.scalars(select(m.OfferApproval).where(m.OfferApproval.offer_id == offer.id)).all()
    return bool(rows) and all(row.status == "APPROVED" for row in rows)


def require_current_stage(db, offer: m.Offer, user_id: str) -> m.OfferApproval:
    approval = current_offer_approval(db, offer)
    if not approval:
        raise HTTPException(409, "This offer has no pending approval stage")
    if not can_decide_offer_stage(db, user_id, approval.stage):
        raise HTTPException(403, f"{approval.stage.replace('_', ' ').title()} approval is required")
    if approval.requested_by == user_id:
        raise HTTPException(403, "The offer requester cannot approve the same stage")
    return approval
