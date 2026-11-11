"""Shared agency authorization primitives used by API routers and services."""

from fastapi import HTTPException
from sqlalchemy import select

from backend import models as m

APPROVED_AGENCY_STATES = {"APPROVED", "VERIFIED", "ACTIVE"}


def current_agency(db, user, require_approved=False):
    membership = db.scalar(
        select(m.AgencyMember)
        .where(m.AgencyMember.user_id == user.id, m.AgencyMember.active.is_(True))
        .order_by(m.AgencyMember.created_at, m.AgencyMember.id)
    )
    if not membership:
        raise HTTPException(403, "No active agency membership exists")
    agency = db.get(m.Agency, membership.agency_id)
    if not agency or (require_approved and agency.status not in APPROVED_AGENCY_STATES):
        raise HTTPException(403, "Agency approval is required for this action")
    return agency, membership


def agency_job_has_active_contract(db, job, agency_id):
    """Return whether an agency may currently see a job's company data."""
    if not job:
        return False
    if job.agency_id != agency_id:
        share = db.scalar(
            select(m.AgencyJobShare).where(
                m.AgencyJobShare.job_id == job.id,
                m.AgencyJobShare.agency_id == agency_id,
                m.AgencyJobShare.status == "ACTIVE",
            )
        )
        if not share:
            return False
        return bool(
            db.scalar(
                select(m.ClientContract).where(
                    m.ClientContract.id == share.contract_id,
                    m.ClientContract.client_organization_id == job.organization_id,
                    m.ClientContract.agency_id == agency_id,
                    m.ClientContract.status == "ACTIVE",
                    m.ClientContract.start_date <= m.utcnow(),
                    (m.ClientContract.end_date.is_(None) | (m.ClientContract.end_date > m.utcnow())),
                )
            )
        )
    if not job.organization_id:
        return True
    return bool(
        db.scalar(
            select(m.ClientContract).where(
                m.ClientContract.client_organization_id == job.organization_id,
                m.ClientContract.agency_id == agency_id,
                m.ClientContract.status == "ACTIVE",
                m.ClientContract.start_date <= m.utcnow(),
                (m.ClientContract.end_date.is_(None) | (m.ClientContract.end_date > m.utcnow())),
            )
        )
    )
