import html as html_module
import re
import secrets
import time
from datetime import datetime
from typing import Optional

import jwt
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import func, or_, select, update

from backend import models as m
from backend import schemas as s
from backend.config import settings
from backend.db import get_db
from backend.organization_profile import replace_profile_metadata
from backend.rbac import (
    ROLE_PERMISSIONS,
    SYSTEM_ROLES,
    assign_role_to_user,
    can_access_agency,
    can_access_organization,
    get_admin_scopes,
    get_user_permissions,
    init_rbac,
    remove_admin_scope,
    remove_role_from_user,
    set_admin_scope,
    user_has_role,
)
from backend.security import (
    TOKEN_AUDIENCE,
    TOKEN_ISSUER,
    admin_user,
    audit,
    decrypt,
    encrypt,
    password_hasher,
    public,
    recovery_digest,
    require_permission,
    super_admin_user,
)
from backend.services import notify

router = APIRouter(prefix="/api/admin", tags=["Administration"])

PRIVILEGED_ROLES = {
    "super_admin",
    "admin",
    "platform_operations_admin",
    "security_admin",
    "billing_admin",
    "support_admin",
}
PLATFORM_ADMIN_ROLES = PRIVILEGED_ROLES
COMPANY_ROLES = {"company_admin", "hr_admin", "manager", "employee", "company_user"}
AGENCY_ROLES = {"agency_admin", "agency_recruiter", "agency_user"}


def _is_super_admin(db, user) -> bool:
    return user_has_role(db, user.id, "super_admin")


def _accessible_organization_ids(db, user) -> set[str]:
    organization_ids = {user.organization_id} if user.organization_id else set()
    if any(user_has_role(db, user.id, role) for role in PLATFORM_ADMIN_ROLES):
        organization_ids.update(
            scope.scope_id for scope in get_admin_scopes(db, user.id) if scope.scope_type == "organization"
        )
    return organization_ids


def _accessible_agency_ids(db, user) -> set[str]:
    agency_ids = {
        agency_id
        for agency_id in (
            db.scalars(
                select(m.AgencyMember.agency_id).where(
                    m.AgencyMember.user_id == user.id, m.AgencyMember.active.is_(True)
                )
            ).all()
        )
        if agency_id
    }
    if any(user_has_role(db, user.id, role) for role in PLATFORM_ADMIN_ROLES):
        agency_ids.update(scope.scope_id for scope in get_admin_scopes(db, user.id) if scope.scope_type == "agency")
    return agency_ids


def _user_accessible(db, actor, target) -> bool:
    if _is_super_admin(db, actor) or target.id == actor.id:
        return True
    if target.organization_id and target.organization_id in _accessible_organization_ids(db, actor):
        return True
    target_agencies = set(
        db.scalars(
            select(m.AgencyMember.agency_id).where(m.AgencyMember.user_id == target.id, m.AgencyMember.active.is_(True))
        ).all()
    )
    return bool(target_agencies & _accessible_agency_ids(db, actor))


def _require_user_access(db, actor, target):
    if not _user_accessible(db, actor, target):
        raise HTTPException(404, "User not found")


def _require_role_assignment(db, actor, role: str, scope_type: str | None = None, scope_id: str | None = None):
    if bool(scope_type) != bool(scope_id):
        raise HTTPException(422, "scope_type and scope_id must be provided together")
    if role in COMPANY_ROLES and scope_type not in {None, "organization"}:
        raise HTTPException(422, "Company roles can only use organization scopes")
    if role in AGENCY_ROLES and scope_type not in {None, "agency"}:
        raise HTTPException(422, "Agency roles can only use agency scopes")
    if _is_super_admin(db, actor):
        return
    if role in PLATFORM_ADMIN_ROLES:
        raise HTTPException(403, "Only a super administrator can assign platform administrator roles")
    if scope_type == "organization" and (not scope_id or not can_access_organization(db, actor.id, scope_id)):
        raise HTTPException(403, "Cannot assign a role for this organization")
    if scope_type == "agency" and (not scope_id or not can_access_agency(db, actor.id, scope_id)):
        raise HTTPException(403, "Cannot assign a role for this agency")
    if role in COMPANY_ROLES and not (
        user_has_role(db, actor.id, "company_admin") or user_has_role(db, actor.id, "admin")
    ):
        raise HTTPException(403, "Company administrator access required for this role")
    if role in AGENCY_ROLES and not (
        user_has_role(db, actor.id, "agency_admin") or user_has_role(db, actor.id, "admin")
    ):
        raise HTTPException(403, "Agency administrator access required for this role")


@router.post("/users/password-recovery-links")
def issue_password_recovery_links(data: dict, user=Depends(admin_user), db=Depends(get_db)):
    """Issue single-use local recovery links instead of exporting passwords."""
    user_ids = data.get("user_ids")
    if not isinstance(user_ids, list) or not user_ids or len(user_ids) > 100:
        raise HTTPException(422, "user_ids must contain 1 to 100 users")
    targets = db.scalars(
        select(m.User).where(m.User.id.in_(set(str(item) for item in user_ids)), m.User.active.is_(True))
    ).all()
    if len(targets) != len(set(str(item) for item in user_ids)) or any(
        not _user_accessible(db, user, target) for target in targets
    ):
        raise HTTPException(404, "One or more users were not found")
    issued = []
    for target in targets:
        token = jwt.encode(
            {
                "sub": target.id,
                "purpose": "password_recovery",
                "exp": int(time.time()) + 900,
                "nonce": secrets.token_urlsafe(16),
                "iss": TOKEN_ISSUER,
                "aud": TOKEN_AUDIENCE,
            },
            settings().jwt_secret,
            algorithm="HS256",
        )
        row = db.scalar(
            select(m.SystemSetting).where(
                m.SystemSetting.user_id == target.id, m.SystemSetting.key == "password_recovery"
            )
        )
        if not row:
            row = m.SystemSetting(user_id=target.id, key="password_recovery")
            db.add(row)
        row.value = {"digest": recovery_digest(token), "expires_at": time.time() + 900}
        notify(
            db,
            target.id,
            "Your Candidora password reset",
            "Use this single-use password reset link before it expires.",
            "/reset-password?token=" + token,
            "account",
        )
        audit(db, user.id, "admin.password_recovery.issued", target.id)
        issued.append({"user_id": target.id, "email": target.email, "expires_in_seconds": 900})
    db.commit()
    return {"items": issued, "local_only": True, "plaintext_passwords": False}


def _text_pdf(text: str) -> bytes:
    """Create a small valid PDF without a network/browser dependency."""
    lines = [
        html_module.unescape(re.sub(r"<[^>]+>", " ", text))
        .replace("\\", "\\\\")
        .replace("(", "\\(")
        .replace(")", "\\)")
    ]
    stream = "BT /F1 16 Tf 48 760 Td (" + lines[0][:180] + ") Tj ET"
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        f"<< /Length {len(stream.encode())} >>\nstream\n{stream}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    output = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for index, obj in enumerate(objects, 1):
        offsets.append(len(output))
        output.extend(f"{index} 0 obj\n{obj}\nendobj\n".encode())
    start = len(output)
    output.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    output.extend("".join(f"{offset:010d} 00000 n \n" for offset in offsets[1:]).encode())
    output.extend(f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n".encode())
    return bytes(output)


@router.post("/reports/html-to-pdf")
def generate_html_to_pdf(data: dict, user=Depends(admin_user)):
    content = str(data.get("html") or "")
    if not content.strip():
        raise HTTPException(400, "html is required")
    return Response(
        content=_text_pdf(content),
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="report.pdf"'},
    )


@router.post("/encryption/encrypt")
def encrypt_local_payload(data: dict, user=Depends(super_admin_user)):
    """Encrypt a JSON payload with the application's local Fernet key."""
    if not data:
        raise HTTPException(400, "Request body is required")
    return {"encrypted_data": encrypt(data), "local_only": True}


@router.post("/encryption/decrypt")
def decrypt_local_payload(data: dict, user=Depends(super_admin_user)):
    """Decrypt a payload previously produced by the local encryption endpoint."""
    import json

    token = str(data.get("encrypted_data") or "")
    if not token:
        raise HTTPException(400, "encrypted_data is required")
    try:
        value = json.loads(decrypt(token).decode("utf-8"))
    except Exception as error:
        raise HTTPException(400, "Encrypted data could not be decrypted") from error
    return {"payload": value, "local_only": True}


@router.get("/menu")
def admin_menu(user=Depends(admin_user), db=Depends(get_db)):
    """Return the local RBAC-derived admin menu instead of legacy menu tables."""
    permissions = sorted(get_user_permissions(db, user.id))
    modules = sorted({permission.split(".", 1)[0] for permission in permissions if "." in permission})
    organization = db.get(m.Organization, user.organization_id) if user.organization_id else None
    custom = (organization.org_metadata or {}).get("admin_menu", []) if organization else []
    return {
        "modules": [
            {
                "key": module,
                "label": module.replace("_", " ").title(),
                "permissions": [p for p in permissions if p.startswith(module + ".")],
            }
            for module in modules
        ],
        "custom_items": custom,
        "permissions": permissions,
        "local_only": True,
    }


@router.get("/menu-config")
def get_admin_menu_config(user=Depends(admin_user), db=Depends(get_db)):
    organization = db.get(m.Organization, user.organization_id)
    return {
        "items": ((organization.org_metadata or {}).get("admin_menu", []) if organization else []),
        "local_only": True,
    }


@router.put("/menu-config")
def save_admin_menu_config(data: dict, user=Depends(super_admin_user), db=Depends(get_db)):
    items = data.get("items")
    if not isinstance(items, list) or len(items) > 200:
        raise HTTPException(422, "items must be a list of at most 200 menu entries")
    for item in items:
        if (
            not isinstance(item, dict)
            or not str(item.get("key") or "").strip()
            or not str(item.get("label") or "").strip()
        ):
            raise HTTPException(422, "Each menu entry requires key and label")
    organization = db.get(m.Organization, user.organization_id)
    if not organization:
        raise HTTPException(404, "Organization not found")
    organization.org_metadata = {**(organization.org_metadata or {}), "admin_menu": items}
    audit(db, user.id, "admin.menu_config.saved", organization.id, count=len(items))
    db.commit()
    return {"items": items, "local_only": True}


@router.get("/command-center")
def admin_dashboard(user=Depends(admin_user), db=Depends(get_db)):
    """Provide the local admin dashboard counters used by the legacy admin shell."""
    organization_id = user.organization_id
    employee_count = (
        db.scalar(select(func.count(m.Employee.id)).where(m.Employee.organization_id == organization_id))
        if organization_id
        else 0
    )
    pending_audits = db.scalar(select(func.count(m.Audit.id)).where(m.Audit.user_id == user.id)) or 0
    return {
        "organization_id": organization_id,
        "employee_count": employee_count or 0,
        "audit_events": pending_audits,
        "permissions": sorted(get_user_permissions(db, user.id)),
        "local_only": True,
    }


@router.get("/calendar")
def admin_calendar(year: int | None = None, month: int | None = None, user=Depends(admin_user), db=Depends(get_db)):
    """Return organization-scoped admin calendar events from local HR records."""
    organization_id = user.organization_id
    target_year = year or datetime.utcnow().year
    holidays = db.scalars(
        select(m.StatutoryHoliday).where(
            m.StatutoryHoliday.organization_id == organization_id, m.StatutoryHoliday.active.is_(True)
        )
    ).all()
    leave_rows = db.execute(
        select(m.LeaveRequest, m.Employee)
        .join(m.Employee, m.Employee.id == m.LeaveRequest.employee_id)
        .where(m.Employee.organization_id == organization_id, m.LeaveRequest.status == "APPROVED")
    ).all()
    events = [
        {"type": "HOLIDAY", "id": row.id, "date": row.holiday_date.isoformat(), "title": row.name, "state": row.state}
        for row in holidays
        if row.holiday_date.year == target_year and (month is None or row.holiday_date.month == month)
    ]
    for leave, employee in leave_rows:
        if leave.start_date.year != target_year and leave.end_date.year != target_year:
            continue
        if month is not None and leave.start_date.month != month and leave.end_date.month != month:
            continue
        events.append(
            {
                "type": "LEAVE",
                "id": leave.id,
                "start_date": leave.start_date.isoformat(),
                "end_date": leave.end_date.isoformat(),
                "title": f"{employee.employee_number} leave",
                "employee_id": employee.id,
                "days": leave.days,
            }
        )
    return {
        "year": target_year,
        "month": month,
        "items": sorted(events, key=lambda item: item.get("date") or item.get("start_date") or ""),
        "local_only": True,
    }


@router.on_event("startup")
def startup_init_rbac():
    from backend.db import SessionLocal

    with SessionLocal() as db:
        init_rbac(db)


@router.get("/roles")
def list_roles(user=Depends(super_admin_user), db=Depends(get_db)):
    roles = db.scalars(select(m.SystemRole).order_by(m.SystemRole.name)).all()
    return [
        {
            **public(role),
            "permissions": ROLE_PERMISSIONS.get(role.name, []),
            "is_system": role.is_system,
        }
        for role in roles
    ]


@router.get("/permissions")
def list_permissions(user=Depends(super_admin_user), db=Depends(get_db)):
    permissions = db.scalars(select(m.Permission).order_by(m.Permission.module, m.Permission.name)).all()
    return [public(p) for p in permissions]


@router.get("/users")
def list_users(
    role: Optional[str] = None,
    organization_id: Optional[str] = None,
    agency_id: Optional[str] = None,
    active: Optional[bool] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user=Depends(require_permission("users.read")),
    db=Depends(get_db),
):
    query = select(m.User)
    if not _is_super_admin(db, user):
        organization_ids = _accessible_organization_ids(db, user)
        agency_ids = _accessible_agency_ids(db, user)
        agency_user_ids = select(m.AgencyMember.user_id).where(
            m.AgencyMember.agency_id.in_(agency_ids), m.AgencyMember.active.is_(True)
        )
        query = query.where(or_(m.User.organization_id.in_(organization_ids), m.User.id.in_(agency_user_ids)))

    if role:
        role_obj = db.scalar(select(m.SystemRole).where(m.SystemRole.name == role))
        if role_obj:
            user_ids = select(m.UserRole.user_id).where(m.UserRole.role_id == role_obj.id)
            query = query.where(m.User.id.in_(user_ids))

    if organization_id:
        if not can_access_organization(db, user.id, organization_id):
            raise HTTPException(403, "Cannot view users in this organization")
        query = query.where(m.User.organization_id == organization_id)

    if agency_id:
        if not can_access_agency(db, user.id, agency_id):
            raise HTTPException(403, "Cannot view users in this agency")
        member_user_ids = select(m.AgencyMember.user_id).where(m.AgencyMember.agency_id == agency_id)
        query = query.where(m.User.id.in_(member_user_ids))

    if active is not None:
        query = query.where(m.User.active == active)

    total = db.scalar(select(func.count()).select_from(query.subquery()))
    users = db.scalars(query.order_by(m.User.created_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()

    result = []
    for u in users:
        user_data = public(u)
        primary_role = None
        if u.primary_role_id:
            role_obj = db.get(m.SystemRole, u.primary_role_id)
            if role_obj:
                primary_role = role_obj.name
        user_data["primary_role"] = primary_role
        user_data["organization_id"] = u.organization_id
        result.append(user_data)

    return {"items": result, "total": total, "page": page, "page_size": page_size}


@router.post("/users", status_code=201)
def create_user(
    data: s.AdminUserCreate,
    user=Depends(require_permission("users.create")),
    db=Depends(get_db),
):
    init_rbac(db)

    _require_role_assignment(db, user, data.role)
    if data.organization_id and not can_access_organization(db, user.id, data.organization_id):
        raise HTTPException(403, "Cannot assign user to this organization")
    if data.agency_id and not can_access_agency(db, user.id, data.agency_id):
        raise HTTPException(403, "Cannot assign user to this agency")
    if data.role in COMPANY_ROLES and not data.organization_id:
        raise HTTPException(422, "organization_id is required for a company role")
    if data.role in AGENCY_ROLES and not data.agency_id:
        raise HTTPException(422, "agency_id is required for an agency role")

    if db.scalar(select(m.User).where(m.User.email == str(data.email).lower())):
        raise HTTPException(409, "Email already registered")

    new_user = m.User(
        email=str(data.email).lower(),
        name=data.name,
        password_hash=password_hasher.hash(data.password),
        account_type="agency"
        if data.role in {"agency_admin", "agency_recruiter", "agency_user"}
        else "company"
        if data.role in {"company_admin", "hr_admin", "manager", "employee", "company_user"}
        else "company"
        if data.role in PLATFORM_ADMIN_ROLES - {"super_admin", "admin"}
        else "candidate",
        organization_id=data.organization_id,
        active=data.active,
    )
    db.add(new_user)
    db.flush()

    if data.role:
        assign_role_to_user(db, new_user.id, data.role, is_primary=True)

    if data.agency_id:
        membership_role_name = (
            data.role if data.role in {"agency_admin", "agency_recruiter", "agency_user"} else "agency_user"
        )
        agency_role = db.scalar(select(m.SystemRole).where(m.SystemRole.name == membership_role_name))
        if agency_role:
            db.add(m.AgencyMember(agency_id=data.agency_id, user_id=new_user.id, role_id=agency_role.id, active=True))

    db.add(
        m.Profile(
            user_id=new_user.id,
            data=s.ProfileInput(full_name=new_user.name, email=new_user.email).model_dump(mode="json"),
        )
    )
    db.add(m.MatchingConfig(user_id=new_user.id, weights=s.DEFAULT_WEIGHTS))

    audit(db, user.id, "admin.user.created", new_user.id)
    db.commit()
    return public(new_user)


@router.get("/users/{user_id}")
def get_user(user_id: str, user=Depends(require_permission("users.read")), db=Depends(get_db)):
    target = db.get(m.User, user_id)
    if not target:
        raise HTTPException(404, "User not found")
    _require_user_access(db, user, target)

    user_data = public(target)
    primary_role = None
    if target.primary_role_id:
        role_obj = db.get(m.SystemRole, target.primary_role_id)
        if role_obj:
            primary_role = role_obj.name
    user_data["primary_role"] = primary_role
    user_data["organization_id"] = target.organization_id

    user_roles = db.scalars(select(m.UserRole).where(m.UserRole.user_id == target.id)).all()
    user_data["roles"] = [
        {
            "role": db.get(m.SystemRole, ur.role_id).name if db.get(m.SystemRole, ur.role_id) else None,
            "scope_type": ur.scope_type,
            "scope_id": ur.scope_id,
            "is_primary": ur.is_primary,
        }
        for ur in user_roles
    ]

    permissions = get_user_permissions(db, target.id)
    user_data["permissions"] = list(permissions)

    if target.organization_id:
        org = db.get(m.Organization, target.organization_id)
        user_data["organization"] = public(org) if org else None

    agency_memberships = db.scalars(select(m.AgencyMember).where(m.AgencyMember.user_id == target.id)).all()
    user_data["agencies"] = [
        public(db.get(m.Agency, am.agency_id)) for am in agency_memberships if db.get(m.Agency, am.agency_id)
    ]

    return user_data


@router.put("/users/{user_id}")
def update_user(
    user_id: str,
    data: s.AdminUserUpdate,
    user=Depends(require_permission("users.update")),
    db=Depends(get_db),
):
    target = db.get(m.User, user_id)
    if not target:
        raise HTTPException(404, "User not found")
    _require_user_access(db, user, target)

    if data.name is not None:
        target.name = data.name
    if data.email is not None:
        if db.scalar(select(m.User).where(m.User.email == str(data.email).lower(), m.User.id != user_id)):
            raise HTTPException(409, "Email already in use")
        target.email = str(data.email).lower()
    if data.active is not None:
        target.active = data.active
    if data.organization_id is not None:
        if not can_access_organization(db, user.id, data.organization_id):
            raise HTTPException(403, "Cannot assign user to this organization")
        target.organization_id = data.organization_id

    if data.role is not None:
        _require_role_assignment(db, user, data.role)
        current_primary = target.primary_role_id
        if current_primary:
            current_role = db.get(m.SystemRole, current_primary)
            if current_role:
                remove_role_from_user(db, target.id, current_role.name)
        assign_role_to_user(db, target.id, data.role, is_primary=True)

    audit(db, user.id, "admin.user.updated", target.id)
    db.commit()
    return public(target)


@router.delete("/users/{user_id}")
def delete_user(user_id: str, user=Depends(require_permission("users.delete")), db=Depends(get_db)):
    target = db.get(m.User, user_id)
    if not target:
        raise HTTPException(404, "User not found")
    _require_user_access(db, user, target)
    if target.id == user.id:
        raise HTTPException(403, "Cannot delete your own account")

    target.active = False
    db.execute(update(m.Session).where(m.Session.user_id == target.id).values(revoked=True))
    audit(db, user.id, "admin.user.deleted", target.id)
    db.commit()
    return {"ok": True, "deleted": True}


@router.post("/users/{user_id}/reset-password")
def reset_user_password(
    user_id: str,
    data: s.AdminPasswordReset,
    user=Depends(require_permission("users.reset_password")),
    db=Depends(get_db),
):
    target = db.get(m.User, user_id)
    if not target:
        raise HTTPException(404, "User not found")
    _require_user_access(db, user, target)

    target.password_hash = password_hasher.hash(data.new_password)
    db.execute(update(m.Session).where(m.Session.user_id == target.id).values(revoked=True))
    audit(db, user.id, "admin.user.password_reset", target.id)
    db.commit()
    return {"ok": True}


@router.post("/users/{user_id}/roles")
def add_user_role(
    user_id: str,
    data: s.AdminUserRoleAssign,
    user=Depends(require_permission("users.manage_roles")),
    db=Depends(get_db),
):
    target = db.get(m.User, user_id)
    if not target:
        raise HTTPException(404, "User not found")

    _require_user_access(db, user, target)
    _require_role_assignment(db, user, data.role, data.scope_type, data.scope_id)

    user_role = assign_role_to_user(db, target.id, data.role, data.scope_type, data.scope_id, data.is_primary)
    audit(
        db,
        user.id,
        "admin.user.role_added",
        target.id,
        role=data.role,
        scope_type=data.scope_type,
        scope_id=data.scope_id,
    )
    db.commit()
    return {"ok": True, "user_role_id": user_role.id}


@router.delete("/users/{user_id}/roles/{role_name}")
def remove_user_role(
    user_id: str,
    role_name: str,
    scope_type: Optional[str] = None,
    scope_id: Optional[str] = None,
    user=Depends(require_permission("users.manage_roles")),
    db=Depends(get_db),
):
    target = db.get(m.User, user_id)
    if not target:
        raise HTTPException(404, "User not found")

    _require_user_access(db, user, target)
    if role_name in PRIVILEGED_ROLES and not _is_super_admin(db, user):
        raise HTTPException(403, "Only a super administrator can remove platform administrator roles")

    removed = remove_role_from_user(db, target.id, role_name, scope_type, scope_id)
    if not removed:
        raise HTTPException(404, "Role assignment not found")

    audit(db, user.id, "admin.user.role_removed", target.id, role=role_name)
    db.commit()
    return {"ok": True}


@router.get("/organizations")
def list_organizations(
    status: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user=Depends(require_permission("organizations.read")),
    db=Depends(get_db),
):
    query = select(m.Organization)
    if not _is_super_admin(db, user):
        query = query.where(m.Organization.id.in_(_accessible_organization_ids(db, user)))
    if status:
        query = query.where(m.Organization.status == status)

    total = db.scalar(select(func.count()).select_from(query.subquery()))
    orgs = db.scalars(
        query.order_by(m.Organization.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()

    return {"items": [public(o) for o in orgs], "total": total, "page": page, "page_size": page_size}


@router.post("/organizations", status_code=201)
def create_organization(
    data: s.OrganizationCreate,
    user=Depends(require_permission("organizations.create")),
    db=Depends(get_db),
):
    org = m.Organization(
        name=data.name,
        normalized_name=data.name.lower().strip(),
        industry=data.industry,
        location=data.location,
        contact_email=data.contact_email,
        contact_phone=data.contact_phone,
        website=str(data.website) if data.website else "",
        org_metadata=replace_profile_metadata({}, data.metadata or {}),
        status="ACTIVE",
    )
    db.add(org)
    db.flush()
    audit(db, user.id, "admin.organization.created", org.id)
    db.commit()
    return public(org)


@router.get("/organizations/{org_id}")
def get_organization(org_id: str, user=Depends(require_permission("organizations.read")), db=Depends(get_db)):
    org = db.get(m.Organization, org_id)
    if not org:
        raise HTTPException(404, "Organization not found")
    if not can_access_organization(db, user.id, org_id):
        raise HTTPException(404, "Organization not found")
    return public(org)


@router.put("/organizations/{org_id}")
def update_organization(
    org_id: str,
    data: s.OrganizationUpdate,
    user=Depends(require_permission("organizations.update")),
    db=Depends(get_db),
):
    org = db.get(m.Organization, org_id)
    if not org:
        raise HTTPException(404, "Organization not found")
    if not can_access_organization(db, user.id, org_id):
        raise HTTPException(404, "Organization not found")

    changes = data.model_dump(exclude_unset=True)
    if "status" in changes and not _is_super_admin(db, user):
        raise HTTPException(403, "Only a super administrator can change organization status")

    previous_status = org.status
    for field, value in changes.items():
        if field == "name" and value:
            org.name = value
            org.normalized_name = value.casefold().strip()
        elif field == "metadata" and value is not None:
            org.org_metadata = replace_profile_metadata(org.org_metadata, value)
        elif field == "website" and value is not None:
            org.website = str(value)
        elif value is not None:
            setattr(org, field, value)

    audit(
        db,
        user.id,
        "admin.organization.updated",
        org.id,
        fields=sorted(changes),
        previous_status=previous_status if "status" in changes else None,
        new_status=org.status if "status" in changes else None,
    )
    db.commit()
    return public(org)


@router.delete("/organizations/{org_id}")
def delete_organization(org_id: str, user=Depends(require_permission("organizations.delete")), db=Depends(get_db)):
    org = db.get(m.Organization, org_id)
    if not org:
        raise HTTPException(404, "Organization not found")
    if not can_access_organization(db, user.id, org_id):
        raise HTTPException(404, "Organization not found")
    org.status = "DELETED"
    audit(db, user.id, "admin.organization.deleted", org.id)
    db.commit()
    return {"ok": True}


@router.get("/agencies")
def list_agencies(
    status: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user=Depends(require_permission("agencies.read")),
    db=Depends(get_db),
):
    query = select(m.Agency)
    if not _is_super_admin(db, user):
        query = query.where(m.Agency.id.in_(_accessible_agency_ids(db, user)))
    if status:
        query = query.where(m.Agency.status == status)

    total = db.scalar(select(func.count()).select_from(query.subquery()))
    agencies = db.scalars(
        query.order_by(m.Agency.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()

    return {"items": [public(a) for a in agencies], "total": total, "page": page, "page_size": page_size}


@router.post("/agencies", status_code=201)
def create_agency(
    data: s.AgencyCreate,
    user=Depends(require_permission("agencies.create")),
    db=Depends(get_db),
):
    agency = m.Agency(
        owner_user_id=data.owner_user_id,
        name=data.name,
        description=data.description,
        status="PENDING",
        contact_email=data.contact_email,
        contact_phone=data.contact_phone,
        website=str(data.website) if data.website else "",
        verification_info={},
    )
    db.add(agency)
    db.flush()
    audit(db, user.id, "admin.agency.created", agency.id)
    db.commit()
    return public(agency)


@router.put("/agencies/{agency_id}/verify")
def verify_agency(
    agency_id: str,
    data: s.AgencyVerify,
    user=Depends(require_permission("agencies.verify")),
    db=Depends(get_db),
):
    agency = db.get(m.Agency, agency_id)
    if not agency:
        raise HTTPException(404, "Agency not found")
    if not can_access_agency(db, user.id, agency_id):
        raise HTTPException(404, "Agency not found")

    agency.status = data.status
    agency.verification_info = data.verification_info or {}
    audit(db, user.id, "admin.agency.verified", agency.id, status=data.status)
    db.commit()
    return public(agency)


@router.get("/audit-logs")
def get_audit_logs(
    user_id: Optional[str] = None,
    action: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    user=Depends(require_permission("audit.read")),
    db=Depends(get_db),
):
    query = select(m.Audit)
    if not _is_super_admin(db, user):
        accessible_user_ids = select(m.User.id).where(
            or_(
                m.User.organization_id.in_(_accessible_organization_ids(db, user)),
                m.User.id.in_(
                    select(m.AgencyMember.user_id).where(
                        m.AgencyMember.agency_id.in_(_accessible_agency_ids(db, user)),
                        m.AgencyMember.active.is_(True),
                    )
                ),
            )
        )
        query = query.where(m.Audit.user_id.in_(accessible_user_ids))
    if user_id:
        query = query.where(m.Audit.user_id == user_id)
    if action:
        query = query.where(m.Audit.action.ilike(f"%{action}%"))

    total = db.scalar(select(func.count()).select_from(query.subquery()))
    logs = db.scalars(query.order_by(m.Audit.created_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()

    return {
        "items": [
            {
                **public(log),
                "actor": public(db.get(m.User, log.user_id)) if db.get(m.User, log.user_id) else None,
            }
            for log in logs
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/admin-scopes")
def list_admin_scopes(
    admin_user_id: Optional[str] = None,
    user=Depends(admin_user),
    db=Depends(get_db),
):
    if admin_user_id:
        if not user_has_role(db, user.id, "super_admin") and admin_user_id != user.id:
            raise HTTPException(403, "Can only view your own scopes")
    else:
        if not user_has_role(db, user.id, "super_admin"):
            admin_user_id = user.id

    scopes = get_admin_scopes(db, admin_user_id or user.id)
    return [
        {
            **public(scope),
            "target": (
                public(db.get(m.Organization, scope.scope_id))
                if scope.scope_type == "organization" and db.get(m.Organization, scope.scope_id)
                else public(db.get(m.Agency, scope.scope_id))
                if scope.scope_type == "agency" and db.get(m.Agency, scope.scope_id)
                else None
            ),
        }
        for scope in scopes
    ]


@router.post("/admin-scopes")
def assign_admin_scope(
    data: s.AdminScopeAssign,
    user=Depends(super_admin_user),
    db=Depends(get_db),
):
    target_admin = db.get(m.User, data.admin_user_id)
    if not target_admin or not user_has_role(db, target_admin.id, "admin"):
        raise HTTPException(404, "Target user is not an admin")
    target_scope = (
        db.get(m.Organization, data.scope_id) if data.scope_type == "organization" else db.get(m.Agency, data.scope_id)
    )
    if not target_scope:
        raise HTTPException(404, "Scope target not found")

    scope = set_admin_scope(db, data.admin_user_id, data.scope_type, data.scope_id)
    audit(
        db,
        user.id,
        "admin.scope.assigned",
        scope.id,
        admin_user_id=data.admin_user_id,
        scope_type=data.scope_type,
        scope_id=data.scope_id,
    )
    db.commit()
    return public(scope)


@router.delete("/admin-scopes/{scope_id}")
def remove_admin_scope_endpoint(
    scope_id: str,
    user=Depends(super_admin_user),
    db=Depends(get_db),
):
    scope = db.get(m.AdminScope, scope_id)
    if not scope:
        raise HTTPException(404, "Scope not found")

    removed = remove_admin_scope(db, scope.admin_user_id, scope.scope_type, scope.scope_id)
    if not removed:
        raise HTTPException(404, "Scope not found")

    audit(db, user.id, "admin.scope.removed", scope_id)
    db.commit()
    return {"ok": True}


@router.get("/rbac-config")
def get_rbac_config(user=Depends(super_admin_user)):
    return {
        "roles": SYSTEM_ROLES,
        "role_permissions": ROLE_PERMISSIONS,
    }
