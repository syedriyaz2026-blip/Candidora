"""Support-specific scope checks; role presence alone never grants tenant access."""

from fastapi import HTTPException
from sqlalchemy import and_, false, or_, select, true

from backend import models as m
from backend.rbac import get_admin_scopes, user_has_permission, user_has_role
from backend.support.models import SupportTicket


def agency_context(db, user):
    """Catalogue precedence: active membership first, owned agency only as fallback.

    Unlike catalogue discovery, support does not silently pick among several
    active memberships. No membership or role is created by this resolver.
    """
    memberships = set(
        db.scalars(
            select(m.AgencyMember.agency_id).where(
                m.AgencyMember.user_id == user.id,
                m.AgencyMember.active.is_(True),
                m.AgencyMember.agency_id.is_not(None),
            )
        ).all()
    )
    if len(memberships) > 1:
        return set()
    predicate = m.Agency.id.in_(memberships) if memberships else m.Agency.owner_user_id == user.id
    return set(
        db.scalars(
            select(m.Agency.id).where(
                predicate,
                m.Agency.status.in_(["ACTIVE", "VERIFIED", "APPROVED"]),
            )
        ).all()
    )


def requester_tenant(db, user):
    agency_actor = user.account_type == "agency" or any(
        user_has_role(db, user.id, role)
        for role in (
            "agency_user",
            "agency_admin",
            "agency_recruiter",
        )
    )
    if agency_actor or any(user_has_role(db, user.id, role) for role in ("admin", "super_admin")):
        agencies = agency_context(db, user)
        if len(agencies) == 1:
            return {"organization_id": None, "agency_id": agencies.pop()}
        if agency_actor:
            raise HTTPException(403, "An unambiguous active agency membership or owned agency is required")
    if user_has_role(db, user.id, "employee"):
        query = select(m.Employee.organization_id).where(
            m.Employee.user_id == user.id, m.Employee.status.not_in(["EXITED", "TERMINATED", "INACTIVE"])
        )
        if user.organization_id:
            query = query.where(m.Employee.organization_id == user.organization_id)
        organizations = set(db.scalars(query).all())
        if len(organizations) != 1:
            raise HTTPException(403, "An unambiguous current employee organization is required")
        return {"organization_id": organizations.pop(), "agency_id": None}
    return {"organization_id": user.organization_id, "agency_id": None}


def self_scope(db, user):
    tenant = requester_tenant(db, user)
    return and_(
        SupportTicket.requester_id == user.id,
        or_(
            and_(SupportTicket.organization_id.is_(None), SupportTicket.agency_id.is_(None)),
            SupportTicket.organization_id == tenant["organization_id"] if tenant["organization_id"] else false(),
            SupportTicket.agency_id == tenant["agency_id"] if tenant["agency_id"] else false(),
        ),
    )


def management_scope(db, user):
    if not user.active or not user_has_permission(db, user.id, "support.manage"):
        return false()
    if user_has_role(db, user.id, "super_admin"):
        return true()
    assignments = db.execute(
        select(m.UserRole, m.SystemRole.name)
        .join(m.SystemRole, m.SystemRole.id == m.UserRole.role_id)
        .join(m.RolePermission, m.RolePermission.role_id == m.UserRole.role_id)
        .join(m.Permission, m.Permission.id == m.RolePermission.permission_id)
        .where(m.UserRole.user_id == user.id, m.Permission.name == "support.manage")
    ).all()
    clauses = []
    admin_scopes = get_admin_scopes(db, user.id)
    member_agencies = agency_context(db, user)
    agency_affiliation = (
        user.account_type == "agency"
        or db.scalar(
            select(m.AgencyMember.id)
            .where(
                m.AgencyMember.user_id == user.id,
                m.AgencyMember.active.is_(True),
            )
            .limit(1)
        )
        is not None
        or db.scalar(select(m.Agency.id).where(m.Agency.owner_user_id == user.id)) is not None
    )
    for assignment, role_name in assignments:
        if assignment.scope_type == "organization" and assignment.scope_id:
            clauses.append(SupportTicket.organization_id == assignment.scope_id)
        elif assignment.scope_type == "agency" and assignment.scope_id:
            clauses.append(SupportTicket.agency_id == assignment.scope_id)
        elif assignment.scope_type == "user" and assignment.scope_id:
            clauses.append(
                and_(
                    SupportTicket.organization_id.is_(None),
                    SupportTicket.agency_id.is_(None),
                    SupportTicket.requester_id == assignment.scope_id,
                )
            )
        elif assignment.scope_type is None and assignment.scope_id is None:
            organizations = {user.organization_id} if user.organization_id else set()
            organizations.update(s.scope_id for s in admin_scopes if s.scope_type == "organization")
            if organizations and role_name != "agency_admin":
                clauses.append(SupportTicket.organization_id.in_(organizations))
            agencies = member_agencies | {s.scope_id for s in admin_scopes if s.scope_type == "agency"}
            if agencies and role_name not in {"company_admin", "hr_admin"}:
                clauses.append(SupportTicket.agency_id.in_(agencies))
            # Only unscoped platform support operators serve personal candidate tickets.
            if (
                not user.organization_id
                and not agency_affiliation
                and not admin_scopes
                and role_name
                in {
                    "support_admin",
                    "platform_operations_admin",
                }
            ):
                clauses.append(and_(SupportTicket.organization_id.is_(None), SupportTicket.agency_id.is_(None)))
    return or_(*clauses) if clauses else false()


def can_manage(db, user, ticket):
    return (
        db.scalar(select(SupportTicket.id).where(SupportTicket.id == ticket.id, management_scope(db, user))) is not None
    )
