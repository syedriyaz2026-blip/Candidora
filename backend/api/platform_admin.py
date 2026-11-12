"""Governed administration APIs.

This router is deliberately separate from the legacy administration shell.
Each endpoint declares a domain permission, applies tenant scope checks, and
leaves an auditable record for state-changing operations.
"""

from datetime import datetime
from typing import Optional

import redis
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select, text, update

from backend import models as m
from backend import retention, storage_manifest
from backend.config import settings
from backend.db import get_db
from backend.platform_governance import record_security_event, verify_security_event_chain
from backend.rbac import (
    can_access_agency,
    can_access_organization,
    get_admin_scopes,
    user_has_role,
)
from backend.security import audit, public, require_any_permission, require_permission
from backend.subscription_service import SubscriptionService

router = APIRouter(prefix="/api/admin", tags=["Platform Administration"])

USER_STATUSES = {
    "REGISTERED",
    "EMAIL_UNVERIFIED",
    "ACTIVE",
    "SUSPENDED",
    "DEACTIVATED",
    "LOCKED",
    "DELETED",
    "RETAINED_FOR_LEGAL_REASON",
}
USER_TRANSITIONS = {
    "REGISTERED": {"EMAIL_UNVERIFIED", "ACTIVE", "SUSPENDED", "DEACTIVATED"},
    "EMAIL_UNVERIFIED": {"ACTIVE", "SUSPENDED", "DEACTIVATED"},
    "ACTIVE": {"SUSPENDED", "DEACTIVATED", "LOCKED", "RETAINED_FOR_LEGAL_REASON"},
    "SUSPENDED": {"ACTIVE", "DEACTIVATED", "LOCKED", "RETAINED_FOR_LEGAL_REASON"},
    "DEACTIVATED": {"ACTIVE", "DELETED", "RETAINED_FOR_LEGAL_REASON"},
    "LOCKED": {"ACTIVE", "SUSPENDED", "DEACTIVATED"},
    "RETAINED_FOR_LEGAL_REASON": {"ACTIVE", "DELETED"},
    "DELETED": set(),
}
ORG_STATUSES = {"REGISTERED", "PENDING_APPROVAL", "ACTIVE", "SUSPENDED", "DISABLED", "CLOSED"}
ORG_TRANSITIONS = {
    "REGISTERED": {"PENDING_APPROVAL", "ACTIVE", "SUSPENDED", "CLOSED"},
    "PENDING_APPROVAL": {"ACTIVE", "SUSPENDED", "DISABLED", "CLOSED"},
    "ACTIVE": {"SUSPENDED", "DISABLED", "CLOSED"},
    "SUSPENDED": {"ACTIVE", "DISABLED", "CLOSED"},
    "DISABLED": {"ACTIVE", "CLOSED"},
    "CLOSED": set(),
}
AGENCY_STATUSES = {"PENDING", "VERIFIED", "SUSPENDED", "DISABLED", "CLOSED", "REJECTED", "REACTIVATION_PENDING"}
AGENCY_TRANSITIONS = {
    "PENDING": {"VERIFIED", "REJECTED", "SUSPENDED", "DISABLED"},
    "VERIFIED": {"SUSPENDED", "DISABLED", "CLOSED"},
    "SUSPENDED": {"VERIFIED", "DISABLED", "CLOSED", "REACTIVATION_PENDING"},
    "DISABLED": {"REACTIVATION_PENDING", "CLOSED"},
    "REACTIVATION_PENDING": {"VERIFIED", "REJECTED", "SUSPENDED"},
    "REJECTED": {"REACTIVATION_PENDING", "CLOSED"},
    "CLOSED": set(),
}


class LifecycleDecision(BaseModel):
    status: str = Field(min_length=2, max_length=40)
    reason: str = Field(default="", max_length=500)
    approval_reference: str | None = Field(default=None, max_length=120)


class AgencyModerationDecision(LifecycleDecision):
    documents_reviewed: list[str] = Field(default_factory=list, max_length=100)
    next_review_at: datetime | None = None


class SecurityEventInput(BaseModel):
    event_type: str = Field(min_length=2, max_length=80)
    severity: str = Field(default="INFO", pattern=r"^(INFO|LOW|MEDIUM|HIGH|CRITICAL)$")
    target_type: str | None = Field(default=None, max_length=40)
    target_id: str | None = Field(default=None, max_length=100)
    organization_id: str | None = None
    agency_id: str | None = None
    action_taken: str = Field(default="", max_length=500)
    investigation_notes: str = Field(default="", max_length=2000)


class SecurityResolutionInput(BaseModel):
    status: str = Field(pattern=r"^(OPEN|INVESTIGATING|CONTAINED|RESOLVED|DISMISSED)$")
    action_taken: str = Field(default="", max_length=500)
    notes: str = Field(default="", max_length=2000)


class UsageEventInput(BaseModel):
    subscriber_type: str = Field(pattern=r"^(organization|agency|user)$")
    subscriber_id: str
    feature: str = Field(min_length=1, max_length=80)
    quantity: int = Field(default=1, ge=1)
    idempotency_key: str = Field(min_length=1, max_length=180)
    source_action: str = Field(default="", max_length=120)


class NotificationPreferencesInput(BaseModel):
    categories: dict[str, dict[str, bool]] = Field(default_factory=dict)
    quiet_hours_start: str | None = None
    quiet_hours_end: str | None = None


class RetentionPolicyInput(BaseModel):
    data_category: str = Field(min_length=2, max_length=50, pattern=r"^[a-z][a-z0-9_.-]*$")
    retention_days: int = Field(ge=30, le=3650)
    auto_delete: bool = True
    legal_hold_exempt: bool = False
    description: str = Field(default="", max_length=1000)


class AdminConsentInput(BaseModel):
    purpose: str = Field(min_length=2, max_length=80)
    data_category: str = Field(min_length=2, max_length=80)
    version: str = Field(min_length=1, max_length=40)
    source: str = Field(default="admin", max_length=40)
    organization_id: str | None = None
    agency_id: str | None = None
    job_id: str | None = None
    expires_at: datetime | None = None


class WorkflowReviewInput(BaseModel):
    status: str = Field(pattern=r"^(UNDER_REVIEW|APPROVED|REJECTED|ACTIVE|PAUSED|DEPRECATED|ARCHIVED)$")
    reason: str = Field(default="", max_length=1000)
    test_mode: bool | None = None
    timeout_seconds: int | None = Field(default=None, ge=1, le=86400)
    retry_policy: dict | None = None
    error_policy: dict | None = None


def _has_role(db, user, role: str) -> bool:
    return user_has_role(db, user.id, role)


def _is_super(db, user) -> bool:
    return _has_role(db, user, "super_admin")


def _require_global_maintenance(db, user):
    # These services enumerate the whole platform; a domain permission or an
    # AdminScope grant must never be interpreted as global authority.
    if not _is_super(db, user):
        raise HTTPException(403, "Super administrator required for platform-wide maintenance")


def _org_ids(db, user) -> set[str]:
    result = {user.organization_id} if user.organization_id else set()
    result.update(scope.scope_id for scope in get_admin_scopes(db, user.id) if scope.scope_type == "organization")
    return {value for value in result if value}


def _agency_ids(db, user) -> set[str]:
    result = set(
        db.scalars(
            select(m.AgencyMember.agency_id).where(m.AgencyMember.user_id == user.id, m.AgencyMember.active.is_(True))
        ).all()
    )
    result.update(scope.scope_id for scope in get_admin_scopes(db, user.id) if scope.scope_type == "agency")
    return {value for value in result if value}


def _operation_jobs_query(db, user):
    """Use the same organization ownership boundary for lists and mutations."""
    query = select(m.Task)
    if not _is_super(db, user):
        query = query.where(m.Task.user_id.in_(select(m.User.id).where(m.User.organization_id.in_(_org_ids(db, user)))))
    return query


def _target_user_access(db, actor, target) -> bool:
    if _is_super(db, actor) or actor.id == target.id:
        return True
    if target.organization_id and target.organization_id in _org_ids(db, actor):
        return True
    target_agencies = set(
        db.scalars(
            select(m.AgencyMember.agency_id).where(m.AgencyMember.user_id == target.id, m.AgencyMember.active.is_(True))
        ).all()
    )
    return bool(target_agencies & _agency_ids(db, actor))


def _require_target_user(db, actor, user_id: str):
    target = db.get(m.User, user_id)
    if not target or not _target_user_access(db, actor, target):
        raise HTTPException(404, "User not found")
    return target


def _require_org(db, actor, organization_id: str):
    row = db.get(m.Organization, organization_id)
    if not row or not can_access_organization(db, actor.id, organization_id):
        raise HTTPException(404, "Organization not found")
    return row


def _require_agency(db, actor, agency_id: str):
    row = db.get(m.Agency, agency_id)
    if not row or not can_access_agency(db, actor.id, agency_id):
        raise HTTPException(404, "Agency not found")
    return row


def _event_access(db, actor, event) -> bool:
    if _is_super(db, actor):
        return True
    if event.organization_id and event.organization_id in _org_ids(db, actor):
        return True
    if event.agency_id and event.agency_id in _agency_ids(db, actor):
        return True
    return event.actor_user_id == actor.id


def _user_payload(db, row: m.User) -> dict:
    result = public(row)
    result["roles"] = [
        {
            "name": db.get(m.SystemRole, assignment.role_id).name if db.get(m.SystemRole, assignment.role_id) else None,
            "scope_type": assignment.scope_type,
            "scope_id": assignment.scope_id,
            "is_primary": assignment.is_primary,
        }
        for assignment in db.scalars(select(m.UserRole).where(m.UserRole.user_id == row.id)).all()
    ]
    result["active_sessions"] = (
        db.scalar(
            select(func.count()).select_from(m.Session).where(m.Session.user_id == row.id, m.Session.revoked.is_(False))
        )
        or 0
    )
    return result


@router.get("/platform/dashboard")
def platform_dashboard(
    user=Depends(require_any_permission(["operations.read", "security.read", "billing.read"])), db=Depends(get_db)
):
    """Return tenant-safe platform counters for the administration shell."""
    org_ids, agency_ids = _org_ids(db, user), _agency_ids(db, user)
    user_query = select(func.count()).select_from(m.User)
    if not _is_super(db, user):
        user_query = user_query.where(
            or_(
                m.User.organization_id.in_(org_ids),
                m.User.id.in_(select(m.AgencyMember.user_id).where(m.AgencyMember.agency_id.in_(agency_ids))),
            )
        )
    task_query = _operation_jobs_query(db, user).with_only_columns(m.Task.status, func.count()).group_by(m.Task.status)
    security_query = select(func.count()).select_from(m.SecurityEvent)
    if not _is_super(db, user):
        security_query = security_query.where(
            or_(
                m.SecurityEvent.organization_id.in_(org_ids),
                m.SecurityEvent.agency_id.in_(agency_ids),
                m.SecurityEvent.actor_user_id == user.id,
            )
        )
    audit_query = select(func.count()).select_from(m.Audit)
    if not _is_super(db, user):
        audit_query = audit_query.where(
            or_(m.Audit.organization_id.in_(org_ids), m.Audit.agency_id.in_(agency_ids), m.Audit.user_id == user.id)
        )
    return {
        "users": db.scalar(user_query) or 0,
        "organizations": db.scalar(
            select(func.count()).select_from(m.Organization).where(m.Organization.id.in_(org_ids))
        )
        if not _is_super(db, user)
        else db.scalar(select(func.count()).select_from(m.Organization)) or 0,
        "agencies": db.scalar(select(func.count()).select_from(m.Agency).where(m.Agency.id.in_(agency_ids)))
        if not _is_super(db, user)
        else db.scalar(select(func.count()).select_from(m.Agency)) or 0,
        "security_events": db.scalar(security_query) or 0,
        "tasks": {status: count for status, count in db.execute(task_query).all()},
        "audit_events": db.scalar(audit_query) or 0,
    }


@router.post("/users/{user_id}/lifecycle")
def change_user_lifecycle(
    user_id: str,
    data: LifecycleDecision,
    request: Request,
    user=Depends(require_any_permission(["users.update", "security.manage"])),
    db=Depends(get_db),
):
    target = _require_target_user(db, user, user_id)
    next_status = data.status.upper()
    current = target.account_status or ("ACTIVE" if target.active else "DEACTIVATED")
    if next_status not in USER_STATUSES:
        raise HTTPException(422, "Unsupported user lifecycle status")
    if next_status != current and next_status not in USER_TRANSITIONS.get(current, set()):
        raise HTTPException(409, f"Cannot transition user from {current} to {next_status}")
    if next_status == "RETAINED_FOR_LEGAL_REASON" and not data.reason.strip():
        raise HTTPException(422, "A reason is required for legal retention")
    target.account_status = next_status
    target.account_status_reason = data.reason
    target.active = next_status in {"REGISTERED", "EMAIL_UNVERIFIED", "ACTIVE"}
    if next_status == "RETAINED_FOR_LEGAL_REASON":
        target.retention_status = "LEGAL_HOLD"
    if next_status in {"DEACTIVATED", "DELETED", "SUSPENDED", "LOCKED", "RETAINED_FOR_LEGAL_REASON"}:
        db.execute(update(m.Session).where(m.Session.user_id == target.id).values(revoked=True))
    audit(
        db,
        user.id,
        "admin.user.lifecycle_changed",
        target.id,
        organization_id=target.organization_id,
        request_id=request.headers.get("x-request-id"),
        reason=data.reason,
        approval_reference=data.approval_reference,
        previous_value={"status": current},
        new_value={"status": next_status, "active": target.active},
    )
    db.commit()
    return _user_payload(db, target)


@router.post("/organizations/{organization_id}/lifecycle")
def change_organization_lifecycle(
    organization_id: str,
    data: LifecycleDecision,
    request: Request,
    user=Depends(require_any_permission(["organizations.update", "operations.manage"])),
    db=Depends(get_db),
):
    organization = _require_org(db, user, organization_id)
    next_status = data.status.upper()
    current = organization.status
    if next_status not in ORG_STATUSES:
        raise HTTPException(422, "Unsupported organization lifecycle status")
    if next_status != current and next_status not in ORG_TRANSITIONS.get(current, set()):
        raise HTTPException(409, f"Cannot transition organization from {current} to {next_status}")
    if organization.owner_user_id == user.id and not _is_super(db, user):
        raise HTTPException(403, "Organization owners cannot approve their own lifecycle transition")
    organization.status = next_status
    audit(
        db,
        user.id,
        "admin.organization.lifecycle_changed",
        organization.id,
        organization_id=organization.id,
        request_id=request.headers.get("x-request-id"),
        reason=data.reason,
        approval_reference=data.approval_reference,
        previous_value={"status": current},
        new_value={"status": next_status},
    )
    db.commit()
    return public(organization)


@router.post("/agencies/{agency_id}/moderation")
def moderate_agency(
    agency_id: str,
    data: AgencyModerationDecision,
    request: Request,
    user=Depends(require_any_permission(["agencies.verify", "operations.manage"])),
    db=Depends(get_db),
):
    agency = _require_agency(db, user, agency_id)
    next_status = data.status.upper()
    current = agency.status
    if next_status not in AGENCY_STATUSES:
        raise HTTPException(422, "Unsupported agency lifecycle status")
    if next_status != current and next_status not in AGENCY_TRANSITIONS.get(current, set()):
        raise HTTPException(409, f"Cannot transition agency from {current} to {next_status}")
    agency.status = next_status
    agency.reviewed_by = user.id
    agency.review_reason = data.reason
    agency.next_review_at = data.next_review_at
    agency.verification_info = {
        **(agency.verification_info or {}),
        "documents_reviewed": data.documents_reviewed,
        "last_decision_at": m.utcnow().isoformat(),
    }
    audit(
        db,
        user.id,
        "admin.agency.moderated",
        agency.id,
        agency_id=agency.id,
        request_id=request.headers.get("x-request-id"),
        reason=data.reason,
        previous_value={"status": current},
        new_value={"status": next_status, "documents_reviewed": data.documents_reviewed},
    )
    db.commit()
    return public(agency)


@router.get("/security/events")
def list_security_events(
    severity: Optional[str] = Query(None),
    event_type: Optional[str] = Query(None),
    resolution_status: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    user=Depends(require_permission("security.read")),
    db=Depends(get_db),
):
    query = select(m.SecurityEvent)
    if not _is_super(db, user):
        query = query.where(
            or_(
                m.SecurityEvent.organization_id.in_(_org_ids(db, user)),
                m.SecurityEvent.agency_id.in_(_agency_ids(db, user)),
                m.SecurityEvent.actor_user_id == user.id,
            )
        )
    if severity:
        query = query.where(m.SecurityEvent.severity == severity.upper())
    if event_type:
        query = query.where(m.SecurityEvent.event_type == event_type)
    if resolution_status:
        resolution_ids = select(m.SecurityEventResolution.event_id).where(
            m.SecurityEventResolution.status == resolution_status.upper()
        )
        query = query.where(
            m.SecurityEvent.id.in_(resolution_ids)
            if resolution_status.upper() != "OPEN"
            else m.SecurityEvent.id.not_in(select(m.SecurityEventResolution.event_id))
        )
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.scalars(
        query.order_by(m.SecurityEvent.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    items = []
    for row in rows:
        latest = db.scalar(
            select(m.SecurityEventResolution)
            .where(m.SecurityEventResolution.event_id == row.id)
            .order_by(m.SecurityEventResolution.created_at.desc())
        )
        item = public(row)
        item["effective_status"] = latest.status if latest else "OPEN"
        item["latest_resolution"] = public(latest) if latest else None
        items.append(item)
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.post("/security/events", status_code=201)
def create_security_event(
    data: SecurityEventInput,
    request: Request,
    user=Depends(require_permission("security.manage")),
    db=Depends(get_db),
):
    if data.organization_id:
        _require_org(db, user, data.organization_id)
    if data.agency_id:
        _require_agency(db, user, data.agency_id)
    row = record_security_event(
        db,
        event_type=data.event_type,
        severity=data.severity,
        actor_user_id=user.id,
        target_type=data.target_type,
        target_id=data.target_id,
        organization_id=data.organization_id,
        agency_id=data.agency_id,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent", "")[:300],
        request_id=request.headers.get("x-request-id"),
        action_taken=data.action_taken,
        investigation_notes=data.investigation_notes,
    )
    audit(db, user.id, "security.event.created", row.id, organization_id=data.organization_id, agency_id=data.agency_id)
    db.commit()
    return public(row)


@router.post("/security/events/{event_id}/resolution")
def resolve_security_event(
    event_id: str,
    data: SecurityResolutionInput,
    user=Depends(require_permission("security.manage")),
    db=Depends(get_db),
):
    event = db.get(m.SecurityEvent, event_id)
    if not event or not _event_access(db, user, event):
        raise HTTPException(404, "Security event not found")
    resolution = m.SecurityEventResolution(
        event_id=event.id,
        actor_user_id=user.id,
        status=data.status,
        action_taken=data.action_taken,
        notes=data.notes,
    )
    db.add(resolution)
    audit(
        db,
        user.id,
        "security.event.resolved",
        event.id,
        organization_id=event.organization_id,
        reason=data.notes,
        new_value={"status": data.status},
    )
    db.commit()
    return {"event_id": event.id, "resolution": public(resolution)}


@router.get("/security/events/integrity")
def security_event_integrity(user=Depends(require_permission("security.read")), db=Depends(get_db)):
    return verify_security_event_chain(db) if _is_super(db, user) else {"valid": True, "checked": 0, "failures": []}


@router.post("/security/users/{user_id}/sessions/revoke")
def revoke_user_sessions(user_id: str, user=Depends(require_permission("sessions.manage")), db=Depends(get_db)):
    target = _require_target_user(db, user, user_id)
    changed = (
        db.execute(
            update(m.Session).where(m.Session.user_id == target.id, m.Session.revoked.is_(False)).values(revoked=True)
        ).rowcount
        or 0
    )
    audit(
        db,
        user.id,
        "security.sessions.revoked",
        target.id,
        organization_id=target.organization_id,
        new_value={"count": changed},
    )
    db.commit()
    return {"ok": True, "user_id": target.id, "sessions_revoked": changed}


@router.get("/audit/integrity")
def audit_integrity(user=Depends(require_permission("audit.read")), db=Depends(get_db)):
    rows = db.scalars(
        select(m.Audit).where(m.Audit.event_hash.is_not(None)).order_by(m.Audit.created_at, m.Audit.id)
    ).all()
    previous_hash = None
    failures = []
    import hashlib
    import json

    for row in rows:
        payload = {
            "created_at": row.created_at.isoformat(),
            "user_id": row.user_id,
            "action": row.action,
            "target_id": row.target_id,
            "detail": row.detail,
            "previous_hash": previous_hash,
        }
        expected = hashlib.sha256(
            json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode()
        ).hexdigest()
        if row.previous_hash != previous_hash or row.event_hash != expected:
            failures.append(row.id)
        previous_hash = row.event_hash
    return {"valid": not failures, "checked": len(rows), "failures": failures}


@router.get("/usage/entitlements/{subscriber_type}/{subscriber_id}")
def get_entitlements(
    subscriber_type: str, subscriber_id: str, user=Depends(require_permission("usage.read")), db=Depends(get_db)
):
    if subscriber_type not in {"organization", "agency", "user"}:
        raise HTTPException(422, "Unsupported subscriber type")
    if not _is_super(db, user) and not (
        (subscriber_type == "organization" and can_access_organization(db, user.id, subscriber_id))
        or (subscriber_type == "agency" and can_access_agency(db, user.id, subscriber_id))
        or (subscriber_type == "user" and subscriber_id == user.id)
    ):
        raise HTTPException(404, "Subscriber not found")
    return SubscriptionService.get_subscription_status(db, subscriber_type, subscriber_id)


@router.post("/usage/events", status_code=201)
def record_entitlement_usage(
    data: UsageEventInput, user=Depends(require_permission("usage.manage")), db=Depends(get_db)
):
    if not _is_super(db, user) and not (
        (data.subscriber_type == "organization" and can_access_organization(db, user.id, data.subscriber_id))
        or (data.subscriber_type == "agency" and can_access_agency(db, user.id, data.subscriber_id))
        or (data.subscriber_type == "user" and data.subscriber_id == user.id)
    ):
        raise HTTPException(404, "Subscriber not found")
    result = SubscriptionService.consume_allotment_idempotent(
        db,
        data.subscriber_type,
        data.subscriber_id,
        data.feature,
        data.quantity,
        data.idempotency_key,
        data.source_action,
    )
    if not result["ok"]:
        raise HTTPException(409, "Insufficient entitlement or subscriber not found")
    return result


@router.get("/notifications/preferences/{user_id}")
def get_notification_preferences(
    user_id: str, user=Depends(require_permission("notifications.read")), db=Depends(get_db)
):
    target = _require_target_user(db, user, user_id)
    row = db.scalar(
        select(m.SystemSetting).where(m.SystemSetting.user_id == target.id, m.SystemSetting.key == "preferences")
    )
    values = row.value if row else {}
    return {
        "user_id": target.id,
        "categories": values.get("notification_categories", {}),
        "quiet_hours_start": values.get("quiet_hours_start"),
        "quiet_hours_end": values.get("quiet_hours_end"),
    }


@router.put("/notifications/preferences/{user_id}")
def save_notification_preferences(
    user_id: str,
    data: NotificationPreferencesInput,
    user=Depends(require_permission("notifications.manage")),
    db=Depends(get_db),
):
    target = _require_target_user(db, user, user_id)
    row = db.scalar(
        select(m.SystemSetting).where(m.SystemSetting.user_id == target.id, m.SystemSetting.key == "preferences")
    )
    if not row:
        row = m.SystemSetting(user_id=target.id, key="preferences", value={})
        db.add(row)
    categories = data.categories
    security = categories.setdefault("security", {})
    if not any(security.values()):
        security["in_app"] = True
        security["mandatory"] = True
    row.value = {
        **(row.value or {}),
        "notification_categories": categories,
        "quiet_hours_start": data.quiet_hours_start,
        "quiet_hours_end": data.quiet_hours_end,
    }
    audit(
        db,
        user.id,
        "admin.notification_preferences.updated",
        target.id,
        organization_id=target.organization_id,
        new_value={"categories": categories},
    )
    db.commit()
    return {
        "user_id": target.id,
        "categories": categories,
        "quiet_hours_start": data.quiet_hours_start,
        "quiet_hours_end": data.quiet_hours_end,
    }


@router.get("/privacy/retention-policies")
def list_retention_policies(
    organization_id: str | None = None, user=Depends(require_permission("retention.read")), db=Depends(get_db)
):
    if organization_id:
        _require_org(db, user, organization_id)
    query = select(m.RetentionPolicy).order_by(m.RetentionPolicy.data_category)
    if organization_id:
        query = query.where(
            or_(m.RetentionPolicy.organization_id == organization_id, m.RetentionPolicy.organization_id.is_(None))
        )
    elif not _is_super(db, user):
        query = query.where(
            or_(m.RetentionPolicy.organization_id.in_(_org_ids(db, user)), m.RetentionPolicy.organization_id.is_(None))
        )
    return {"items": [public(row) for row in db.scalars(query).all()]}


@router.get("/privacy/consents/{user_id}")
def list_user_consents(user_id: str, user=Depends(require_permission("privacy.read")), db=Depends(get_db)):
    target = _require_target_user(db, user, user_id)
    rows = db.scalars(
        select(m.ConsentRecord).where(m.ConsentRecord.user_id == target.id).order_by(m.ConsentRecord.created_at.desc())
    ).all()
    return {"items": [public(row) for row in rows]}


@router.post("/privacy/consents/{user_id}", status_code=201)
def grant_user_consent(
    user_id: str, data: AdminConsentInput, user=Depends(require_permission("privacy.manage")), db=Depends(get_db)
):
    target = _require_target_user(db, user, user_id)
    if data.organization_id:
        _require_org(db, user, data.organization_id)
    if data.agency_id:
        _require_agency(db, user, data.agency_id)
    row = m.ConsentRecord(
        user_id=target.id,
        purpose=data.purpose,
        version=data.version,
        action="GRANTED",
        source=data.source,
        evidence={
            "data_category": data.data_category,
            "organization_id": data.organization_id,
            "agency_id": data.agency_id,
            "job_id": data.job_id,
            "expires_at": data.expires_at.isoformat() if data.expires_at else None,
        },
    )
    db.add(row)
    audit(
        db,
        user.id,
        "admin.consent.granted",
        target.id,
        organization_id=data.organization_id,
        agency_id=data.agency_id,
        new_value=row.evidence,
    )
    db.commit()
    return public(row)


@router.post("/privacy/consents/{user_id}/revoke", status_code=201)
def revoke_user_consent(
    user_id: str, data: AdminConsentInput, user=Depends(require_permission("privacy.manage")), db=Depends(get_db)
):
    target = _require_target_user(db, user, user_id)
    row = m.ConsentRecord(
        user_id=target.id,
        purpose=data.purpose,
        version=data.version,
        action="REVOKED",
        source=data.source,
        evidence={
            "data_category": data.data_category,
            "organization_id": data.organization_id,
            "agency_id": data.agency_id,
            "job_id": data.job_id,
        },
    )
    db.add(row)
    audit(
        db,
        user.id,
        "admin.consent.revoked",
        target.id,
        organization_id=data.organization_id,
        agency_id=data.agency_id,
        new_value=row.evidence,
    )
    db.commit()
    return public(row)


@router.put("/privacy/retention-policies/{data_category}")
def save_retention_policy(
    data_category: str,
    data: RetentionPolicyInput,
    user=Depends(require_permission("retention.manage")),
    db=Depends(get_db),
):
    if data_category != data.data_category:
        raise HTTPException(422, "Path and body data category must match")
    organization_id = user.organization_id if not _is_super(db, user) else None
    if not _is_super(db, user):
        if not organization_id:
            raise HTTPException(403, "An organization is required to manage a tenant retention policy")
        _require_org(db, user, organization_id)
    existing = db.scalar(
        select(m.RetentionPolicy).where(
            m.RetentionPolicy.organization_id == organization_id, m.RetentionPolicy.data_category == data_category
        )
    )
    if existing:
        for key, value in data.model_dump().items():
            setattr(existing, key, value)
        row = existing
    else:
        row = m.RetentionPolicy(organization_id=organization_id, **data.model_dump())
        db.add(row)
    audit(
        db,
        user.id,
        "admin.retention_policy.updated",
        data_category,
        organization_id=organization_id,
        new_value=data.model_dump(),
    )
    db.commit()
    return public(row)


@router.get("/privacy/retention-report")
def retention_report(user=Depends(require_permission("retention.read")), db=Depends(get_db)):
    """Return global eligibility only to operators authorized for global data."""
    _require_global_maintenance(db, user)
    return retention.report(db)


@router.post("/privacy/retention-sweep")
def retention_sweep(
    dry_run: bool = Query(default=True),
    user=Depends(require_permission("retention.manage")),
    db=Depends(get_db),
):
    """Preview or execute the complete local retention sweep."""
    _require_global_maintenance(db, user)
    if dry_run:
        return {"dry_run": True, "eligible": retention.report(db)}
    result = retention.purge_expired_data(db)
    audit(db, user.id, "admin.retention.sweep", user.id, new_value={key: len(value) for key, value in result.items()})
    db.commit()
    return {"dry_run": False, "deleted_or_redacted": result}


@router.get("/operations/jobs")
def list_operation_jobs(
    status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    user=Depends(require_permission("operations.read")),
    db=Depends(get_db),
):
    query = _operation_jobs_query(db, user)
    if status:
        query = query.where(m.Task.status == status.upper())
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.scalars(query.order_by(m.Task.created_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return {"items": [public(row) for row in rows], "total": total, "page": page, "page_size": page_size}


@router.post("/workflows/{workflow_id}/review")
def review_workflow(
    workflow_id: str,
    data: WorkflowReviewInput,
    user=Depends(require_permission("workflows.manage")),
    db=Depends(get_db),
):
    row = db.get(m.WorkflowDefinition, workflow_id)
    if not row or row.scope_type != "PLATFORM":
        raise HTTPException(404, "Workflow not found")
    next_status = data.status
    if next_status == "ACTIVE" and row.approval_status != "APPROVED":
        raise HTTPException(409, "Workflow must be approved before activation")
    if next_status == "APPROVED":
        row.approval_status = "APPROVED"
        row.policy = {**(row.policy or {}), "approved_by": user.id, "approved_at": m.utcnow().isoformat()}
    elif next_status == "REJECTED":
        row.approval_status = "REJECTED"
    elif next_status == "UNDER_REVIEW":
        row.approval_status = "UNDER_REVIEW"
    if data.test_mode is not None:
        row.test_mode = data.test_mode
    if data.timeout_seconds is not None:
        row.timeout_seconds = data.timeout_seconds
    if data.retry_policy is not None:
        row.retry_policy = data.retry_policy
    if data.error_policy is not None:
        row.error_policy = data.error_policy
    if next_status in {"ACTIVE", "PAUSED", "DEPRECATED", "ARCHIVED"}:
        row.status = next_status
    audit(
        db,
        user.id,
        "admin.workflow.reviewed",
        row.id,
        reason=data.reason,
        new_value={"status": next_status, "version": row.version},
    )
    db.commit()
    return public(row)


@router.post("/operations/jobs/{job_id}/retry")
def retry_operation_job(job_id: str, user=Depends(require_permission("operations.manage")), db=Depends(get_db)):
    query = _operation_jobs_query(db, user).where(m.Task.id == job_id)
    row = db.scalar(query)
    if not row:
        raise HTTPException(404, "Job not found")
    # A worker may claim a RETRY task after the read. Do not overwrite its
    # RUNNING state or revive a concurrently cancelled/completed job.
    changed = db.execute(
        update(m.Task)
        .where(query.whereclause, m.Task.status.in_(["FAILED", "DEAD", "RETRY"]))
        .values(status="RETRY", error=None, available_at=m.utcnow(), lease_until=None, completed_at=None)
    )
    if not changed.rowcount:
        db.rollback()
        raise HTTPException(409, "Only failed or retryable jobs can be retried")
    audit(db, user.id, "admin.job.retried", row.id, new_value={"status": "RETRY"})
    db.commit()
    db.refresh(row)
    return public(row)


@router.post("/operations/jobs/{job_id}/cancel")
def cancel_operation_job(job_id: str, user=Depends(require_permission("operations.manage")), db=Depends(get_db)):
    query = _operation_jobs_query(db, user).where(m.Task.id == job_id)
    row = db.scalar(query)
    if not row:
        raise HTTPException(404, "Job not found")
    changed = db.execute(
        update(m.Task)
        .where(query.whereclause, m.Task.status.not_in(["COMPLETED", "CANCELLED"]))
        .values(status="CANCELLED")
    )
    if not changed.rowcount:
        db.rollback()
        raise HTTPException(409, "Job is already terminal")
    audit(db, user.id, "admin.job.cancelled", row.id, new_value={"status": "CANCELLED"})
    db.commit()
    db.refresh(row)
    return public(row)


@router.get("/operations/health")
def operations_health(user=Depends(require_permission("operations.read")), db=Depends(get_db)):
    now = m.utcnow()
    cutoff = now.timestamp() - 90
    heartbeats = {row.service: row for row in db.scalars(select(m.Heartbeat)).all()}
    queue_query = _operation_jobs_query(db, user).with_only_columns(m.Task.status, func.count()).group_by(m.Task.status)
    queue = {status: count for status, count in db.execute(queue_query).all()}
    try:
        db.execute(text("SELECT 1"))
        database_status = "UP"
    except Exception:
        database_status = "UNAVAILABLE"
    try:
        client = redis.Redis.from_url(settings().redis_url, socket_connect_timeout=1, socket_timeout=1)
        client.ping()
        client.close()
        redis_status = "UP"
    except Exception:
        redis_status = "UNAVAILABLE"
    webhook_query = (
        select(func.count()).select_from(m.WebhookDelivery).where(m.WebhookDelivery.status.in_(["FAILED", "ABANDONED"]))
    )
    notification_query = (
        select(func.count()).select_from(m.NotificationDelivery).where(m.NotificationDelivery.status == "FAILED")
    )
    if not _is_super(db, user):
        org_ids, agency_ids = _org_ids(db, user), _agency_ids(db, user)
        webhook_query = webhook_query.where(
            or_(m.WebhookDelivery.organization_id.in_(org_ids), m.WebhookDelivery.agency_id.in_(agency_ids))
        )
        notification_query = notification_query.where(
            m.NotificationDelivery.notification_id.in_(
                select(m.Notification.id).where(
                    m.Notification.user_id.in_(select(m.User.id).where(m.User.organization_id.in_(org_ids)))
                )
            )
        )
    webhook_failures = db.scalar(webhook_query) or 0
    notification_failures = db.scalar(notification_query) or 0
    return {
        "api": "UP",
        "database": database_status,
        "storage": "UP" if settings().storage_path.is_dir() else "UNAVAILABLE",
        "redis": redis_status,
        "worker": "UP"
        if heartbeats.get("worker") and heartbeats["worker"].seen_at.timestamp() >= cutoff
        else "NO_RECENT_HEARTBEAT",
        "scheduler": "UP"
        if heartbeats.get("scheduler") and heartbeats["scheduler"].seen_at.timestamp() >= cutoff
        else "NO_RECENT_HEARTBEAT",
        "queue": queue,
        "failed_jobs": queue.get("FAILED", 0) + queue.get("DEAD", 0),
        "webhook_failures": webhook_failures,
        "notification_failures": notification_failures,
        "email": "CONFIGURED" if settings().smtp_host else "NOT_CONFIGURED",
        "payment_provider": "CONFIGURED" if getattr(settings(), "payment_provider", "") else "NOT_CONFIGURED",
        "migrations": "NOT_CHECKED",
        "backups": "NOT_CHECKED",
    }


@router.get("/operations/storage")
def storage_operations(user=Depends(require_permission("storage.read")), db=Depends(get_db)):
    is_super = _is_super(db, user)
    organization_ids = None if is_super else _org_ids(db, user)
    cleanup_query = select(m.StorageCleanup.status, func.count()).group_by(m.StorageCleanup.status)
    if not is_super:
        # Cleanup rows have no tenant ID. Only attributed keys can safely be
        # reported to tenant operators; unknown keys remain super-admin only.
        cleanup_query = cleanup_query.where(
            m.StorageCleanup.storage_key.in_(
                select(m.StorageManifest.storage_key).where(m.StorageManifest.organization_id.in_(organization_ids))
            )
        )
    cleanups = db.execute(cleanup_query).all()
    usage_bytes = None
    if is_super and settings().storage_backend == "local" and settings().storage_path.is_dir():
        usage_bytes = sum(path.stat().st_size for path in settings().storage_path.rglob("*") if path.is_file())
    manifest = storage_manifest.usage(db, organization_ids)
    return {
        "backend": settings().storage_backend,
        "usage_bytes": usage_bytes,
        "manifest_usage_bytes": manifest["bytes"],
        "manifest_objects": manifest["objects"],
        "manifest_by_category": manifest["by_category"],
        "cleanup": {status: count for status, count in cleanups},
    }


@router.post("/operations/storage/reconcile")
def reconcile_storage_manifests(
    dry_run: bool = Query(True),
    limit: int = Query(500, ge=1, le=5000),
    user=Depends(require_permission("storage.manage")),
    db=Depends(get_db),
):
    """Preview or backfill ownership manifests for referenced storage objects."""
    _require_global_maintenance(db, user)
    try:
        result = storage_manifest.reconcile(db, apply=not dry_run, limit=limit)
    except RuntimeError as error:
        raise HTTPException(503, str(error)) from error
    audit(
        db,
        user.id,
        "admin.storage.reconciled",
        user.id,
        new_value={"dry_run": dry_run, "counts": result["counts"]},
    )
    db.commit()
    return result
