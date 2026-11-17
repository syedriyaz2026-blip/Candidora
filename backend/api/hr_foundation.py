from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select

from backend import models as m
from backend import schemas as s
from backend.candidate_lifecycle import confirm_employee
from backend.db import get_db
from backend.organization_profile import profile_metadata, replace_profile_metadata
from backend.rbac import (
    PERMISSIONS,
    ROLE_PERMISSIONS,
    assign_role_to_user,
    get_user_permissions,
    get_user_primary_role,
    remove_role_from_user,
    user_has_role,
)
from backend.security import audit, require_organization_permission
from backend.services import notify

router = APIRouter(prefix="/api/hr", tags=["HR foundation"])


def organization_for(user):
    if not user.organization_id:
        raise HTTPException(403, "This account is not linked to an organization")
    return user.organization_id


@router.get("/access-matrix")
def access_matrix(user=Depends(require_organization_permission("organization.manage"))):
    """Publish the effective resource/action policy for the organization workspace."""
    return {
        "scope_model": {
            "organization": "Organization membership or an organization-scoped role assignment",
            "unit": "Department/team assignment where the resource carries unit_id",
            "position": "Position assignment where the resource carries position_id",
            "employee": "Linked employee or manager relationship for self-service resources",
            "job": "Company-owned job or active agency job share",
        },
        "roles": {
            role: {
                "permissions": permissions,
                "resources": sorted({PERMISSIONS[item]["module"] for item in permissions if item in PERMISSIONS}),
            }
            for role, permissions in ROLE_PERMISSIONS.items()
            if role
            in {"company_user", "company_admin", "hr_admin", "manager", "employee", "agency_admin", "agency_recruiter"}
        },
        "current_user": {"id": user.id, "organization_id": user.organization_id},
    }


@router.get("/organization")
def organization(user=Depends(require_organization_permission("organizations.read")), db=Depends(get_db)):
    org_id = organization_for(user)
    org = db.get(m.Organization, org_id)
    units = db.scalars(
        select(m.OrganizationUnit).where(m.OrganizationUnit.organization_id == org_id).order_by(m.OrganizationUnit.name)
    ).all()
    positions = db.scalars(
        select(m.Position).where(m.Position.organization_id == org_id).order_by(m.Position.title)
    ).all()
    employees = db.scalars(
        select(m.Employee).where(m.Employee.organization_id == org_id).order_by(m.Employee.employee_number)
    ).all()
    return {
        "organization": {"id": org.id, "name": org.name, "status": org.status} if org else None,
        "units": [
            {
                "id": x.id,
                "name": x.name,
                "unit_type": x.unit_type,
                "code": x.code,
                "parent_id": x.parent_id,
                "active": x.active,
            }
            for x in units
        ],
        "positions": [
            {"id": x.id, "code": x.code, "title": x.title, "level": x.level, "unit_id": x.unit_id, "active": x.active}
            for x in positions
        ],
        "employees": [
            {
                "id": x.id,
                "user_id": x.user_id,
                "employee_number": x.employee_number,
                "status": x.status,
                "unit_id": x.unit_id,
                "position_id": x.position_id,
            }
            for x in employees
        ],
    }


@router.get("/company/details")
def company_details(user=Depends(require_organization_permission("organizations.read")), db=Depends(get_db)):
    org = db.get(m.Organization, organization_for(user))
    if not org:
        raise HTTPException(404, "Organization not found")
    return {
        "id": org.id,
        "name": org.name,
        "industry": org.industry,
        "location": org.location,
        "status": org.status,
        "contact_email": org.contact_email,
        "contact_phone": org.contact_phone,
        "website": org.website,
        "metadata": profile_metadata(org.org_metadata),
    }


@router.put("/company/details")
def update_company_details(
    data: s.OrganizationUpdate, user=Depends(require_organization_permission("organization.manage")), db=Depends(get_db)
):
    org = db.get(m.Organization, organization_for(user))
    if not org:
        raise HTTPException(404, "Organization not found")
    values = data.model_dump(exclude_unset=True)
    if "status" in values and not user_has_role(db, user.id, "super_admin"):
        raise HTTPException(403, "Only a super administrator can change organization status")
    metadata = values.pop("metadata", None)
    if metadata is not None:
        org.org_metadata = replace_profile_metadata(org.org_metadata, metadata)
    if values.get("name"):
        org.normalized_name = values["name"].lower().strip()
    for field, value in values.items():
        if value is not None:
            setattr(org, field, str(value) if field == "website" else value)
    audit(db, user.id, "organization.company_details.updated", org.id)
    db.commit()
    return {
        "id": org.id,
        "name": org.name,
        "industry": org.industry,
        "location": org.location,
        "status": org.status,
        "contact_email": org.contact_email,
        "contact_phone": org.contact_phone,
        "website": org.website,
        "metadata": profile_metadata(org.org_metadata),
    }


@router.get("/company/list")
def company_list(user=Depends(require_organization_permission("organizations.read")), db=Depends(get_db)):
    org = db.get(m.Organization, organization_for(user))
    if not org:
        raise HTTPException(404, "Organization not found")
    return {
        "items": [
            {"id": org.id, "name": org.name, "status": org.status, "industry": org.industry, "location": org.location}
        ],
        "total": 1,
    }


@router.get("/company/deputed")
def deputed_company_list(user=Depends(require_organization_permission("organizations.read")), db=Depends(get_db)):
    # Deputed companies in the legacy system are represented by local metadata;
    # no cross-tenant lookup is permitted.
    org = db.get(m.Organization, organization_for(user))
    if not org:
        raise HTTPException(404, "Organization not found")
    return {
        "items": [
            {
                "id": org.id,
                "name": org.name,
                "status": org.status,
                "details": (org.org_metadata or {}).get("deputed_company", {}),
            }
        ],
        "total": 1,
    }


@router.put("/company/deputed")
def update_deputed_company_details(
    data: dict, user=Depends(require_organization_permission("organization.manage")), db=Depends(get_db)
):
    org = db.get(m.Organization, organization_for(user))
    if not org:
        raise HTTPException(404, "Organization not found")
    details = data.get("details")
    if not isinstance(details, dict):
        raise HTTPException(422, "details must be an object")
    org.org_metadata = {**(org.org_metadata or {}), "deputed_company": details}
    audit(db, user.id, "organization.deputed_company.updated", org.id, fields=list(details.keys()))
    db.commit()
    return {"organization_id": org.id, "deputed_company": details, "local_only": True}


@router.get("/company/tabs")
def company_tabs(user=Depends(require_organization_permission("organizations.read")), db=Depends(get_db)):
    org = db.get(m.Organization, organization_for(user))
    if not org:
        raise HTTPException(404, "Organization not found")
    metadata = org.org_metadata or {}
    tabs = metadata.get("company_tabs") or ["details", "organization", "members", "employees", "compliance"]
    return {"organization_id": org.id, "tabs": tabs}


@router.put("/company/tabs")
def update_company_tabs(
    data: dict, user=Depends(require_organization_permission("organization.manage")), db=Depends(get_db)
):
    org = db.get(m.Organization, organization_for(user))
    if not org:
        raise HTTPException(404, "Organization not found")
    tabs = data.get("tabs")
    if not isinstance(tabs, list) or not all(isinstance(item, str) and item.strip() for item in tabs):
        raise HTTPException(422, "tabs must be a non-empty list of names")
    org.org_metadata = {**(org.org_metadata or {}), "company_tabs": tabs}
    audit(db, user.id, "organization.company_tabs.updated", org.id, tab_count=len(tabs))
    db.commit()
    return {"organization_id": org.id, "tabs": tabs}


@router.get("/company/client-id")
def company_client_id(user=Depends(require_organization_permission("organizations.read")), db=Depends(get_db)):
    org = db.get(m.Organization, organization_for(user))
    if not org:
        raise HTTPException(404, "Organization not found")
    metadata = org.org_metadata or {}
    return {
        "organization_id": org.id,
        "client_id": metadata.get("client_id", org.id),
        "company_code": metadata.get("company_code", "LOCAL"),
    }


@router.get("/company/connection-test")
def company_connection_test(user=Depends(require_organization_permission("organizations.read")), db=Depends(get_db)):
    org = db.get(m.Organization, organization_for(user))
    if not org:
        raise HTTPException(404, "Organization not found")
    # The application is local-database-only: a successful session query is
    # the complete diagnostic and never contacts a legacy/external database.
    db.execute(select(m.Organization.id).where(m.Organization.id == org.id)).scalar_one()
    return {"ok": True, "organization_id": org.id, "database": "local"}


@router.get("/company/ess-log-history")
def company_ess_log_history(
    limit: int = 100, user=Depends(require_organization_permission("audit.read")), db=Depends(get_db)
):
    organization_id = organization_for(user)
    rows = db.execute(
        select(m.Audit, m.User.email)
        .join(m.User, m.User.id == m.Audit.user_id)
        .where(m.User.organization_id == organization_id)
        .order_by(m.Audit.created_at.desc())
        .limit(max(1, min(limit, 500)))
    ).all()
    return {
        "items": [
            {
                "id": row.id,
                "action": row.action,
                "target_id": row.target_id,
                "actor": email,
                "created_at": row.created_at.isoformat(),
                "metadata": row.detail or {},
            }
            for row, email in rows
        ]
    }


@router.get("/company/head-office")
def company_head_office(user=Depends(require_organization_permission("organizations.read")), db=Depends(get_db)):
    org = db.get(m.Organization, organization_for(user))
    if not org:
        raise HTTPException(404, "Organization not found")
    return {"organization_id": org.id, "head_office": (org.org_metadata or {}).get("head_office", {})}


@router.put("/company/head-office")
def update_company_head_office(
    data: dict, user=Depends(require_organization_permission("organization.manage")), db=Depends(get_db)
):
    org = db.get(m.Organization, organization_for(user))
    if not org:
        raise HTTPException(404, "Organization not found")
    head_office = data.get("head_office")
    if not isinstance(head_office, dict):
        raise HTTPException(422, "head_office must be an object")
    org.org_metadata = {**(org.org_metadata or {}), "head_office": head_office}
    audit(db, user.id, "organization.head_office.updated", org.id)
    db.commit()
    return {"organization_id": org.id, "head_office": head_office}


@router.get("/lookup-values")
def lookup_values(
    vendor_id: int | None = None,
    company_id: int | None = None,
    statutory_financial_year: int | None = None,
    user=Depends(require_organization_permission("organizations.read")),
    db=Depends(get_db),
):
    """Organization-scoped replacement for Emanage's LookupValues endpoint.

    Legacy vendor/company identifiers are accepted for client compatibility but
    never used as tenant selectors; the authenticated organization is authoritative.
    """
    org_id = organization_for(user)
    units = db.scalars(
        select(m.OrganizationUnit)
        .where(m.OrganizationUnit.organization_id == org_id, m.OrganizationUnit.active.is_(True))
        .order_by(m.OrganizationUnit.name)
    ).all()
    positions = db.scalars(
        select(m.Position)
        .where(m.Position.organization_id == org_id, m.Position.active.is_(True))
        .order_by(m.Position.title)
    ).all()
    employees = db.scalars(
        select(m.Employee).where(m.Employee.organization_id == org_id).order_by(m.Employee.employee_number)
    ).all()
    return {
        "organization_id": org_id,
        "vendor_id": vendor_id,
        "company_id": company_id,
        "statutory_financial_year": statutory_financial_year,
        "units": [
            {"id": row.id, "code": row.code, "name": row.name, "unit_type": row.unit_type, "parent_id": row.parent_id}
            for row in units
        ],
        "positions": [
            {"id": row.id, "code": row.code, "title": row.title, "level": row.level, "unit_id": row.unit_id}
            for row in positions
        ],
        "employees": [
            {
                "id": row.id,
                "employee_number": row.employee_number,
                "status": row.status,
                "unit_id": row.unit_id,
                "position_id": row.position_id,
            }
            for row in employees
        ],
        "employment_types": ["FULL_TIME", "PART_TIME", "CONTRACT", "INTERN"],
        "employee_statuses": ["ACTIVE", "INACTIVE", "ON_LEAVE", "EXITED"],
    }


@router.post("/units", status_code=201)
def create_unit(
    data: s.OrganizationUnitInput,
    user=Depends(require_organization_permission("organization.manage")),
    db=Depends(get_db),
):
    org_id = organization_for(user)
    if data.parent_id and not db.scalar(
        select(m.OrganizationUnit.id).where(
            m.OrganizationUnit.id == data.parent_id,
            m.OrganizationUnit.organization_id == org_id,
        )
    ):
        raise HTTPException(422, "Parent unit does not belong to this organization")
    if data.manager_user_id and not db.scalar(
        select(m.User.id).where(
            m.User.id == data.manager_user_id,
            m.User.organization_id == org_id,
            m.User.active.is_(True),
        )
    ):
        raise HTTPException(422, "Unit manager does not belong to this organization")
    if db.scalar(
        select(m.OrganizationUnit.id).where(
            m.OrganizationUnit.organization_id == org_id,
            m.OrganizationUnit.unit_type == data.unit_type,
            m.OrganizationUnit.name == data.name,
        )
    ):
        raise HTTPException(409, "An organization unit with this name and type already exists")
    row = m.OrganizationUnit(organization_id=org_id, **data.model_dump())
    db.add(row)
    audit(db, user.id, "organization.unit.created", row.id, organization_id=org_id)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "name": row.name, "unit_type": row.unit_type, "code": row.code, "parent_id": row.parent_id}


@router.post("/positions", status_code=201)
def create_position(
    data: s.PositionInput, user=Depends(require_organization_permission("organization.manage")), db=Depends(get_db)
):
    org_id = organization_for(user)
    if data.unit_id and not db.scalar(
        select(m.OrganizationUnit.id).where(
            m.OrganizationUnit.id == data.unit_id,
            m.OrganizationUnit.organization_id == org_id,
        )
    ):
        raise HTTPException(422, "Position unit does not belong to this organization")
    if db.scalar(select(m.Position.id).where(m.Position.organization_id == org_id, m.Position.code == data.code)):
        raise HTTPException(409, "A position with this code already exists")
    row = m.Position(organization_id=org_id, **data.model_dump())
    db.add(row)
    audit(db, user.id, "organization.position.created", row.id, organization_id=org_id)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "code": row.code, "title": row.title, "level": row.level, "unit_id": row.unit_id}


@router.get("/members")
def members(user=Depends(require_organization_permission("organizations.read")), db=Depends(get_db)):
    """Return organization members with their effective primary role for RBAC administration."""
    org_id = organization_for(user)
    rows = db.scalars(select(m.User).where(m.User.organization_id == org_id).order_by(m.User.name, m.User.email)).all()
    return {
        "items": [
            {
                "id": row.id,
                "name": row.name,
                "email": row.email,
                "active": row.active,
                "primary_role": get_user_primary_role(db, row.id),
                "permissions": sorted(get_user_permissions(db, row.id)),
            }
            for row in rows
        ]
    }


@router.post("/members/{member_id}/role")
def assign_member_role(
    member_id: str,
    data: s.OrganizationMemberRoleInput,
    user=Depends(require_organization_permission("organization.manage")),
    db=Depends(get_db),
):
    """Assign an organization member a safe company role without granting global admin access."""
    org_id = organization_for(user)
    target = db.get(m.User, member_id)
    if not target or target.organization_id != org_id:
        raise HTTPException(404, "Organization member not found")
    if data.role not in {"company_user", "hr_admin", "employee", "manager"}:
        raise HTTPException(422, "Only company roles may be assigned to organization members")
    role = assign_role_to_user(
        db, target.id, data.role, scope_type="organization", scope_id=org_id, is_primary=data.is_primary
    )
    audit(db, user.id, "organization.member.role_assigned", target.id, role=data.role, organization_id=org_id)
    db.commit()
    return {"member_id": target.id, "role": data.role, "user_role_id": role.id}


@router.delete("/members/{member_id}/role/{role_name}")
def remove_member_role(
    member_id: str,
    role_name: str,
    user=Depends(require_organization_permission("organization.manage")),
    db=Depends(get_db),
):
    org_id = organization_for(user)
    target = db.get(m.User, member_id)
    if not target or target.organization_id != org_id:
        raise HTTPException(404, "Organization member not found")
    if role_name not in {"company_user", "hr_admin", "employee", "manager"}:
        raise HTTPException(422, "Only company roles may be removed from organization members")
    if target.id == user.id and role_name in {"company_user", "hr_admin", "employee", "manager"}:
        raise HTTPException(409, "You cannot revoke your own organization role")
    try:
        removed = remove_role_from_user(db, target.id, role_name, "organization", org_id)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    audit(db, user.id, "organization.member.role_removed", target.id, role=role_name, organization_id=org_id)
    db.commit()
    return {"member_id": target.id, "role": role_name, "removed": bool(removed)}


@router.get("/approvals")
def approvals(user=Depends(require_organization_permission("approvals.manage")), db=Depends(get_db)):
    org_id = organization_for(user)
    rows = db.scalars(
        select(m.ApprovalRequest)
        .where(m.ApprovalRequest.organization_id == org_id)
        .order_by(m.ApprovalRequest.created_at.desc())
    ).all()
    return {
        "items": [
            {
                "id": x.id,
                "request_type": x.request_type,
                "target_type": x.target_type,
                "target_id": x.target_id,
                "status": x.status,
                "reason": x.reason,
                "decision_note": x.decision_note,
                "created_at": x.created_at.isoformat(),
            }
            for x in rows
        ]
    }


@router.patch("/approvals/{approval_id}")
def decide_approval(
    approval_id: str,
    data: s.ApprovalDecisionInput,
    user=Depends(require_organization_permission("approvals.manage")),
    db=Depends(get_db),
):
    row = db.get(m.ApprovalRequest, approval_id)
    if not row or row.organization_id != organization_for(user):
        raise HTTPException(404, "Approval request not found")
    if row.status != "PENDING":
        raise HTTPException(409, "Approval request has already been decided")
    if row.requester_id == user.id:
        raise HTTPException(403, "The requester cannot approve or reject their own request")
    if data.decision == "REJECTED" and not data.note.strip():
        raise HTTPException(422, "A rejection reason is required")
    row.status = data.decision
    row.approver_id = user.id
    row.decision_note = data.note
    row.decided_at = m.utcnow()
    if row.target_type == "LEAVE_REQUEST":
        target = db.get(m.LeaveRequest, row.target_id)
        if not target or not db.scalar(
            select(m.Employee.id).where(
                m.Employee.id == target.employee_id, m.Employee.organization_id == row.organization_id
            )
        ):
            raise HTTPException(404, "Leave request not found")
        if target.status != "PENDING":
            raise HTTPException(409, "Leave request is no longer awaiting approval")
        target.status = data.decision
        target.decided_by = user.id
        target.decision_note = data.note
    elif row.target_type == "PAYROLL_RUN":
        target = db.get(m.PayrollRun, row.target_id)
        if not target or target.organization_id != row.organization_id:
            raise HTTPException(404, "Payroll run not found")
        if target.status != "CALCULATED":
            raise HTTPException(409, "Payroll run is no longer awaiting approval")
        target.status = data.decision
    elif row.target_type == "EXIT_CASE":
        target = db.get(m.ExitCase, row.target_id)
        if not target or not db.scalar(
            select(m.Employee.id).where(
                m.Employee.id == target.employee_id, m.Employee.organization_id == row.organization_id
            )
        ):
            raise HTTPException(404, "Exit case not found")
        if target.status not in {"REQUESTED", "APPROVED"}:
            raise HTTPException(409, "Exit case is no longer awaiting approval")
        target.status = "APPROVED" if data.decision == "APPROVED" else "CANCELLED"
    elif row.target_type == "EMPLOYEE_CONFIRMATION":
        target = db.get(m.Employee, row.target_id)
        if not target or target.organization_id != row.organization_id:
            raise HTTPException(404, "Employee confirmation target not found")
        if target.status != "ONBOARDING":
            raise HTTPException(409, "Employee is no longer awaiting confirmation")
        recommendation = (row.payload or {}).get("recommendation")
        if data.decision == "APPROVED" and recommendation == "CONFIRM":
            confirm_employee(db, target, row.id, user)
        elif data.decision == "APPROVED" and recommendation == "EXTEND":
            target.profile = {**(target.profile or {}), "confirmation_extended": True}
        elif data.decision == "APPROVED" and recommendation == "DO_NOT_CONFIRM":
            target.status = "EXIT_PENDING"
        target.profile = {
            **(target.profile or {}),
            "confirmation_decision": data.decision,
            "confirmation_decision_note": data.note,
        }
    elif row.target_type == "ATTENDANCE_REGULARIZATION":
        target = db.get(m.AttendanceRegularization, row.target_id)
        if not target or target.organization_id != row.organization_id:
            raise HTTPException(404, "Attendance regularization not found")
        if target.status != "PENDING":
            raise HTTPException(409, "Attendance regularization is no longer pending")
        target.status = data.decision
        target.decided_by = user.id
        target.decision_note = data.note
        if data.decision == "APPROVED":
            attendance = db.get(m.AttendanceRecord, target.attendance_id)
            attendance.status = target.requested_status
            attendance.hours = target.requested_hours
    audit(
        db,
        user.id,
        "approval.decided",
        row.id,
        decision=data.decision,
        target_type=row.target_type,
        resource_id=row.target_id,
    )
    notify(
        db,
        row.requester_id,
        f"{row.request_type.title()} request {data.decision.lower()}",
        data.note or f"Your {row.request_type.lower()} request was {data.decision.lower()}.",
        "/hr",
        "approval",
    )
    db.commit()
    return {"id": row.id, "status": row.status, "decided_at": row.decided_at.isoformat()}
