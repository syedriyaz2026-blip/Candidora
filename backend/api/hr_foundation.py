from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select

from backend import models as m
from backend import schemas as s
from backend.db import get_db
from backend.rbac import assign_role_to_user, get_user_primary_role, remove_role_from_user
from backend.security import audit, require_permission
from backend.services import notify

router = APIRouter(prefix="/api/hr", tags=["HR foundation"])


def organization_for(user):
    if not user.organization_id:
        raise HTTPException(403, "This account is not linked to an organization")
    return user.organization_id


@router.get("/organization")
def organization(user=Depends(require_permission("organizations.read")), db=Depends(get_db)):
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


@router.post("/units", status_code=201)
def create_unit(
    data: s.OrganizationUnitInput, user=Depends(require_permission("organization.manage")), db=Depends(get_db)
):
    org_id = organization_for(user)
    row = m.OrganizationUnit(organization_id=org_id, **data.model_dump())
    db.add(row)
    audit(db, user.id, "organization.unit.created", row.id, organization_id=org_id)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "name": row.name, "unit_type": row.unit_type, "code": row.code, "parent_id": row.parent_id}


@router.post("/positions", status_code=201)
def create_position(data: s.PositionInput, user=Depends(require_permission("organization.manage")), db=Depends(get_db)):
    org_id = organization_for(user)
    row = m.Position(organization_id=org_id, **data.model_dump())
    db.add(row)
    audit(db, user.id, "organization.position.created", row.id, organization_id=org_id)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "code": row.code, "title": row.title, "level": row.level, "unit_id": row.unit_id}


@router.get("/members")
def members(user=Depends(require_permission("organizations.read")), db=Depends(get_db)):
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
            }
            for row in rows
        ]
    }


@router.post("/members/{member_id}/role")
def assign_member_role(
    member_id: str,
    data: s.OrganizationMemberRoleInput,
    user=Depends(require_permission("organization.manage")),
    db=Depends(get_db),
):
    """Assign an organization member a safe company role without granting global admin access."""
    org_id = organization_for(user)
    target = db.get(m.User, member_id)
    if not target or target.organization_id != org_id:
        raise HTTPException(404, "Organization member not found")
    if data.role not in {"company_user", "agency_user"}:
        raise HTTPException(422, "Organization managers may assign only company or agency roles")
    role = assign_role_to_user(
        db, target.id, data.role, scope_type="organization", scope_id=org_id, is_primary=data.is_primary
    )
    audit(db, user.id, "organization.member.role_assigned", target.id, role=data.role, organization_id=org_id)
    db.commit()
    return {"member_id": target.id, "role": data.role, "user_role_id": role.id}


@router.delete("/members/{member_id}/role/{role_name}")
def remove_member_role(
    member_id: str, role_name: str, user=Depends(require_permission("organization.manage")), db=Depends(get_db)
):
    org_id = organization_for(user)
    target = db.get(m.User, member_id)
    if not target or target.organization_id != org_id:
        raise HTTPException(404, "Organization member not found")
    if role_name not in {"company_user", "agency_user"}:
        raise HTTPException(422, "Organization managers may remove only company or agency roles")
    if target.id == user.id and get_user_primary_role(db, target.id) == role_name:
        raise HTTPException(409, "You cannot revoke your own primary organization role")
    try:
        removed = remove_role_from_user(db, target.id, role_name, "organization", org_id)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    audit(db, user.id, "organization.member.role_removed", target.id, role=role_name, organization_id=org_id)
    db.commit()
    return {"member_id": target.id, "role": role_name, "removed": bool(removed)}


@router.get("/approvals")
def approvals(user=Depends(require_permission("approvals.manage")), db=Depends(get_db)):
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
    user=Depends(require_permission("approvals.manage")),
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
            target.status = "ACTIVE"
            target.confirmed_at = m.utcnow()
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
        target_id=row.target_id,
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
