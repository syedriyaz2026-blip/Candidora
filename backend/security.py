import hashlib
import json
import secrets
from datetime import timedelta
from typing import Optional, Set

import jwt
from cryptography.fernet import Fernet
from fastapi import Depends, HTTPException, Request
from pwdlib import PasswordHash
from sqlalchemy import func, select
from sqlalchemy.orm import Session as DBSession

from backend.config import settings
from backend.db import get_db
from backend.models import (
    Agency,
    AgencyMember,
    Audit,
    AuthAttempt,
    Organization,
    Session,
    SystemRole,
    SystemSetting,
    User,
    utcnow,
)
from backend.organization_profile import profile_metadata
from backend.rbac import (
    can_access_agency,
    can_access_organization,
    get_user_permissions,
    user_has_permission,
    user_has_role,
    user_has_scoped_permission,
)

password_hasher = PasswordHash.recommended()
TOKEN_ISSUER = "job-agent"
TOKEN_AUDIENCE = "job-agent-auth"


def recovery_digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


DUMMY_HASH = password_hasher.hash("not-a-real-user-password")


def encrypt(value: dict | bytes) -> str:
    raw = value if isinstance(value, bytes) else json.dumps(value).encode()
    return Fernet(settings().encryption_key.encode()).encrypt(raw).decode()


def decrypt(value: str) -> bytes:
    return Fernet(settings().encryption_key.encode()).decrypt(value.encode())


def audit(db, user_id, action, target_id, **detail):
    """Append an audit event with a tamper-evident hash link.

    Existing callers can continue passing arbitrary JSON detail. Governance
    fields are promoted to first-class columns so audit search and evidence
    export do not need to interpret unstructured payloads.
    """
    column_fields = {
        "organization_id",
        "agency_id",
        "ip_address",
        "user_agent",
        "request_id",
        "reason",
        "approval_reference",
        "previous_value",
        "new_value",
    }
    promoted = {key: detail.pop(key) for key in list(detail) if key in column_fields}
    previous = db.scalar(
        select(Audit).where(Audit.event_hash.is_not(None)).order_by(Audit.created_at.desc(), Audit.id.desc())
    )
    previous_hash = previous.event_hash if previous else None
    created_at = utcnow()
    stored_detail = {**detail}
    if promoted:
        stored_detail["_audit_context"] = promoted
    payload = {
        "created_at": created_at.isoformat(),
        "user_id": str(user_id),
        "action": action,
        "target_id": str(target_id),
        "detail": stored_detail,
        "previous_hash": previous_hash,
    }
    event_hash = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode()
    ).hexdigest()
    db.add(
        Audit(
            user_id=user_id,
            action=action,
            target_id=str(target_id),
            detail=stored_detail,
            created_at=created_at,
            previous_hash=previous_hash,
            event_hash=event_hash,
            **promoted,
        )
    )


def check_auth_rate(db, request, identity: str | None = None):
    key = hashlib.sha256((request.client.host if request.client else "local").encode()).hexdigest()
    since = utcnow() - timedelta(minutes=15)
    count = db.scalar(
        select(func.count()).select_from(AuthAttempt).where(AuthAttempt.key == key, AuthAttempt.created_at > since)
    )
    if count >= 20:
        raise HTTPException(429, "Too many authentication attempts. Try again in 15 minutes.")
    db.add(AuthAttempt(key=key))
    if identity:
        identity_key = hashlib.sha256(("identity:" + identity.casefold().strip()).encode()).hexdigest()
        identity_count = db.scalar(
            select(func.count())
            .select_from(AuthAttempt)
            .where(AuthAttempt.key == identity_key, AuthAttempt.created_at > since)
        )
        if identity_count >= 10:
            raise HTTPException(429, "Too many authentication attempts. Try again later.")
        db.add(AuthAttempt(key=identity_key))
    db.commit()


def make_session(db, user, response):
    now = utcnow()
    expires = now + timedelta(hours=settings().session_hours)
    session = Session(user_id=user.id, csrf=secrets.token_urlsafe(32), expires_at=expires, last_activity_at=now)
    db.add(session)
    db.flush()
    token = jwt.encode(
        {"sub": user.id, "sid": session.id, "exp": expires, "iss": "job-agent", "aud": "job-agent-ui"},
        settings().jwt_secret,
        algorithm="HS256",
    )
    response.set_cookie(
        "jobagent_session",
        token,
        httponly=True,
        secure=settings().cookie_secure,
        samesite="strict",
        max_age=settings().session_hours * 3600,
        path="/api",
    )
    return session


def current_user(request: Request, db: DBSession = Depends(get_db)) -> User:
    token = request.cookies.get("jobagent_session")
    try:
        payload = jwt.decode(
            token,
            settings().jwt_secret,
            algorithms=["HS256"],
            issuer="job-agent",
            audience="job-agent-ui",
            options={"require": ["sub", "sid", "exp"]},
        )
        session = db.get(Session, payload["sid"])
        now = utcnow()
        idle_deadline = now - timedelta(minutes=settings().session_idle_minutes)
        if not session or session.revoked or session.expires_at <= now or session.user_id != payload["sub"]:
            raise ValueError("Expired session")
        if session.last_activity_at and session.last_activity_at <= idle_deadline:
            session.revoked = True
            db.commit()
            raise ValueError("Idle session expired")
        user = db.get(User, session.user_id)
        if not user or not user.active:
            raise ValueError("Inactive account")
    except (jwt.PyJWTError, ValueError, TypeError, KeyError):
        raise HTTPException(401, "Please sign in") from None
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        csrf = request.headers.get("x-csrf-token", "")
        if not secrets.compare_digest(csrf, session.csrf):
            raise HTTPException(403, "Invalid CSRF token")
    request.state.session = session
    # Refresh activity without extending the absolute expiry. Throttle writes
    # so normal polling does not turn every request into a database write.
    if not session.last_activity_at or session.last_activity_at <= now - timedelta(minutes=1):
        session.last_activity_at = now
        db.commit()
    return user


def require_permission(permission: str):
    def dependency(user: User = Depends(current_user), db: DBSession = Depends(get_db)) -> User:
        if not user_has_permission(db, user.id, permission):
            raise HTTPException(403, f"Permission required: {permission}")
        platform_roles = {
            "admin",
            "super_admin",
            "platform_operations_admin",
            "security_admin",
            "billing_admin",
            "support_admin",
        }
        if settings().require_admin_mfa and any(user_has_role(db, user.id, role) for role in platform_roles):
            mfa_setting = db.scalar(
                select(SystemSetting).where(SystemSetting.user_id == user.id, SystemSetting.key == "mfa")
            )
            if not mfa_setting or not mfa_setting.value.get("enabled"):
                raise HTTPException(403, "MFA must be enabled for administrator access")
        return user

    return dependency


def require_any_permission(permissions: list[str]):
    def dependency(user: User = Depends(current_user), db: DBSession = Depends(get_db)) -> User:
        if not any(user_has_permission(db, user.id, p) for p in permissions):
            raise HTTPException(403, f"One of these permissions required: {', '.join(permissions)}")
        return user

    return dependency


def require_role(role_name: str):
    def dependency(user: User = Depends(current_user), db: DBSession = Depends(get_db)) -> User:
        if not user_has_role(db, user.id, role_name):
            raise HTTPException(403, f"Role required: {role_name}")
        return user

    return dependency


def super_admin_user(user: User = Depends(current_user), db: DBSession = Depends(get_db)):
    # Authorization is derived only from the audited RBAC assignments.  The
    # legacy User.is_admin flag is intentionally not accepted as a privilege
    # boundary because it has no scope, expiry, or assignment audit trail.
    if not user_has_role(db, user.id, "super_admin"):
        raise HTTPException(403, "Super administrator access required")
    if settings().require_admin_mfa:
        mfa_setting = db.scalar(
            select(SystemSetting).where(SystemSetting.user_id == user.id, SystemSetting.key == "mfa")
        )
        if not mfa_setting or not mfa_setting.value.get("enabled"):
            raise HTTPException(403, "MFA must be enabled for administrator access")
    return user


def admin_user(user: User = Depends(current_user), db: DBSession = Depends(get_db)):
    if not (user_has_role(db, user.id, "admin") or user_has_role(db, user.id, "super_admin")):
        raise HTTPException(403, "Administrator access required")
    if settings().require_admin_mfa:
        mfa_setting = db.scalar(
            select(SystemSetting).where(SystemSetting.user_id == user.id, SystemSetting.key == "mfa")
        )
        if not mfa_setting or not mfa_setting.value.get("enabled"):
            raise HTTPException(403, "MFA must be enabled for administrator access")
    return user


def company_user(user: User = Depends(current_user), db: DBSession = Depends(get_db)):
    if not (
        user_has_role(db, user.id, "company_user")
        or user_has_role(db, user.id, "company_admin")
        or user_has_role(db, user.id, "hr_admin")
        or user_has_role(db, user.id, "manager")
        or user_has_role(db, user.id, "admin")
        or user_has_role(db, user.id, "super_admin")
    ):
        raise HTTPException(403, "Company user access required")
    return user


def workspace_user(user: User = Depends(current_user), db: DBSession = Depends(get_db)):
    """Allow a candidate to use only their own workspace resources.

    Candidate-owned resources enforce ownership at the endpoint layer; company
    and admin roles remain supported for existing workspace accounts.
    """
    if not (
        user.account_type == "candidate"
        or user_has_role(db, user.id, "candidate")
        or user_has_role(db, user.id, "company_user")
        or user_has_role(db, user.id, "company_admin")
        or user_has_role(db, user.id, "hr_admin")
        or user_has_role(db, user.id, "employee")
        or user_has_role(db, user.id, "admin")
        or user_has_role(db, user.id, "super_admin")
    ):
        raise HTTPException(403, "Workspace access required")
    return user


def agency_user(user: User = Depends(current_user), db: DBSession = Depends(get_db)):
    if not (
        user_has_role(db, user.id, "agency_user")
        or user_has_role(db, user.id, "agency_admin")
        or user_has_role(db, user.id, "agency_recruiter")
        or user_has_role(db, user.id, "admin")
        or user_has_role(db, user.id, "super_admin")
    ):
        raise HTTPException(403, "Agency user access required")
    return user


def verified_agency_user(user: User = Depends(current_user), db: DBSession = Depends(get_db)):
    if not (
        user_has_role(db, user.id, "agency_user")
        or user_has_role(db, user.id, "agency_admin")
        or user_has_role(db, user.id, "agency_recruiter")
        or user_has_role(db, user.id, "admin")
        or user_has_role(db, user.id, "super_admin")
    ):
        raise HTTPException(403, "Agency access required")
    membership = db.scalar(
        select(AgencyMember)
        .where(
            AgencyMember.user_id == user.id,
            AgencyMember.active.is_(True),
        )
        .order_by(AgencyMember.created_at, AgencyMember.id)
    )
    if not membership:
        raise HTTPException(403, "Agency membership required for this action")
    agency = db.get(Agency, membership.agency_id)
    if not agency or agency.status not in {"VERIFIED", "APPROVED", "ACTIVE"}:
        raise HTTPException(403, "Agency verification is required for this action")
    return user


def agency_membership(db, user: User, agency_id: str | None = None, roles: set[str] | None = None):
    statement = select(AgencyMember).where(AgencyMember.user_id == user.id, AgencyMember.active.is_(True))
    if agency_id:
        statement = statement.where(AgencyMember.agency_id == agency_id)
    membership = db.scalar(statement.order_by(AgencyMember.created_at, AgencyMember.id))
    if not membership or (roles and membership.role not in roles):
        raise HTTPException(403, "You are not authorized for this agency")
    agency = db.get(Agency, membership.agency_id)
    if not agency or agency.status not in {"VERIFIED", "APPROVED", "ACTIVE"}:
        raise HTTPException(403, "Agency verification is required for this action")
    return membership


def require_organization_access(organization_id: str):
    def dependency(user: User = Depends(current_user), db: DBSession = Depends(get_db)) -> User:
        if not can_access_organization(db, user.id, organization_id):
            raise HTTPException(403, "Access denied to this organization")
        return user

    return dependency


def require_agency_access(agency_id: str):
    def dependency(user: User = Depends(current_user), db: DBSession = Depends(get_db)) -> User:
        if not can_access_agency(db, user.id, agency_id):
            raise HTTPException(403, "Access denied to this agency")
        return user

    return dependency


def require_organization_permission(permission: str):
    """Require a permission together with an organization-scoped assignment."""

    def dependency(user: User = Depends(current_user), db: DBSession = Depends(get_db)) -> User:
        if not user.organization_id:
            raise HTTPException(403, "Organization access is required")
        if not user_has_scoped_permission(db, user.id, permission, "organization", user.organization_id):
            raise HTTPException(403, f"Organization-scoped permission required: {permission}")
        return user

    return dependency


def owned(db, model, object_id, user_id):
    record = db.scalar(select(model).where(model.id == object_id, model.user_id == user_id))
    if record is None:
        raise HTTPException(404, "Record not found")
    return record


def public(record):
    if record is None:
        return None
    hidden = {
        "password_hash",
        "is_admin",
        "encrypted_secret",
        "encrypted_verifier",
        "state_hash",
        "storage_key",
        "csrf",
        "user_id",
        "owner_user_id",
        "agency_id",
        "secret",
        "token_hash",
        "access_token",
        "refresh_token",
        "secret",
        "headers",
        "payment_method_id",
    }
    result = {}
    for attribute in record.__mapper__.column_attrs:
        column = attribute.columns[0]
        if column.name in hidden or attribute.key in hidden:
            continue
        result[column.name] = getattr(record, attribute.key)
    if isinstance(record, Organization):
        result["org_metadata"] = profile_metadata(record.org_metadata)
    if isinstance(record, User):
        role_name = "candidate"
        if record.primary_role_id:
            role = db_get_role(record.primary_role_id)
            if role:
                role_name = role.name
        result["role"] = role_name
        if role_name == "employee":
            result["portal"] = "employee"
        elif role_name in {"agency_user", "agency_admin", "agency_recruiter"}:
            result["portal"] = "agency"
        elif role_name in {"company_user", "company_admin", "hr_admin", "manager"}:
            result["portal"] = "company"
        elif role_name in {"admin", "super_admin"}:
            result["portal"] = "admin"
        else:
            result["portal"] = "candidate"
    return result


def db_get_role(role_id: str) -> Optional[SystemRole]:
    from backend.db import SessionLocal

    with SessionLocal() as db:
        return db.get(SystemRole, role_id)


def get_user_effective_permissions(user: User, db: DBSession) -> Set[str]:
    return get_user_permissions(db, user.id)
