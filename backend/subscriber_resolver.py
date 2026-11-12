"""Shared subscriber scope selection for billing and catalogue services."""

from fastapi import HTTPException
from sqlalchemy import select

from backend import models as m
from backend.rbac import user_has_role


def resolve_subscriber(db, user) -> tuple[str, str]:
    """Select a subscriber without granting access or changing memberships.

    Active, non-null agency membership wins in stable creation/ID order,
    followed by agency ownership. Agency actors cannot fall back to personal
    billing. Organization scope is retained even when suspended; subscriber
    validity and management permissions remain the callers' responsibility.
    """
    agency_actor = user.account_type == "agency" or any(
        user_has_role(db, user.id, role) for role in ("agency_user", "agency_admin", "agency_recruiter")
    )
    agency_context = agency_actor or any(user_has_role(db, user.id, role) for role in ("admin", "super_admin"))
    if agency_context:
        agency_id = db.scalar(
            select(m.AgencyMember.agency_id)
            .where(
                m.AgencyMember.user_id == user.id,
                m.AgencyMember.active.is_(True),
                m.AgencyMember.agency_id.is_not(None),
            )
            .order_by(m.AgencyMember.created_at, m.AgencyMember.id)
        )
        if not agency_id:
            agency_id = db.scalar(select(m.Agency.id).where(m.Agency.owner_user_id == user.id))
        if agency_id:
            return "agency", agency_id
        if agency_actor:
            raise HTTPException(403, "An active agency membership or owned agency is required")
    if user.organization_id:
        return "organization", user.organization_id
    return "user", user.id
