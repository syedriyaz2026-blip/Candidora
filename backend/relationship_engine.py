"""Tenant-aware relationship ledger helpers.

The concrete recruitment tables remain authoritative for their own business
state. This module provides the shared, auditable graph projection used by
cross-module views and integrations without granting generic graph access.
"""

import hashlib
import json
from datetime import timezone

from fastapi import HTTPException
from sqlalchemy import and_, or_, select, true

from backend import models as m
from backend.rbac import (
    get_admin_scopes,
    user_has_role,
    user_has_scoped_permission,
)

ENTITY_TYPES = {
    "CANDIDATE",
    "AGENCY",
    "RECRUITER",
    "COMPANY",
    "ORGANIZATION",
    "HR_USER",
    "HIRING_MANAGER",
    "INTERVIEWER",
    "JOB",
    "APPLICATION",
    "EMPLOYEE",
    "STAFFING_PROVIDER",
    "CLIENT_COMPANY",
    "RECRUITMENT_PARTNER",
    "EXTERNAL_HR_CONSULTANT",
    "PARENT_COMPANY",
    "SUBSIDIARY",
}

RELATIONSHIP_TYPES = {
    "CREATED",
    "REGISTERED",
    "REPRESENTED_BY",
    "REFERRED_BY",
    "SUBMITTED_TO",
    "MANAGED_BY",
    "RECEIVED_BY",
    "ASSIGNED_TO",
    "INTERVIEWED_BY",
    "EVALUATED_BY",
    "OFFERED_BY",
    "EMPLOYED_BY",
    "PAYROLL_PROCESSED_BY",
    "DEPLOYED_TO",
    "CLIENT_OF",
    "PARENT_OF",
    "SUBSIDIARY_OF",
    "CONTRACTED_WITH",
    "PLACED_BY",
    "OWNS_RELATIONSHIP",
    "SCOPED_TO",
}

AGENCY_RELATIONSHIP_TYPES = {"REPRESENTED_BY", "SUBMITTED_TO", "PLACED_BY"}
USER_ENTITY_TYPES = {"CANDIDATE", "RECRUITER", "HR_USER", "HIRING_MANAGER", "INTERVIEWER"}


def _agency_ids(db, user_id: str) -> set[str]:
    return set(
        db.scalars(
            select(m.AgencyMember.agency_id).where(
                m.AgencyMember.user_id == user_id,
                m.AgencyMember.active.is_(True),
            )
        ).all()
    )


def _endpoint_scope(db, entity_type: str, entity_id: str) -> tuple[str | None, str | None]:
    """Return (organization_id, agency_id) for an endpoint, failing closed."""
    entity_type = entity_type.upper()
    if entity_type == "AGENCY":
        if not db.get(m.Agency, entity_id):
            raise HTTPException(404, "Agency endpoint not found")
        return None, entity_id
    if entity_type in USER_ENTITY_TYPES:
        user = db.get(m.User, entity_id)
        if not user:
            raise HTTPException(404, "User endpoint not found")
        # A person may belong to several agencies. Agency scope must come from
        # the actual relationship endpoint, job or consent, never an arbitrary
        # membership selected from a set.
        return user.organization_id, None
    if entity_type in {"ORGANIZATION", "PARENT_COMPANY", "SUBSIDIARY", "CLIENT_COMPANY"}:
        if not db.get(m.Organization, entity_id):
            raise HTTPException(404, "Organization endpoint not found")
        return entity_id, None
    if entity_type == "COMPANY":
        company = db.get(m.Company, entity_id)
        if not company:
            raise HTTPException(404, "Company endpoint not found")
        owner = db.get(m.User, company.user_id)
        return owner.organization_id if owner else None, None
    if entity_type == "JOB":
        job = db.get(m.Job, entity_id)
        if not job:
            raise HTTPException(404, "Job endpoint not found")
        return job.organization_id, job.agency_id
    if entity_type == "APPLICATION":
        application = db.get(m.Application, entity_id)
        if not application:
            raise HTTPException(404, "Application endpoint not found")
        return _endpoint_scope(db, "JOB", application.job_id)
    if entity_type == "EMPLOYEE":
        employee = db.get(m.Employee, entity_id)
        if not employee:
            raise HTTPException(404, "Employee endpoint not found")
        return employee.organization_id, None
    # Provider/partner entities are not yet first-class tables. They are only
    # accepted when represented by an existing organization endpoint via the
    # explicit scope supplied by the caller.
    if entity_type in {"STAFFING_PROVIDER", "RECRUITMENT_PARTNER", "EXTERNAL_HR_CONSULTANT"}:
        if not db.get(m.Organization, entity_id):
            raise HTTPException(404, "Provider organization endpoint not found")
        return entity_id, None
    raise HTTPException(422, f"Unsupported relationship entity type: {entity_type}")


def _scope_for(db, data) -> tuple[str | None, str | None]:
    if bool(data.scope_type) != bool(data.scope_id):
        raise HTTPException(422, "Relationship scope requires both a type and an ID")
    subject_org, subject_agency = _endpoint_scope(db, data.subject_type, data.subject_id)
    target_org, target_agency = _endpoint_scope(db, data.target_type, data.target_id)
    organizations = {value for value in (subject_org, target_org) if value}
    agencies = {value for value in (subject_agency, target_agency) if value}
    if data.scope_type and data.scope_id:
        scope_org, scope_agency = _endpoint_scope(db, data.scope_type, data.scope_id)
        if scope_org:
            organizations.add(scope_org)
        if scope_agency:
            agencies.add(scope_agency)
    if data.consent_id:
        consent = db.get(m.CandidateShareConsent, data.consent_id)
        if consent and consent.agency_id:
            agencies.add(consent.agency_id)
    # Validate after collecting every source of scope. Otherwise an unrelated
    # requested scope can override the endpoints through unordered set selection.
    if len(organizations) > 1:
        raise HTTPException(409, "Relationship endpoints and scope belong to different organizations")
    if len(agencies) > 1:
        raise HTTPException(409, "Relationship endpoints, scope and consent belong to different agencies")
    return next(iter(organizations), None), next(iter(agencies), None)


def _candidate_id_for(data) -> str | None:
    if data.subject_type == "CANDIDATE":
        return data.subject_id
    if data.target_type == "CANDIDATE":
        return data.target_id
    return None


def _is_platform_admin(db, user_id: str) -> bool:
    return user_has_role(db, user_id, "super_admin")


def _is_scoped_admin(db, row: m.EntityRelationship, user: m.User) -> bool:
    if not user_has_role(db, user.id, "admin"):
        return False
    return any(
        (scope.scope_type == "organization" and row.organization_id and scope.scope_id == row.organization_id)
        or (scope.scope_type == "agency" and row.agency_id and scope.scope_id == row.agency_id)
        for scope in get_admin_scopes(db, user.id)
    )


def _manages_organization(db, user: m.User, organization_id: str | None) -> bool:
    return bool(
        organization_id
        and user.organization_id == organization_id
        and user_has_scoped_permission(db, user.id, "organization.manage", "organization", organization_id)
    )


def _owns_endpoint(db, user: m.User, entity_type: str, entity_id: str) -> bool:
    if entity_type in USER_ENTITY_TYPES:
        return entity_id == user.id
    if entity_type == "EMPLOYEE":
        employee = db.get(m.Employee, entity_id)
        return bool(employee and employee.user_id == user.id)
    return False


def can_access_relationship(db, row: m.EntityRelationship, user: m.User) -> bool:
    if _is_platform_admin(db, user.id) or _is_scoped_admin(db, row, user):
        return True
    if _owns_endpoint(db, user, row.subject_type, row.subject_id) or _owns_endpoint(
        db, user, row.target_type, row.target_id
    ):
        return True
    if _manages_organization(db, user, row.organization_id):
        return True
    return bool(row.agency_id and row.agency_id in _agency_ids(db, user.id))


def relationship_visibility_filter(db, user: m.User):
    """Apply the same visibility boundary before pagination, not afterwards."""
    if _is_platform_admin(db, user.id):
        return true()
    organizations = {user.organization_id} if _manages_organization(db, user, user.organization_id) else set()
    agencies = _agency_ids(db, user.id)
    if user_has_role(db, user.id, "admin"):
        for scope in get_admin_scopes(db, user.id):
            if scope.scope_type == "organization":
                organizations.add(scope.scope_id)
            elif scope.scope_type == "agency":
                agencies.add(scope.scope_id)
    row = m.EntityRelationship
    employee_ids = select(m.Employee.id).where(m.Employee.user_id == user.id)
    return or_(
        and_(row.subject_id == user.id, row.subject_type.in_(USER_ENTITY_TYPES)),
        and_(row.target_id == user.id, row.target_type.in_(USER_ENTITY_TYPES)),
        and_(row.subject_type == "EMPLOYEE", row.subject_id.in_(employee_ids)),
        and_(row.target_type == "EMPLOYEE", row.target_id.in_(employee_ids)),
        row.organization_id.in_(organizations),
        row.agency_id.in_(agencies),
    )


def can_manage_relationship(db, row: m.EntityRelationship, user: m.User) -> bool:
    if _is_platform_admin(db, user.id) or _is_scoped_admin(db, row, user):
        return True
    if _manages_organization(db, user, row.organization_id):
        return True
    if row.agency_id and row.agency_id in _agency_ids(db, user.id):
        return True
    return (row.subject_id == user.id and row.subject_type == "CANDIDATE") or (
        row.target_id == user.id and row.target_type == "CANDIDATE"
    )


def _dedupe_key(data) -> str:
    payload = {
        "subject_type": data.subject_type,
        "subject_id": data.subject_id,
        "relationship_type": data.relationship_type,
        "target_type": data.target_type,
        "target_id": data.target_id,
        "scope_type": data.scope_type,
        "scope_id": data.scope_id,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def _consent_for(db, data, candidate_id: str | None):
    if not data.consent_id:
        if data.relationship_type in AGENCY_RELATIONSHIP_TYPES and candidate_id:
            raise HTTPException(422, "Candidate consent is required for an agency relationship")
        return None
    consent = db.get(m.CandidateShareConsent, data.consent_id)
    if not consent or (candidate_id and consent.candidate_user_id != candidate_id) or consent.status != "GRANTED":
        raise HTTPException(409, "The supplied candidate consent is not active")
    if consent.expires_at and consent.expires_at <= m.utcnow():
        raise HTTPException(409, "The supplied candidate consent has expired")
    for entity_type, entity_id in (
        (data.subject_type, data.subject_id),
        (data.target_type, data.target_id),
        (data.scope_type, data.scope_id),
    ):
        if entity_type == "AGENCY" and consent.agency_id != entity_id:
            raise HTTPException(409, "Candidate consent does not cover this agency")
        job_id = entity_id if entity_type == "JOB" else None
        if entity_type == "APPLICATION":
            application = db.get(m.Application, entity_id)
            if application:
                job_id = application.job_id
                if application.user_id != consent.candidate_user_id:
                    raise HTTPException(409, "Candidate consent does not cover this application")
        if job_id and consent.job_id != job_id:
            raise HTTPException(409, "Candidate consent does not cover this job")
    return consent


def create_relationship(db, data, actor: m.User) -> m.EntityRelationship:
    if data.subject_type not in ENTITY_TYPES or data.target_type not in ENTITY_TYPES:
        raise HTTPException(422, "Unsupported relationship endpoint")
    if data.subject_id == data.target_id and data.subject_type == data.target_type:
        raise HTTPException(422, "A relationship cannot connect an entity to itself")
    organization_id, agency_id = _scope_for(db, data)
    candidate_id = _candidate_id_for(data)
    consent = _consent_for(db, data, candidate_id)
    provisional = m.EntityRelationship(
        organization_id=organization_id,
        agency_id=agency_id,
        subject_type=data.subject_type,
        subject_id=data.subject_id,
        relationship_type=data.relationship_type,
        target_type=data.target_type,
        target_id=data.target_id,
        scope_type=data.scope_type,
        scope_id=data.scope_id,
        source_type=data.source_type,
        source_id=data.source_id,
        consent_id=consent.id if consent else None,
        created_by_user_id=actor.id,
        valid_until=data.valid_until.astimezone(timezone.utc).replace(tzinfo=None) if data.valid_until else None,
        reason=data.reason,
        metadata_json=data.metadata_json,
        dedupe_key=_dedupe_key(data),
    )
    if not can_manage_relationship(db, provisional, actor):
        raise HTTPException(403, "You are not authorized to create this relationship")
    existing = db.scalar(
        select(m.EntityRelationship).where(
            m.EntityRelationship.dedupe_key == provisional.dedupe_key,
            m.EntityRelationship.status == "ACTIVE",
        )
    )
    if existing:
        raise HTTPException(409, "This active relationship already exists")
    db.add(provisional)
    db.flush()
    return provisional


def revoke_relationship(db, row: m.EntityRelationship, actor: m.User, reason: str = "") -> m.EntityRelationship:
    if not can_manage_relationship(db, row, actor):
        raise HTTPException(403, "You are not authorized to revoke this relationship")
    if row.status != "ACTIVE":
        raise HTTPException(409, "Only active relationships can be revoked")
    row.status = "REVOKED"
    row.revoked_at = m.utcnow()
    row.revoked_by_user_id = actor.id
    row.reason = reason or row.reason
    row.dedupe_key = None
    db.flush()
    return row


def relationship_payload(row: m.EntityRelationship) -> dict:
    return {
        "id": row.id,
        "organization_id": row.organization_id,
        "agency_id": row.agency_id,
        "subject_type": row.subject_type,
        "subject_id": row.subject_id,
        "relationship_type": row.relationship_type,
        "target_type": row.target_type,
        "target_id": row.target_id,
        "scope_type": row.scope_type,
        "scope_id": row.scope_id,
        "status": row.status,
        "source_type": row.source_type,
        "source_id": row.source_id,
        "consent_id": row.consent_id,
        "created_by_user_id": row.created_by_user_id,
        "revoked_by_user_id": row.revoked_by_user_id,
        "valid_from": row.valid_from.isoformat() if row.valid_from else None,
        "valid_until": row.valid_until.isoformat() if row.valid_until else None,
        "revoked_at": row.revoked_at.isoformat() if row.revoked_at else None,
        "reason": row.reason,
        "metadata_json": row.metadata_json or {},
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }
