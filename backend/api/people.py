import base64
import binascii
import csv
import io
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select, union

from backend import models as m
from backend import schemas as s
from backend import storage
from backend.benefits_service import benefits_from_profile, merge_benefits
from backend.config import settings
from backend.db import get_db
from backend.hr_access import employee_for, organization_id_for
from backend.hr_approvals import queue_approval
from backend.hr_lifecycle import validate_employee_status_transition
from backend.leave_service import remaining_leave_days, validate_leave_request
from backend.payroll_service import calculate_salary_components
from backend.performance_service import validate_performance_cycle
from backend.rbac import user_has_permission
from backend.security import audit, current_user, require_permission

router = APIRouter(prefix="/api/people", tags=["People and payroll"])
LAUNCH_CONTROL_KEYS = {
    "staging_deployment",
    "hosted_ci",
    "browser_e2e",
    "legal_signoff",
    "external_penetration_test",
    "backup_restore_rehearsal",
}


org_id = organization_id_for


@router.get("/monitoring/policy")
def get_monitoring_policy(user=Depends(require_permission("settings.read")), db=Depends(get_db)):
    organization_id = org_id(user)
    policy = db.scalar(select(m.WorkforceMonitoringPolicy).where(m.WorkforceMonitoringPolicy.organization_id == organization_id))
    if not policy:
        policy = m.WorkforceMonitoringPolicy(organization_id=organization_id)
        db.add(policy)
        db.flush()
    return {"data": {"id": policy.id, "version": policy.version, "status": policy.status, "collection_mode": policy.collection_mode, "consent_required": policy.consent_required, "idle_threshold_minutes": policy.idle_threshold_minutes, "retention_days": policy.retention_days, "allowed_signals": policy.allowed_signals, "prohibited_signals": policy.prohibited_signals, "published_at": policy.published_at}}


@router.put("/monitoring/policy")
def update_monitoring_policy(data: s.WorkforceMonitoringPolicyInput, user=Depends(require_permission("settings.update")), db=Depends(get_db)):
    organization_id = org_id(user)
    policy = db.scalar(select(m.WorkforceMonitoringPolicy).where(m.WorkforceMonitoringPolicy.organization_id == organization_id))
    if not policy:
        policy = m.WorkforceMonitoringPolicy(organization_id=organization_id)
        db.add(policy)
    policy.version += 1
    policy.status = "DRAFT"
    policy.collection_mode = data.collection_mode
    policy.consent_required = data.consent_required
    policy.idle_threshold_minutes = data.idle_threshold_minutes
    policy.retention_days = data.retention_days
    policy.allowed_signals = data.allowed_signals
    audit(db, user.id, "monitoring.policy.updated", policy.id, version=policy.version)
    db.flush()
    return {"data": {"id": policy.id, "version": policy.version, "status": policy.status}}


@router.post("/monitoring/policy/publish")
def publish_monitoring_policy(user=Depends(require_permission("settings.update")), db=Depends(get_db)):
    organization_id = org_id(user)
    policy = db.scalar(select(m.WorkforceMonitoringPolicy).where(m.WorkforceMonitoringPolicy.organization_id == organization_id))
    if not policy:
        raise HTTPException(404, "Create a monitoring policy before publishing")
    policy.status = "ACTIVE"
    policy.published_by = user.id
    policy.published_at = m.utcnow()
    audit(db, user.id, "monitoring.policy.published", policy.id, version=policy.version)
    return {"data": {"id": policy.id, "version": policy.version, "status": policy.status, "published_at": policy.published_at}}


@router.get("/dashboard")
def dashboard(user=Depends(require_permission("reports.read")), db=Depends(get_db)):
    organization_id = org_id(user)
    employee_count = (
        db.scalar(select(func.count()).select_from(m.Employee).where(m.Employee.organization_id == organization_id))
        or 0
    )
    pending_approvals = (
        db.scalar(
            select(func.count())
            .select_from(m.ApprovalRequest)
            .where(m.ApprovalRequest.organization_id == organization_id, m.ApprovalRequest.status == "PENDING")
        )
        or 0
    )
    open_exits = (
        db.scalar(
            select(func.count())
            .select_from(m.ExitCase)
            .join(m.Employee, m.Employee.id == m.ExitCase.employee_id)
            .where(m.Employee.organization_id == organization_id, m.ExitCase.status.not_in(["COMPLETED", "CANCELLED"]))
        )
        or 0
    )
    now = m.utcnow()
    expiring_docs = (
        db.scalar(
            select(func.count())
            .select_from(m.EmployeeDocument)
            .where(
                m.EmployeeDocument.organization_id == organization_id,
                (
                    (m.EmployeeDocument.status.not_in(["VERIFIED", "REJECTED"]))
                    | (
                        (m.EmployeeDocument.expires_at.is_not(None))
                        & (m.EmployeeDocument.expires_at < now)
                        & (m.EmployeeDocument.status != "REJECTED")
                    )
                ),
            )
        )
        or 0
    )
    active_jobs = (
        db.scalar(
            select(func.count())
            .select_from(m.Job)
            .where(m.Job.organization_id == organization_id, m.Job.lifecycle_status.in_(["PUBLISHED", "ACTIVE"]))
        )
        or 0
    )
    applications = (
        db.scalar(
            select(func.count())
            .select_from(m.Application)
            .join(m.Job, m.Job.id == m.Application.job_id)
            .where(m.Job.organization_id == organization_id)
        )
        or 0
    )
    offers = (
        db.scalar(
            select(func.count())
            .select_from(m.Offer)
            .join(m.Application, m.Application.id == m.Offer.application_id)
            .join(m.Job, m.Job.id == m.Application.job_id)
            .where(m.Job.organization_id == organization_id)
        )
        or 0
    )
    hires = (
        db.scalar(
            select(func.count())
            .select_from(m.Application)
            .join(m.Job, m.Job.id == m.Application.job_id)
            .where(m.Job.organization_id == organization_id, m.Application.status == "OFFER_ACCEPTED")
        )
        or 0
    )
    payroll_records = bool(
        db.scalar(select(func.count()).select_from(m.PayrollRun).where(m.PayrollRun.organization_id == organization_id))
        or 0
    )
    compliance_records = bool(
        db.scalar(
            select(func.count())
            .select_from(m.EmployeeDocument)
            .where(m.EmployeeDocument.organization_id == organization_id)
        )
        or 0
    )
    retention_policies = bool(
        db.scalar(
            select(func.count())
            .select_from(m.RetentionPolicy)
            .where(m.RetentionPolicy.organization_id == organization_id)
        )
        or 0
    )
    return {
        "organization_id": organization_id,
        "metrics": {
            "employees": employee_count,
            "pending_approvals": pending_approvals,
            "open_exit_cases": open_exits,
            "documents_needing_attention": expiring_docs,
            "active_jobs": active_jobs,
            "applications": applications,
            "offers": offers,
            "hires": hires,
        },
        "launch_checks": {
            "organization_scoped_data": True,
            "audit_events_enabled": True,
            "employee_self_service": employee_count > 0,
            "payroll_records": payroll_records,
            "compliance_records": compliance_records,
            "retention_policies": retention_policies,
        },
    }


@router.get("/audit")
def hr_audit(
    limit: int = Query(default=200, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    action: str | None = Query(default=None, min_length=1, max_length=100),
    user=Depends(require_permission("audit.read")),
    db=Depends(get_db),
):
    organization_id = org_id(user)
    # Audit targets are polymorphic strings. Keep the query organization-scoped
    # for every HR-owned record so the command center cannot hide lifecycle,
    # payroll, compliance, or approval decisions.
    target_queries = [
        select(m.Organization.id).where(m.Organization.id == organization_id),
        select(m.Employee.id).where(m.Employee.organization_id == organization_id),
        select(m.EmployeeDocument.id).where(m.EmployeeDocument.organization_id == organization_id),
        select(m.LeavePolicy.id).where(m.LeavePolicy.organization_id == organization_id),
        select(m.LeaveRequest.id)
        .join(m.Employee, m.Employee.id == m.LeaveRequest.employee_id)
        .where(m.Employee.organization_id == organization_id),
        select(m.AttendanceRecord.id)
        .join(m.Employee, m.Employee.id == m.AttendanceRecord.employee_id)
        .where(m.Employee.organization_id == organization_id),
        select(m.SalaryStructure.id)
        .join(m.Employee, m.Employee.id == m.SalaryStructure.employee_id)
        .where(m.Employee.organization_id == organization_id),
        select(m.PayrollRun.id).where(m.PayrollRun.organization_id == organization_id),
        select(m.PayrollEntry.id)
        .join(m.PayrollRun, m.PayrollRun.id == m.PayrollEntry.payroll_run_id)
        .where(m.PayrollRun.organization_id == organization_id),
        select(m.PerformanceCycle.id).where(m.PerformanceCycle.organization_id == organization_id),
        select(m.PerformanceReview.id)
        .join(m.Employee, m.Employee.id == m.PerformanceReview.employee_id)
        .where(m.Employee.organization_id == organization_id),
        select(m.ExitCase.id)
        .join(m.Employee, m.Employee.id == m.ExitCase.employee_id)
        .where(m.Employee.organization_id == organization_id),
        select(m.ApprovalRequest.id).where(m.ApprovalRequest.organization_id == organization_id),
        select(m.OrganizationUnit.id).where(m.OrganizationUnit.organization_id == organization_id),
        select(m.Position.id).where(m.Position.organization_id == organization_id),
    ]
    target_ids = union(*target_queries)
    query = select(m.Audit).where(m.Audit.target_id.in_(target_ids))
    if action:
        query = query.where(m.Audit.action == action)
    rows = db.scalars(query.order_by(m.Audit.created_at.desc()).offset(offset).limit(limit + 1)).all()
    return {
        "items": [
            {
                "id": x.id,
                "user_id": x.user_id,
                "action": x.action,
                "target_id": x.target_id,
                "detail": x.detail,
                "created_at": x.created_at.isoformat(),
            }
            for x in rows[:limit]
        ],
        "has_more": len(rows) > limit,
        "limit": limit,
        "offset": offset,
        "action": action,
    }


@router.get("/audit/export")
def export_hr_audit(
    limit: int = Query(default=5000, ge=1, le=10000),
    action: str | None = Query(default=None, min_length=1, max_length=100),
    user=Depends(require_permission("audit.export")),
    db=Depends(get_db),
):
    """Export organization-scoped audit evidence for compliance and operational review."""
    page = hr_audit(limit=limit, offset=0, action=action, user=user, db=db)
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["id", "user_id", "action", "target_id", "detail", "created_at"])
    for row in page["items"]:
        writer.writerow([row["id"], row["user_id"], row["action"], row["target_id"], row["detail"], row["created_at"]])
    audit(db, user.id, "audit.exported", user.id, rows=len(page["items"]), action=action)
    db.commit()
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="hr-audit.csv"'},
    )


@router.get("/reports/workforce")
def workforce_report(user=Depends(require_permission("reports.read")), db=Depends(get_db)):
    organization_id = org_id(user)
    status_rows = db.execute(
        select(m.Employee.status, func.count())
        .where(m.Employee.organization_id == organization_id)
        .group_by(m.Employee.status)
    ).all()
    leave_rows = db.execute(
        select(m.LeaveRequest.status, func.count())
        .join(m.Employee, m.Employee.id == m.LeaveRequest.employee_id)
        .where(m.Employee.organization_id == organization_id)
        .group_by(m.LeaveRequest.status)
    ).all()
    payroll_rows = db.execute(
        select(m.PayrollRun.status, func.count())
        .where(m.PayrollRun.organization_id == organization_id)
        .group_by(m.PayrollRun.status)
    ).all()
    job_rows = db.execute(
        select(m.Job.lifecycle_status, func.count())
        .where(m.Job.organization_id == organization_id)
        .group_by(m.Job.lifecycle_status)
    ).all()
    application_rows = db.execute(
        select(m.Application.status, func.count())
        .join(m.Job, m.Job.id == m.Application.job_id)
        .where(m.Job.organization_id == organization_id)
        .group_by(m.Application.status)
    ).all()
    offer_rows = db.execute(
        select(m.Offer.status, func.count())
        .join(m.Application, m.Application.id == m.Offer.application_id)
        .join(m.Job, m.Job.id == m.Application.job_id)
        .where(m.Job.organization_id == organization_id)
        .group_by(m.Offer.status)
    ).all()
    attendance_rows = db.execute(
        select(m.AttendanceRecord.status, func.count(), func.coalesce(func.sum(m.AttendanceRecord.hours), 0))
        .join(m.Employee, m.Employee.id == m.AttendanceRecord.employee_id)
        .where(m.Employee.organization_id == organization_id)
        .group_by(m.AttendanceRecord.status)
    ).all()
    return {
        "employee_status": {status: count for status, count in status_rows},
        "leave_status": {status: count for status, count in leave_rows},
        "payroll_status": {status: count for status, count in payroll_rows},
        "job_lifecycle": {status: count for status, count in job_rows},
        "application_status": {status: count for status, count in application_rows},
        "offer_status": {status: count for status, count in offer_rows},
        "attendance_status": {
            status: {"records": count, "hours": float(hours)} for status, count, hours in attendance_rows
        },
    }


@router.get("/offers")
def offers(user=Depends(require_permission("employees.read")), db=Depends(get_db)):
    """List organization-owned offers so accepted recruitment records can enter onboarding."""
    rows = db.execute(
        select(m.Offer, m.Application, m.Job, m.User)
        .join(m.Application, m.Application.id == m.Offer.application_id)
        .join(m.Job, m.Job.id == m.Application.job_id)
        .join(m.User, m.User.id == m.Application.user_id)
        .where(m.Job.organization_id == org_id(user))
        .order_by(m.Offer.created_at.desc())
    ).all()
    return {
        "items": [
            {
                "id": offer.id,
                "application_id": application.id,
                "candidate_user_id": candidate.id,
                "candidate_email": candidate.email,
                "job_id": job.id,
                "job_title": job.title,
                "title": offer.title,
                "salary": offer.salary,
                "currency": offer.currency,
                "start_date": offer.start_date.isoformat() if offer.start_date else None,
                "expires_at": offer.expires_at.isoformat() if offer.expires_at else None,
                "status": offer.status,
            }
            for offer, application, job, candidate in rows
        ]
    }


@router.post("/offers/{offer_id}/convert-to-employee", status_code=201)
def convert_offer_to_employee(
    offer_id: str, data: s.EmployeeInput, user=Depends(require_permission("employees.manage")), db=Depends(get_db)
):
    """Convert an accepted offer into one organization-scoped onboarding employee record."""
    row = db.execute(
        select(m.Offer, m.Application, m.Job)
        .join(m.Application, m.Application.id == m.Offer.application_id)
        .join(m.Job, m.Job.id == m.Application.job_id)
        .where(m.Offer.id == offer_id, m.Job.organization_id == org_id(user))
    ).first()
    if not row:
        raise HTTPException(404, "Offer not found")
    offer, application, job = row
    if offer.status != "ACCEPTED" or application.status != "OFFER_ACCEPTED":
        raise HTTPException(409, "Only an accepted offer can start onboarding")
    if data.user_id != application.user_id:
        raise HTTPException(422, "Employee user must be the accepted offer candidate")
    if db.scalar(
        select(m.Employee.id).where(m.Employee.organization_id == org_id(user), m.Employee.user_id == data.user_id)
    ):
        raise HTTPException(409, "Candidate is already linked to an employee")
    if db.scalar(
        select(m.Employee.id).where(
            m.Employee.organization_id == org_id(user), m.Employee.employee_number == data.employee_number
        )
    ):
        raise HTTPException(409, "Employee number already exists in this organization")
    if data.unit_id and not db.scalar(
        select(m.OrganizationUnit).where(
            m.OrganizationUnit.id == data.unit_id, m.OrganizationUnit.organization_id == org_id(user)
        )
    ):
        raise HTTPException(422, "Employee unit does not belong to this organization")
    if data.position_id and not db.scalar(
        select(m.Position).where(m.Position.id == data.position_id, m.Position.organization_id == org_id(user))
    ):
        raise HTTPException(422, "Employee position does not belong to this organization")
    profile = {
        **data.profile,
        "source_offer_id": offer.id,
        "source_application_id": application.id,
        "offer_title": offer.title,
        "offer_salary": offer.salary,
        "offer_currency": offer.currency,
    }
    employee = m.Employee(
        organization_id=org_id(user),
        user_id=data.user_id,
        employee_number=data.employee_number,
        unit_id=data.unit_id,
        position_id=data.position_id,
        manager_id=data.manager_id,
        employment_type=data.employment_type,
        joined_at=data.joined_at or offer.start_date,
        profile=profile,
        status="ONBOARDING",
    )
    db.add(employee)
    audit(
        db,
        user.id,
        "offer.converted_to_employee",
        offer.id,
        employee_number=data.employee_number,
        application_id=application.id,
    )
    db.commit()
    db.refresh(employee)
    return {
        "id": employee.id,
        "employee_number": employee.employee_number,
        "status": employee.status,
        "offer_id": offer.id,
        "application_id": application.id,
    }


@router.get("/launch-readiness")
def launch_readiness(user=Depends(require_permission("reports.read")), db=Depends(get_db)):
    organization_id = org_id(user)
    org = db.get(m.Organization, organization_id)
    launch_controls = (org.org_metadata or {}).get("launch_controls", {}) if org else {}
    checks = {
        "organization_scoped_data": True,
        "rbac_and_audit": True,
        "employee_lifecycle": bool(
            db.scalar(select(func.count()).select_from(m.Employee).where(m.Employee.organization_id == organization_id))
            or 0
        ),
        "compliance_records": bool(
            db.scalar(
                select(func.count())
                .select_from(m.EmployeeDocument)
                .where(m.EmployeeDocument.organization_id == organization_id)
            )
            or 0
        ),
        "retention_policies": bool(
            db.scalar(
                select(func.count())
                .select_from(m.RetentionPolicy)
                .where(m.RetentionPolicy.organization_id == organization_id)
            )
            or 0
        ),
        "staging_deployment": bool(launch_controls.get("staging_deployment", {}).get("complete")),
        "hosted_ci": bool(launch_controls.get("hosted_ci", {}).get("complete")),
        "browser_e2e": bool(launch_controls.get("browser_e2e", {}).get("complete")),
        "legal_signoff": bool(launch_controls.get("legal_signoff", {}).get("complete")),
        "external_penetration_test": bool(launch_controls.get("external_penetration_test", {}).get("complete")),
        "backup_restore_rehearsal": bool(launch_controls.get("backup_restore_rehearsal", {}).get("complete")),
    }
    return {
        "ready": all(checks.values()),
        "checks": checks,
        "evidence": launch_controls,
        "blocking_checks": [key for key, value in checks.items() if not value],
    }


@router.patch("/launch-controls")
def update_launch_control(
    data: s.LaunchEvidenceInput, user=Depends(require_permission("organization.manage")), db=Depends(get_db)
):
    organization_id = org_id(user)
    org = db.get(m.Organization, organization_id)
    if data.check not in LAUNCH_CONTROL_KEYS:
        raise HTTPException(422, "Unknown launch control")
    if data.complete and not data.evidence.strip():
        raise HTTPException(422, "Evidence is required when marking a launch control complete")
    controls = {**((org.org_metadata or {}).get("launch_controls", {}))}
    controls[data.check] = {
        "complete": data.complete,
        "evidence": data.evidence.strip(),
        "updated_by": user.id,
        "updated_at": m.utcnow().isoformat(),
    }
    org.org_metadata = {**(org.org_metadata or {}), "launch_controls": controls}
    audit(
        db,
        user.id,
        "launch.control.updated",
        org.id,
        check=data.check,
        complete=data.complete,
        evidence=data.evidence.strip(),
    )
    db.commit()
    return {"check": data.check, "control": controls[data.check]}


@router.get("/retention-policies")
def retention_policies(user=Depends(require_permission("documents.read")), db=Depends(get_db)):
    rows = db.scalars(
        select(m.RetentionPolicy)
        .where(m.RetentionPolicy.organization_id == org_id(user))
        .order_by(m.RetentionPolicy.data_category)
    ).all()
    return {
        "items": [
            {
                "id": row.id,
                "data_category": row.data_category,
                "retention_days": row.retention_days,
                "auto_delete": row.auto_delete,
                "legal_hold_exempt": row.legal_hold_exempt,
                "description": row.description,
            }
            for row in rows
        ]
    }


@router.put("/retention-policies")
def save_retention_policy(
    data: s.RetentionPolicyInput, user=Depends(require_permission("organization.manage")), db=Depends(get_db)
):
    organization_id = org_id(user)
    row = db.scalar(
        select(m.RetentionPolicy).where(
            m.RetentionPolicy.organization_id == organization_id, m.RetentionPolicy.data_category == data.data_category
        )
    )
    if not row:
        row = m.RetentionPolicy(organization_id=organization_id, data_category=data.data_category)
        db.add(row)
    for key, value in data.model_dump().items():
        setattr(row, key, value)
    audit(
        db,
        user.id,
        "compliance.retention_policy.saved",
        row.id,
        data_category=row.data_category,
        retention_days=row.retention_days,
        auto_delete=row.auto_delete,
    )
    db.commit()
    db.refresh(row)
    return {
        "id": row.id,
        "data_category": row.data_category,
        "retention_days": row.retention_days,
        "auto_delete": row.auto_delete,
        "legal_hold_exempt": row.legal_hold_exempt,
        "description": row.description,
    }


@router.get("/employees")
def employees(user=Depends(require_permission("employees.read")), db=Depends(get_db)):
    rows = db.scalars(
        select(m.Employee).where(m.Employee.organization_id == org_id(user)).order_by(m.Employee.employee_number)
    ).all()
    return {
        "items": [
            {
                "id": x.id,
                "user_id": x.user_id,
                "employee_number": x.employee_number,
                "status": x.status,
                "employment_type": x.employment_type,
                "unit_id": x.unit_id,
                "unit_name": db.get(m.OrganizationUnit, x.unit_id).name
                if x.unit_id and db.get(m.OrganizationUnit, x.unit_id)
                else None,
                "position_id": x.position_id,
                "position_title": db.get(m.Position, x.position_id).title
                if x.position_id and db.get(m.Position, x.position_id)
                else None,
                "manager_id": x.manager_id,
                "manager_employee_number": db.get(m.Employee, x.manager_id).employee_number
                if x.manager_id and db.get(m.Employee, x.manager_id)
                else None,
                "joined_at": x.joined_at.isoformat() if x.joined_at else None,
            }
            for x in rows
        ]
    }


@router.get("/onboarding")
def onboarding_queue(
    status: str | None = Query(default=None),
    user=Depends(require_permission("employees.read")),
    db=Depends(get_db),
):
    """List organization-scoped pre-onboarding records for the HR queue."""
    query = select(m.Employee).where(m.Employee.organization_id == org_id(user))
    if status:
        query = query.where(m.Employee.status == status.upper())
    rows = db.scalars(query.order_by(m.Employee.created_at.desc())).all()
    return {
        "items": [
            {
                "id": row.id,
                "employee_number": row.employee_number,
                "status": row.status,
                "joined_at": row.joined_at.isoformat() if row.joined_at else None,
                "onboarding_review": (row.profile or {}).get("onboarding_review"),
            }
            for row in rows
        ]
    }


@router.post("/employees", status_code=201)
def create_employee(data: s.EmployeeInput, user=Depends(require_permission("employees.manage")), db=Depends(get_db)):
    linked_user = db.get(m.User, data.user_id)
    if not linked_user or linked_user.organization_id != org_id(user):
        raise HTTPException(422, "Employee user must belong to this organization")
    if db.scalar(
        select(m.Employee.id).where(
            m.Employee.organization_id == org_id(user), m.Employee.employee_number == data.employee_number
        )
    ):
        raise HTTPException(409, "Employee number already exists in this organization")
    if db.scalar(
        select(m.Employee.id).where(m.Employee.organization_id == org_id(user), m.Employee.user_id == data.user_id)
    ):
        raise HTTPException(409, "User is already linked to an employee in this organization")
    if data.unit_id and not db.scalar(
        select(m.OrganizationUnit).where(
            m.OrganizationUnit.id == data.unit_id, m.OrganizationUnit.organization_id == org_id(user)
        )
    ):
        raise HTTPException(422, "Employee unit does not belong to this organization")
    if data.position_id and not db.scalar(
        select(m.Position).where(m.Position.id == data.position_id, m.Position.organization_id == org_id(user))
    ):
        raise HTTPException(422, "Employee position does not belong to this organization")
    if data.manager_id and not db.scalar(
        select(m.Employee).where(m.Employee.id == data.manager_id, m.Employee.organization_id == org_id(user))
    ):
        raise HTTPException(422, "Employee manager does not belong to this organization")
    row = m.Employee(organization_id=org_id(user), status="ONBOARDING", **data.model_dump())
    db.add(row)
    audit(db, user.id, "employee.created", row.id, employee_number=row.employee_number)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "employee_number": row.employee_number, "status": row.status}


@router.post("/employees/import")
def import_employees(data: s.EmployeeBulkImportInput, user=Depends(require_permission("employees.manage")), db=Depends(get_db)):
    organization_id = org_id(user)
    employee_numbers = [row.employee_number for row in data.rows]
    errors = []
    if len(set(employee_numbers)) != len(employee_numbers):
        errors.append({"row": 0, "errors": ["Duplicate employee number in import"]})
    existing = set(db.scalars(select(m.Employee.employee_number).where(m.Employee.organization_id == organization_id, m.Employee.employee_number.in_(employee_numbers))).all())
    for index, row in enumerate(data.rows, start=1):
        row_errors = []
        linked_user = db.get(m.User, row.user_id)
        if not linked_user or linked_user.organization_id != organization_id:
            row_errors.append("Employee user must belong to this organization")
        if row.employee_number in existing:
            row_errors.append("Employee number already exists in this organization")
        if db.scalar(select(m.Employee.id).where(m.Employee.organization_id == organization_id, m.Employee.user_id == row.user_id)):
            row_errors.append("User is already linked to an employee in this organization")
        if row_errors:
            errors.append({"row": index, "employee_number": row.employee_number, "errors": row_errors})
    if errors or data.dry_run:
        return {"dry_run": data.dry_run, "total": len(data.rows), "valid": len(data.rows) - len(errors), "invalid": len(errors), "errors": errors}
    created = []
    for row in data.rows:
        employee = m.Employee(organization_id=organization_id, status="ONBOARDING", **row.model_dump())
        db.add(employee)
        db.flush()
        audit(db, user.id, "employee.imported", employee.id, employee_number=employee.employee_number)
        created.append({"id": employee.id, "employee_number": employee.employee_number, "status": employee.status})
    db.commit()
    return {"dry_run": False, "total": len(data.rows), "valid": len(created), "invalid": 0, "items": created}


@router.get("/employees/{employee_id}")
def employee(employee_id: str, user=Depends(require_permission("employees.read")), db=Depends(get_db)):
    row = employee_for(db, user, employee_id)
    docs = db.scalars(select(m.EmployeeDocument).where(m.EmployeeDocument.employee_id == row.id)).all()
    salary = db.scalars(
        select(m.SalaryStructure).where(m.SalaryStructure.employee_id == row.id, m.SalaryStructure.status == "ACTIVE")
    ).all()
    unit = db.get(m.OrganizationUnit, row.unit_id) if row.unit_id else None
    position = db.get(m.Position, row.position_id) if row.position_id else None
    manager = db.get(m.Employee, row.manager_id) if row.manager_id else None
    return {
        "employee": {
            "id": row.id,
            "user_id": row.user_id,
            "employee_number": row.employee_number,
            "status": row.status,
            "employment_type": row.employment_type,
            "profile": row.profile,
            "joined_at": row.joined_at.isoformat() if row.joined_at else None,
            "unit": {"id": unit.id, "name": unit.name, "unit_type": unit.unit_type}
            if unit and unit.organization_id == org_id(user)
            else None,
            "position": {"id": position.id, "title": position.title, "level": position.level}
            if position and position.organization_id == org_id(user)
            else None,
            "manager": {"id": manager.id, "employee_number": manager.employee_number}
            if manager and manager.organization_id == org_id(user)
            else None,
        },
        "documents": [
            {
                "id": d.id,
                "type": d.document_type,
                "status": d.status,
                "expires_at": d.expires_at.isoformat() if d.expires_at else None,
            }
            for d in docs
        ],
        "salary": [
            {
                "id": x.id,
                "currency": x.currency,
                "components": x.components,
                "effective_from": x.effective_from.isoformat(),
            }
            for x in salary
        ],
    }


@router.get("/employees/{employee_id}/benefits")
def employee_benefits(employee_id: str, user=Depends(require_permission("employees.read")), db=Depends(get_db)):
    row = employee_for(db, user, employee_id)
    return {"employee_id": row.id, "benefits": benefits_from_profile(row.profile)}


@router.put("/employees/{employee_id}/benefits")
def save_employee_benefits(employee_id: str, data: s.EmployeeBenefitsInput, user=Depends(require_permission("employees.manage")), db=Depends(get_db)):
    row = employee_for(db, user, employee_id)
    benefits = data.model_dump()
    row.profile = merge_benefits(row.profile, benefits)
    audit(db, user.id, "employee.benefits.updated", row.id, employee_id=row.id)
    db.commit()
    return {"employee_id": row.id, "benefits": benefits}


@router.get("/it-declarations")
def it_declarations(user=Depends(require_permission("payroll.read")), db=Depends(get_db)):
    rows = db.scalars(select(m.ItDeclaration).where(m.ItDeclaration.organization_id == org_id(user)).order_by(m.ItDeclaration.created_at.desc())).all()
    return {"items": [{"id": row.id, "employee_id": row.employee_id, "financial_year": row.financial_year, "tax_regime": row.tax_regime, "components": row.components, "total_declared": row.total_declared, "status": row.status, "review_note": row.review_note} for row in rows]}


@router.get("/it-declarations/{employee_id}/form16")
def form16_summary(employee_id: str, financial_year: str, user=Depends(require_permission("payroll.read")), db=Depends(get_db)):
    employee_for(db, user, employee_id)
    try:
        start_year = int(financial_year[:4])
        if financial_year != f"{start_year}-{str((start_year + 1) % 100).zfill(2)}":
            raise ValueError
    except (ValueError, IndexError):
        raise HTTPException(422, "Financial year must use YYYY-YY format") from None
    start = datetime(start_year, 4, 1)
    end = datetime(start_year + 1, 4, 1)
    entries = db.scalars(
        select(m.PayrollEntry, m.PayrollRun)
        .join(m.PayrollRun, m.PayrollRun.id == m.PayrollEntry.payroll_run_id)
        .where(m.PayrollEntry.employee_id == employee_id, m.PayrollRun.organization_id == org_id(user), m.PayrollRun.period_end >= start, m.PayrollRun.period_end < end, m.PayrollRun.status.in_(["APPROVED", "PAID"]))
    ).all()
    declaration = db.scalar(select(m.ItDeclaration).where(m.ItDeclaration.organization_id == org_id(user), m.ItDeclaration.employee_id == employee_id, m.ItDeclaration.financial_year == financial_year, m.ItDeclaration.status == "APPROVED"))
    gross = round(sum(entry.gross for entry, _ in entries), 2)
    deductions = round(sum(sum((entry.deductions or {}).values()) for entry, _ in entries), 2)
    net = round(sum(entry.net for entry, _ in entries), 2)
    return {"employee_id": employee_id, "financial_year": financial_year, "payroll_periods": len(entries), "gross_income": gross, "payroll_deductions": deductions, "net_income": net, "approved_declarations": declaration.components if declaration else {}, "approved_declaration_total": declaration.total_declared if declaration else 0}


@router.post("/self-service/it-declarations", status_code=201)
def submit_it_declaration(data: s.ItDeclarationInput, user=Depends(current_user), db=Depends(get_db)):
    employee = db.scalar(select(m.Employee).where(m.Employee.user_id == user.id, m.Employee.organization_id == org_id(user)))
    if not employee:
        raise HTTPException(404, "Employee profile not found")
    row = db.scalar(select(m.ItDeclaration).where(m.ItDeclaration.organization_id == org_id(user), m.ItDeclaration.employee_id == employee.id, m.ItDeclaration.financial_year == data.financial_year))
    if row and row.status in {"SUBMITTED", "APPROVED"}:
        raise HTTPException(409, "A submitted declaration already exists for this financial year")
    row = row or m.ItDeclaration(organization_id=org_id(user), employee_id=employee.id, financial_year=data.financial_year)
    row.tax_regime, row.components = data.tax_regime, data.components
    row.total_declared, row.status, row.review_note = round(sum(data.components.values()), 2), "SUBMITTED", ""
    db.add(row)
    audit(db, user.id, "payroll.it_declaration.submitted", row.id, employee_id=employee.id, financial_year=data.financial_year)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "financial_year": row.financial_year, "total_declared": row.total_declared, "status": row.status}


@router.get("/self-service/it-declarations")
def self_service_it_declarations(user=Depends(current_user), db=Depends(get_db)):
    employee = db.scalar(select(m.Employee).where(m.Employee.user_id == user.id, m.Employee.organization_id == org_id(user)))
    if not employee:
        raise HTTPException(404, "Employee profile not found")
    rows = db.scalars(select(m.ItDeclaration).where(m.ItDeclaration.organization_id == org_id(user), m.ItDeclaration.employee_id == employee.id).order_by(m.ItDeclaration.financial_year.desc())).all()
    return {"items": [{"id": row.id, "financial_year": row.financial_year, "tax_regime": row.tax_regime, "components": row.components, "total_declared": row.total_declared, "status": row.status, "review_note": row.review_note} for row in rows]}


@router.post("/it-declarations/{declaration_id}/decision")
def decide_it_declaration(declaration_id: str, data: s.ItDeclarationDecisionInput, user=Depends(require_permission("payroll.manage")), db=Depends(get_db)):
    row = db.scalar(select(m.ItDeclaration).where(m.ItDeclaration.id == declaration_id, m.ItDeclaration.organization_id == org_id(user)))
    if not row:
        raise HTTPException(404, "IT declaration not found")
    if row.status != "SUBMITTED":
        raise HTTPException(409, "Only submitted declarations can be reviewed")
    if data.decision == "REJECTED" and not data.note.strip():
        raise HTTPException(422, "A rejection note is required")
    row.status, row.review_note = data.decision, data.note
    audit(db, user.id, "payroll.it_declaration.reviewed", row.id, decision=data.decision)
    db.commit()
    return {"id": row.id, "status": row.status, "review_note": row.review_note}


@router.get("/it-declarations/{declaration_id}/proofs")
def list_it_proofs(declaration_id: str, user=Depends(require_permission("payroll.read")), db=Depends(get_db)):
    declaration = db.scalar(select(m.ItDeclaration).where(m.ItDeclaration.id == declaration_id, m.ItDeclaration.organization_id == org_id(user)))
    if not declaration:
        raise HTTPException(404, "IT declaration not found")
    rows = db.scalars(select(m.ItProofDocument).where(m.ItProofDocument.declaration_id == declaration_id).order_by(m.ItProofDocument.created_at)).all()
    return {"items": [{"id": x.id, "component": x.component, "file_name": x.file_name, "vouched_amount": x.vouched_amount, "status": x.status, "review_note": x.review_note} for x in rows]}


@router.post("/self-service/it-declarations/proofs", status_code=201)
def submit_it_proof(data: s.ItProofDocumentInput, user=Depends(current_user), db=Depends(get_db)):
    employee = db.scalar(select(m.Employee).where(m.Employee.user_id == user.id, m.Employee.organization_id == org_id(user)))
    declaration = db.scalar(select(m.ItDeclaration).where(m.ItDeclaration.id == data.declaration_id, m.ItDeclaration.organization_id == org_id(user), m.ItDeclaration.employee_id == employee.id if employee else ""))
    if not employee or not declaration:
        raise HTTPException(404, "IT declaration not found")
    if declaration.status not in {"SUBMITTED", "APPROVED"}:
        raise HTTPException(409, "Submit the IT declaration before uploading proof")
    row = m.ItProofDocument(organization_id=org_id(user), declaration_id=declaration.id, employee_id=employee.id, **data.model_dump())
    db.add(row); audit(db, user.id, "payroll.it_proof.submitted", row.id, declaration_id=declaration.id); db.commit(); db.refresh(row)
    return {"id": row.id, "status": row.status}


@router.post("/it-declarations/proofs/{proof_id}/decision")
def decide_it_proof(proof_id: str, data: s.ItProofDecisionInput, user=Depends(require_permission("payroll.manage")), db=Depends(get_db)):
    row = db.scalar(select(m.ItProofDocument).where(m.ItProofDocument.id == proof_id, m.ItProofDocument.organization_id == org_id(user)))
    if not row:
        raise HTTPException(404, "IT proof document not found")
    if row.status not in {"SUBMITTED", "PENDING"}:
        raise HTTPException(409, "IT proof document was already reviewed")
    if data.decision == "REJECTED" and not data.note.strip():
        raise HTTPException(422, "A rejection note is required")
    row.status, row.review_note = data.decision, data.note
    if data.vouched_amount is not None: row.vouched_amount = data.vouched_amount
    audit(db, user.id, "payroll.it_proof.reviewed", row.id, decision=data.decision); db.commit()
    return {"id": row.id, "status": row.status, "vouched_amount": row.vouched_amount, "review_note": row.review_note}


@router.patch("/employees/{employee_id}")
def update_employee(
    employee_id: str,
    data: s.EmployeeProfileUpdateInput,
    user=Depends(require_permission("employees.manage")),
    db=Depends(get_db),
):
    row = employee_for(db, user, employee_id)
    before = {
        "status": row.status,
        "unit_id": row.unit_id,
        "position_id": row.position_id,
        "manager_id": row.manager_id,
        "profile": row.profile,
    }
    values = data.model_dump(exclude_unset=True)
    requested_status = values.get("status")
    if requested_status and requested_status != row.status:
        exit_completed = bool(
            db.scalar(select(m.ExitCase.id).where(m.ExitCase.employee_id == row.id, m.ExitCase.status == "COMPLETED"))
        )
        validate_employee_status_transition(row.status, requested_status, exit_completed)
    if values.get("unit_id") and not db.scalar(
        select(m.OrganizationUnit).where(
            m.OrganizationUnit.id == values["unit_id"], m.OrganizationUnit.organization_id == org_id(user)
        )
    ):
        raise HTTPException(422, "Employee unit does not belong to this organization")
    if values.get("position_id") and not db.scalar(
        select(m.Position).where(m.Position.id == values["position_id"], m.Position.organization_id == org_id(user))
    ):
        raise HTTPException(422, "Employee position does not belong to this organization")
    if values.get("manager_id") == row.id:
        raise HTTPException(422, "Employee cannot manage themselves")
    if values.get("manager_id") and not db.scalar(
        select(m.Employee).where(m.Employee.id == values["manager_id"], m.Employee.organization_id == org_id(user))
    ):
        raise HTTPException(422, "Employee manager does not belong to this organization")
    for key, value in values.items():
        setattr(row, key, value)
    audit(db, user.id, "employee.profile.updated", row.id, before=before, after=values)
    db.commit()
    return {
        "id": row.id,
        "status": row.status,
        "unit_id": row.unit_id,
        "position_id": row.position_id,
        "manager_id": row.manager_id,
        "profile": row.profile,
    }


@router.post("/employees/{employee_id}/onboarding/complete")
def complete_onboarding(
    employee_id: str,
    data: s.OnboardingCompletionInput,
    user=Depends(require_permission("employees.manage")),
    db=Depends(get_db),
):
    row = employee_for(db, user, employee_id)
    if row.status != "ONBOARDING":
        raise HTTPException(409, "Employee is not awaiting onboarding completion")
    row.status = "ACTIVE"
    row.profile = {**(row.profile or {}), "onboarding_checklist": data.checklist, "onboarding_note": data.note}
    audit(db, user.id, "employee.onboarding.completed", row.id, checklist=data.checklist)
    db.commit()
    return {"id": row.id, "status": row.status, "profile": row.profile}


@router.post("/employees/{employee_id}/confirmation/submit", status_code=201)
def submit_employee_confirmation(
    employee_id: str,
    data: s.EmployeeConfirmationInput,
    user=Depends(require_permission("employees.manage")),
    db=Depends(get_db),
):
    """Submit an employee confirmation evaluation for independent HR approval."""
    row = employee_for(db, user, employee_id)
    if row.status != "ONBOARDING":
        raise HTTPException(409, "Only onboarding employees can be submitted for confirmation")
    evaluation = data.model_dump(mode="json")
    row.profile = {**(row.profile or {}), "confirmation_evaluation": evaluation}
    approval = queue_approval(
        db,
        user.id,
        org_id(user),
        "EMPLOYEE_CONFIRMATION",
        "EMPLOYEE_CONFIRMATION",
        row.id,
        f"Confirmation review submitted for employee {row.employee_number}",
        evaluation,
    )
    audit(db, user.id, "employee.confirmation.submitted", row.id, recommendation=data.recommendation)
    db.commit()
    return {"employee_id": row.id, "approval_id": approval.id, "status": approval.status, "evaluation": evaluation}


@router.put("/employees/{employee_id}/onboarding/review")
def save_onboarding_review(
    employee_id: str,
    data: s.OnboardingReviewInput,
    user=Depends(require_permission("employees.manage")),
    db=Depends(get_db),
):
    """Save the reviewed pre-onboarding form without activating the employee."""
    row = employee_for(db, user, employee_id)
    if row.status in {"EXIT_PENDING", "EXITED"}:
        raise HTTPException(409, "Exited employees cannot be edited through onboarding")
    onboarding = data.model_dump(mode="json")
    if data.same_as_permanent_address:
        onboarding["present_address"] = data.permanent_address
    row.profile = {**(row.profile or {}), "onboarding_review": onboarding}
    if data.joining_date is not None:
        row.joined_at = data.joining_date
    audit(db, user.id, "employee.onboarding.review_saved", row.id, fields=list(onboarding.keys()))
    db.commit()
    return {"id": row.id, "status": row.status, "onboarding_review": onboarding}


@router.get("/employees/{employee_id}/onboarding/letters")
def onboarding_letters(
    employee_id: str,
    user=Depends(require_permission("employees.read")),
    db=Depends(get_db),
):
    row = employee_for(db, user, employee_id)
    letters = (row.profile or {}).get("onboarding_letters", {})
    return {"employee_id": row.id, "items": [{"letter_type": key, **value} for key, value in letters.items()]}


@router.post("/employees/{employee_id}/onboarding/letters/release")
def release_onboarding_letter(
    employee_id: str,
    data: s.OnboardingLetterReleaseInput,
    user=Depends(require_permission("employees.manage")),
    db=Depends(get_db),
):
    row = employee_for(db, user, employee_id)
    source_offer_id = (row.profile or {}).get("source_offer_id")
    if not source_offer_id:
        raise HTTPException(409, "Employee is not linked to an accepted offer")
    offer = db.get(m.Offer, source_offer_id)
    if not offer or offer.status != "ACCEPTED":
        raise HTTPException(409, "An accepted offer is required before releasing onboarding letters")
    letters = dict((row.profile or {}).get("onboarding_letters", {}))
    if data.letter_type in letters and letters[data.letter_type].get("status") == "RELEASED":
        raise HTTPException(409, "This onboarding letter has already been released")
    letters[data.letter_type] = {
        "status": "RELEASED",
        "released_at": m.utcnow().isoformat(),
        "released_by": user.id,
        "mail_cc": data.mail_cc,
        "note": data.note,
        "offer_id": offer.id,
    }
    row.profile = {**(row.profile or {}), "onboarding_letters": letters}
    audit(db, user.id, "employee.onboarding.letter_released", row.id, letter_type=data.letter_type)
    db.commit()
    return {"employee_id": row.id, "letter_type": data.letter_type, **letters[data.letter_type]}


@router.post("/employees/{employee_id}/salary", status_code=201)
def add_salary(
    employee_id: str, data: s.SalaryInput, user=Depends(require_permission("payroll.manage")), db=Depends(get_db)
):
    row = employee_for(db, user, employee_id)
    earnings_total = sum(value for key, value in data.components.items() if not key.startswith("deduction_"))
    deductions_total = sum(value for key, value in data.components.items() if key.startswith("deduction_"))
    if (
        not data.components
        or any(value < 0 for value in data.components.values())
        or earnings_total <= 0
        or deductions_total > earnings_total
    ):
        raise HTTPException(
            422, "Salary components must contain positive earnings and deductions cannot exceed earnings"
        )
    db.query(m.SalaryStructure).filter(
        m.SalaryStructure.employee_id == row.id, m.SalaryStructure.status == "ACTIVE"
    ).update({"status": "SUPERSEDED"})
    salary = m.SalaryStructure(employee_id=row.id, organization_id=org_id(user), **data.model_dump())
    db.add(salary)
    audit(db, user.id, "employee.salary.created", salary.id, employee_id=row.id)
    db.commit()
    db.refresh(salary)
    return {"id": salary.id, "status": salary.status}


@router.get("/employees/{employee_id}/salary/history")
def salary_history(employee_id: str, user=Depends(require_permission("payroll.read")), db=Depends(get_db)):
    row = employee_for(db, user, employee_id)
    salaries = db.scalars(
        select(m.SalaryStructure)
        .where(m.SalaryStructure.employee_id == row.id, m.SalaryStructure.organization_id == org_id(user))
        .order_by(m.SalaryStructure.effective_from.desc(), m.SalaryStructure.created_at.desc())
    ).all()
    return {
        "employee_id": row.id,
        "items": [
            {
                "id": salary.id,
                "currency": salary.currency,
                "components": salary.components,
                "effective_from": salary.effective_from.isoformat(),
                "effective_to": salary.effective_to.isoformat() if salary.effective_to else None,
                "status": salary.status,
            }
            for salary in salaries
        ],
    }


@router.post("/employees/{employee_id}/salary/{salary_id}/release")
def release_salary(employee_id: str, salary_id: str, user=Depends(require_permission("payroll.manage")), db=Depends(get_db)):
    row = employee_for(db, user, employee_id)
    salary = db.scalar(
        select(m.SalaryStructure).where(
            m.SalaryStructure.id == salary_id,
            m.SalaryStructure.employee_id == row.id,
            m.SalaryStructure.organization_id == org_id(user),
        )
    )
    if not salary:
        raise HTTPException(404, "Salary structure not found")
    if salary.status != "ACTIVE":
        raise HTTPException(409, "Only an active salary structure can be released")
    salary.status = "RELEASED"
    salary.effective_to = m.utcnow()
    audit(db, user.id, "employee.salary.released", salary.id, employee_id=row.id)
    db.commit()
    return {"id": salary.id, "status": salary.status, "effective_to": salary.effective_to.isoformat()}


@router.get("/payroll/advances")
def payroll_advances(employee_id: str | None = None, user=Depends(require_permission("payroll.read")), db=Depends(get_db)):
    query = select(m.PayrollAdvance).where(m.PayrollAdvance.organization_id == org_id(user))
    if employee_id:
        query = query.where(m.PayrollAdvance.employee_id == employee_id)
    rows = db.scalars(query.order_by(m.PayrollAdvance.created_at.desc())).all()
    return {"items": [{"id": row.id, "employee_id": row.employee_id, "amount": row.amount, "installments": row.installments, "outstanding": row.outstanding, "status": row.status, "note": row.note} for row in rows]}


@router.get("/payroll/adjustments")
def payroll_adjustments(employee_id: str | None = None, user=Depends(require_permission("payroll.read")), db=Depends(get_db)):
    query = select(m.PayrollAdjustment).where(m.PayrollAdjustment.organization_id == org_id(user))
    if employee_id:
        query = query.where(m.PayrollAdjustment.employee_id == employee_id)
    rows = db.scalars(query.order_by(m.PayrollAdjustment.period_year.desc(), m.PayrollAdjustment.period_month.desc())).all()
    return {"items": [{"id": row.id, "employee_id": row.employee_id, "adjustment_type": row.adjustment_type, "amount": row.amount, "period_year": row.period_year, "period_month": row.period_month, "status": row.status, "note": row.note} for row in rows]}


@router.post("/payroll/adjustments", status_code=201)
def create_payroll_adjustment(data: s.PayrollAdjustmentInput, user=Depends(require_permission("payroll.manage")), db=Depends(get_db)):
    employee = employee_for(db, user, data.employee_id)
    adjustment = m.PayrollAdjustment(organization_id=org_id(user), **data.model_dump())
    db.add(adjustment)
    audit(db, user.id, "payroll.adjustment.created", adjustment.id, employee_id=employee.id, adjustment_type=data.adjustment_type, amount=data.amount)
    db.commit()
    db.refresh(adjustment)
    return {"id": adjustment.id, "employee_id": adjustment.employee_id, "adjustment_type": adjustment.adjustment_type, "amount": adjustment.amount, "status": adjustment.status}


@router.post("/payroll/adjustments/{adjustment_id}/approve")
def approve_payroll_adjustment(adjustment_id: str, user=Depends(require_permission("payroll.manage")), db=Depends(get_db)):
    adjustment = db.scalar(select(m.PayrollAdjustment).where(m.PayrollAdjustment.id == adjustment_id, m.PayrollAdjustment.organization_id == org_id(user)))
    if not adjustment:
        raise HTTPException(404, "Payroll adjustment not found")
    if adjustment.status != "PENDING":
        raise HTTPException(409, "Only pending payroll adjustments can be approved")
    adjustment.status = "APPROVED"
    audit(db, user.id, "payroll.adjustment.approved", adjustment.id, employee_id=adjustment.employee_id)
    db.commit()
    return {"id": adjustment.id, "status": adjustment.status}


@router.post("/payroll/advances", status_code=201)
def create_payroll_advance(data: s.PayrollAdvanceInput, user=Depends(require_permission("payroll.manage")), db=Depends(get_db)):
    employee = employee_for(db, user, data.employee_id)
    advance = m.PayrollAdvance(organization_id=org_id(user), employee_id=employee.id, amount=data.amount, installments=data.installments, outstanding=data.amount, note=data.note)
    db.add(advance)
    audit(db, user.id, "payroll.advance.created", advance.id, employee_id=employee.id, amount=data.amount)
    db.commit()
    db.refresh(advance)
    return {"id": advance.id, "employee_id": advance.employee_id, "amount": advance.amount, "outstanding": advance.outstanding, "status": advance.status}


@router.post("/payroll/advances/{advance_id}/release")
def release_payroll_advance(advance_id: str, user=Depends(require_permission("payroll.manage")), db=Depends(get_db)):
    advance = db.scalar(select(m.PayrollAdvance).where(m.PayrollAdvance.id == advance_id, m.PayrollAdvance.organization_id == org_id(user)))
    if not advance:
        raise HTTPException(404, "Payroll advance not found")
    if advance.status != "ACTIVE":
        raise HTTPException(409, "Only an active payroll advance can be released")
    advance.status = "RELEASED"
    audit(db, user.id, "payroll.advance.released", advance.id, employee_id=advance.employee_id)
    db.commit()
    return {"id": advance.id, "status": advance.status}


@router.get("/leave/policies")
def leave_policies(user=Depends(require_permission("leave.read")), db=Depends(get_db)):
    rows = db.scalars(
        select(m.LeavePolicy).where(m.LeavePolicy.organization_id == org_id(user), m.LeavePolicy.active.is_(True))
    ).all()
    return {
        "items": [{"id": x.id, "name": x.name, "leave_type": x.leave_type, "annual_days": x.annual_days, "requires_approval": x.requires_approval, "grant_frequency": x.grant_frequency, "carry_forward_days": x.carry_forward_days, "weekend_rule": x.weekend_rule, "prorate_enabled": x.prorate_enabled, "year_end_action": x.year_end_action} for x in rows]
    }


@router.post("/leave/policies", status_code=201)
def create_leave_policy(data: s.LeavePolicyInput, user=Depends(require_permission("leave.manage")), db=Depends(get_db)):
    policy = m.LeavePolicy(organization_id=org_id(user), **data.model_dump())
    db.add(policy)
    audit(db, user.id, "leave.policy.created", policy.id, name=policy.name)
    db.commit()
    db.refresh(policy)
    return {
        "id": policy.id,
        "name": policy.name,
        "leave_type": policy.leave_type,
        "annual_days": policy.annual_days,
        "requires_approval": policy.requires_approval,
        "grant_frequency": policy.grant_frequency,
        "carry_forward_days": policy.carry_forward_days,
        "weekend_rule": policy.weekend_rule,
        "prorate_enabled": policy.prorate_enabled,
        "year_end_action": policy.year_end_action,
    }


@router.get("/leave/policies/{policy_id}")
def leave_policy_details(policy_id: str, user=Depends(require_permission("leave.read")), db=Depends(get_db)):
    policy = db.get(m.LeavePolicy, policy_id)
    if not policy or policy.organization_id != org_id(user):
        raise HTTPException(404, "Leave policy not found")
    return {
        "id": policy.id,
        "name": policy.name,
        "leave_type": policy.leave_type,
        "annual_days": policy.annual_days,
        "requires_approval": policy.requires_approval,
        "active": policy.active,
        "grant_frequency": policy.grant_frequency,
        "carry_forward_days": policy.carry_forward_days,
        "weekend_rule": policy.weekend_rule,
        "prorate_enabled": policy.prorate_enabled,
        "year_end_action": policy.year_end_action,
    }


@router.put("/leave/policies/{policy_id}")
def update_leave_policy(
    policy_id: str,
    data: s.LeavePolicyInput,
    user=Depends(require_permission("leave.manage")),
    db=Depends(get_db),
):
    policy = db.get(m.LeavePolicy, policy_id)
    if not policy or policy.organization_id != org_id(user):
        raise HTTPException(404, "Leave policy not found")
    for key, value in data.model_dump().items():
        setattr(policy, key, value)
    audit(db, user.id, "leave.policy.updated", policy.id, name=policy.name)
    db.commit()
    return {
        "id": policy.id,
        "name": policy.name,
        "leave_type": policy.leave_type,
        "annual_days": policy.annual_days,
        "requires_approval": policy.requires_approval,
        "active": policy.active,
    }


@router.delete("/leave/policies/{policy_id}")
def archive_leave_policy(policy_id: str, user=Depends(require_permission("leave.manage")), db=Depends(get_db)):
    policy = db.get(m.LeavePolicy, policy_id)
    if not policy or policy.organization_id != org_id(user):
        raise HTTPException(404, "Leave policy not found")
    policy.active = False
    audit(db, user.id, "leave.policy.archived", policy.id, name=policy.name)
    db.commit()
    return {"id": policy.id, "active": policy.active}


@router.post("/employees/{employee_id}/leave", status_code=201)
def request_leave(
    employee_id: str, data: s.LeaveRequestInput, user=Depends(require_permission("leave.manage")), db=Depends(get_db)
):
    row = employee_for(db, user, employee_id)
    policy = db.get(m.LeavePolicy, data.policy_id)
    if not policy or policy.organization_id != org_id(user):
        raise HTTPException(404, "Leave policy not found")
    used_days = (
        db.scalar(
            select(func.coalesce(func.sum(m.LeaveRequest.days), 0)).where(
                m.LeaveRequest.employee_id == row.id,
                m.LeaveRequest.policy_id == policy.id,
                m.LeaveRequest.status.in_(["PENDING", "APPROVED"]),
            )
        )
        or 0
    )
    allowance = policy.annual_days
    if policy.prorate_enabled and row.joined_at:
        joined = row.joined_at.date()
        if joined.year == data.start_date.year:
            months_remaining = 12 - joined.month + 1
            allowance = round(policy.annual_days * months_remaining / 12, 2)
    validate_leave_request(data.start_date, data.end_date, data.days, allowance, used_days, policy.weekend_rule)
    overlap = (
        db.scalar(
            select(func.count())
            .select_from(m.LeaveRequest)
            .where(
                m.LeaveRequest.employee_id == row.id,
                m.LeaveRequest.status.in_(["PENDING", "APPROVED"]),
                m.LeaveRequest.start_date <= data.end_date,
                m.LeaveRequest.end_date >= data.start_date,
            )
        )
        or 0
    )
    if overlap:
        raise HTTPException(409, "Leave dates overlap an existing pending or approved request")
    leave = m.LeaveRequest(employee_id=row.id, **data.model_dump())
    db.add(leave)
    db.flush()
    queue_approval(
        db,
        user.id,
        org_id(user),
        "LEAVE",
        "LEAVE_REQUEST",
        leave.id,
        data.reason or "Leave request submitted",
        {"employee_id": row.id, "days": data.days},
    )
    audit(db, user.id, "leave.requested", leave.id, employee_id=row.id)
    db.commit()
    db.refresh(leave)
    return {"id": leave.id, "status": leave.status}


@router.get("/leave/requests")
def leave_requests(user=Depends(require_permission("leave.read")), db=Depends(get_db)):
    rows = db.scalars(
        select(m.LeaveRequest)
        .join(m.Employee, m.Employee.id == m.LeaveRequest.employee_id)
        .where(m.Employee.organization_id == org_id(user))
        .order_by(m.LeaveRequest.created_at.desc())
    ).all()
    return {
        "items": [
            {
                "id": x.id,
                "employee_id": x.employee_id,
                "policy_id": x.policy_id,
                "status": x.status,
                "days": x.days,
                "start_date": x.start_date.isoformat(),
                "end_date": x.end_date.isoformat(),
                "reason": x.reason,
            }
            for x in rows
        ]
    }


@router.post("/leave/{leave_id}/cancel")
def cancel_leave(leave_id: str, user=Depends(current_user), db=Depends(get_db)):
    """Cancel an owned or HR-managed pending/approved leave request."""
    leave = db.get(m.LeaveRequest, leave_id)
    employee = db.get(m.Employee, leave.employee_id) if leave else None
    if not leave or not employee or employee.organization_id != org_id(user):
        raise HTTPException(404, "Leave request not found")
    can_manage = user_has_permission(db, user.id, "leave.manage")
    owns_request = employee.user_id == user.id
    if not owns_request and not can_manage:
        raise HTTPException(403, "You cannot cancel this leave request")
    if leave.status not in {"PENDING", "APPROVED"}:
        raise HTTPException(409, "Only pending or approved leave can be cancelled")
    leave.status = "CANCELLED"
    leave.decision_note = "Cancelled by employee" if owns_request else "Cancelled by HR"
    leave.decided_by = user.id
    audit(db, user.id, "leave.cancelled", leave.id, employee_id=employee.id)
    db.commit()
    return {"id": leave.id, "status": leave.status}


@router.post("/leave/{leave_id}/withdraw")
def withdraw_leave(leave_id: str, user=Depends(current_user), db=Depends(get_db)):
    """Withdraw an owned request before HR has made a decision."""
    leave = db.get(m.LeaveRequest, leave_id)
    employee = db.get(m.Employee, leave.employee_id) if leave else None
    if not leave or not employee or employee.organization_id != org_id(user):
        raise HTTPException(404, "Leave request not found")
    if employee.user_id != user.id:
        raise HTTPException(403, "Only the employee can withdraw this request")
    if leave.status != "PENDING":
        raise HTTPException(409, "Only pending leave can be withdrawn")
    leave.status = "WITHDRAWN"
    leave.decision_note = "Withdrawn by employee"
    leave.decided_by = user.id
    audit(db, user.id, "leave.withdrawn", leave.id, employee_id=employee.id)
    db.commit()
    return {"id": leave.id, "status": leave.status}


@router.get("/leave/balances")
def leave_balances(user=Depends(require_permission("leave.read")), db=Depends(get_db)):
    employees = db.scalars(
        select(m.Employee).where(m.Employee.organization_id == org_id(user)).order_by(m.Employee.employee_number)
    ).all()
    policies = db.scalars(
        select(m.LeavePolicy)
        .where(m.LeavePolicy.organization_id == org_id(user), m.LeavePolicy.active.is_(True))
        .order_by(m.LeavePolicy.name)
    ).all()
    items = []
    for employee in employees:
        for policy in policies:
            allowance = policy.annual_days
            if policy.prorate_enabled and employee.joined_at and employee.joined_at.year == datetime.utcnow().year:
                allowance = round(policy.annual_days * (12 - employee.joined_at.month + 1) / 12, 2)
            if policy.grant_frequency == "MONTHLY":
                allowance = round(policy.annual_days / 12 * datetime.utcnow().month, 2)
            used = (
                db.scalar(
                    select(func.coalesce(func.sum(m.LeaveRequest.days), 0)).where(
                        m.LeaveRequest.employee_id == employee.id,
                        m.LeaveRequest.policy_id == policy.id,
                        m.LeaveRequest.status.in_(["PENDING", "APPROVED"]),
                    )
                )
                or 0
            )
            items.append(
                {
                    "employee_id": employee.id,
                    "employee_number": employee.employee_number,
                    "policy_id": policy.id,
                    "policy_name": policy.name,
                    "annual_days": allowance,
                    "used_days": float(used),
                    "remaining_days": remaining_leave_days(allowance, used),
                }
            )
    return {"items": items}


@router.get("/payroll/runs")
def payroll_runs(user=Depends(require_permission("payroll.read")), db=Depends(get_db)):
    rows = db.scalars(
        select(m.PayrollRun)
        .where(m.PayrollRun.organization_id == org_id(user))
        .order_by(m.PayrollRun.period_end.desc())
    ).all()
    return {
        "items": [
            {
                "id": x.id,
                "period_start": x.period_start.isoformat(),
                "period_end": x.period_end.isoformat(),
                "status": x.status,
                "totals": x.totals,
            }
            for x in rows
        ]
    }


@router.get("/payroll/runs/{run_id}/entries")
def payroll_entries(run_id: str, user=Depends(require_permission("payroll.read")), db=Depends(get_db)):
    """Return the employee-level salary register for one organization payroll run."""
    run = db.scalar(select(m.PayrollRun).where(m.PayrollRun.id == run_id, m.PayrollRun.organization_id == org_id(user)))
    if not run:
        raise HTTPException(404, "Payroll run not found")
    rows = db.scalars(
        select(m.PayrollEntry, m.Employee)
        .join(m.Employee, m.Employee.id == m.PayrollEntry.employee_id)
        .where(m.PayrollEntry.payroll_run_id == run.id, m.Employee.organization_id == org_id(user))
        .order_by(m.Employee.employee_number)
    ).all()
    return {
        "run": {
            "id": run.id,
            "period_start": run.period_start.isoformat(),
            "period_end": run.period_end.isoformat(),
            "status": run.status,
            "totals": run.totals,
        },
        "items": [
            {
                "id": entry.id,
                "employee_id": employee.id,
                "employee_number": employee.employee_number,
                "gross": entry.gross,
                "net": entry.net,
                "earnings": entry.earnings,
                "deductions": entry.deductions,
                "status": entry.status,
            }
            for entry, employee in rows
        ],
    }


@router.get("/payroll/runs/{run_id}/export")
def export_payroll(run_id: str, user=Depends(require_permission("payroll.read")), db=Depends(get_db)):
    """Export an organization-scoped salary register for finance reconciliation."""
    run = db.scalar(select(m.PayrollRun).where(m.PayrollRun.id == run_id, m.PayrollRun.organization_id == org_id(user)))
    if not run:
        raise HTTPException(404, "Payroll run not found")
    rows = db.execute(
        select(m.PayrollEntry, m.Employee)
        .join(m.Employee, m.Employee.id == m.PayrollEntry.employee_id)
        .where(m.PayrollEntry.payroll_run_id == run.id, m.Employee.organization_id == org_id(user))
        .order_by(m.Employee.employee_number)
    ).all()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["employee_number", "period_start", "period_end", "gross", "deductions", "net", "status"])
    for entry, employee in rows:
        writer.writerow(
            [
                employee.employee_number,
                run.period_start.isoformat(),
                run.period_end.isoformat(),
                entry.gross,
                entry.deductions,
                entry.net,
                entry.status,
            ]
        )
    audit(db, user.id, "payroll.register.exported", run.id, employees=len(rows), status=run.status)
    db.commit()
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="payroll-{run.period_start.date()}-{run.period_end.date()}.csv"'
        },
    )


@router.post("/payroll/runs", status_code=201)
def create_payroll_run(data: s.PayrollRunInput, user=Depends(require_permission("payroll.manage")), db=Depends(get_db)):
    if data.period_end < data.period_start:
        raise HTTPException(422, "Payroll period end must be on or after the start")
    duplicate = db.scalar(
        select(m.PayrollRun).where(
            m.PayrollRun.organization_id == org_id(user),
            m.PayrollRun.period_start == data.period_start,
            m.PayrollRun.period_end == data.period_end,
        )
    )
    if duplicate:
        raise HTTPException(409, "A payroll run already exists for this period")
    run = m.PayrollRun(organization_id=org_id(user), **data.model_dump())
    db.add(run)
    audit(db, user.id, "payroll.run.created", run.id, period_end=run.period_end.isoformat())
    db.commit()
    db.refresh(run)
    return {"id": run.id, "status": run.status}


@router.post("/payroll/runs/{run_id}/calculate")
def calculate_payroll(run_id: str, user=Depends(require_permission("payroll.manage")), db=Depends(get_db)):
    run = db.get(m.PayrollRun, run_id)
    if not run or run.organization_id != org_id(user):
        raise HTTPException(404, "Payroll run not found")
    if run.status in {"APPROVED", "PAID"}:
        raise HTTPException(409, "Approved or paid payroll cannot be recalculated")
    employee_rows = db.scalars(
        select(m.Employee).where(
            m.Employee.organization_id == org_id(user), m.Employee.status.in_(["ACTIVE", "ONBOARDING"])
        )
    ).all()
    missing_salary = [
        employee.employee_number
        for employee in employee_rows
        if not db.scalar(
            select(m.SalaryStructure.id)
            .where(
                m.SalaryStructure.employee_id == employee.id,
                m.SalaryStructure.status == "ACTIVE",
                m.SalaryStructure.effective_from <= run.period_end,
            )
            .order_by(m.SalaryStructure.effective_from.desc())
        )
    ]
    if missing_salary:
        raise HTTPException(422, "Active salary structure is missing for: " + ", ".join(missing_salary))
    entries = []
    gross_total = net_total = 0.0
    for employee in employee_rows:
        salary = db.scalar(
            select(m.SalaryStructure)
            .where(
                m.SalaryStructure.employee_id == employee.id,
                m.SalaryStructure.status == "ACTIVE",
                m.SalaryStructure.effective_from <= run.period_end,
            )
            .order_by(m.SalaryStructure.effective_from.desc())
        )
        if not salary:
            continue
        calculated = calculate_salary_components(salary.components)
        earnings = calculated["earnings"]
        deductions = calculated["deductions"]
        adjustments = db.scalars(
            select(m.PayrollAdjustment).where(
                m.PayrollAdjustment.organization_id == org_id(user),
                m.PayrollAdjustment.employee_id == employee.id,
                m.PayrollAdjustment.period_year == run.period_end.year,
                m.PayrollAdjustment.period_month == run.period_end.month,
                m.PayrollAdjustment.status == "APPROVED",
            )
        ).all()
        for adjustment in adjustments:
            key = f"{adjustment.adjustment_type.lower()}_{adjustment.id[:8]}"
            if adjustment.adjustment_type == "LOP":
                deductions[key] = adjustment.amount
            else:
                earnings[key] = adjustment.amount
        gross = calculated["gross"]
        gross = sum(earnings.values())
        calculated_deductions = sum(deductions.values())
        net = gross - calculated_deductions
        entry = db.scalar(
            select(m.PayrollEntry).where(
                m.PayrollEntry.payroll_run_id == run.id, m.PayrollEntry.employee_id == employee.id
            )
        )
        entry = entry or m.PayrollEntry(payroll_run_id=run.id, employee_id=employee.id)
        entry.earnings, entry.deductions, entry.gross, entry.net, entry.status = (
            earnings,
            deductions,
            gross,
            net,
            "CALCULATED",
        )
        db.add(entry)
        entries.append(entry)
        gross_total += gross
        net_total += net
    run.status = "CALCULATED"
    run.totals = {
        "employees": len(entries),
        "gross": gross_total,
        "deductions": gross_total - net_total,
        "net": net_total,
    }
    db.flush()
    queue_approval(
        db,
        user.id,
        org_id(user),
        "PAYROLL",
        "PAYROLL_RUN",
        run.id,
        f"Payroll approval for {run.period_start.date()} to {run.period_end.date()}",
        {"totals": run.totals},
    )
    audit(db, user.id, "payroll.run.calculated", run.id, employees=len(entries), gross=gross_total, net=net_total)
    db.commit()
    return {"id": run.id, "status": run.status, "totals": run.totals}


@router.get("/self-service")
def self_service(user=Depends(current_user), db=Depends(get_db)):
    employee = db.scalar(
        select(m.Employee).where(m.Employee.user_id == user.id, m.Employee.organization_id == org_id(user))
    )
    if not employee:
        raise HTTPException(404, "No employee profile is linked to this account")
    leaves = db.scalars(
        select(m.LeaveRequest)
        .where(m.LeaveRequest.employee_id == employee.id)
        .order_by(m.LeaveRequest.created_at.desc())
        .limit(20)
    ).all()
    policies = db.scalars(
        select(m.LeavePolicy)
        .where(m.LeavePolicy.organization_id == org_id(user), m.LeavePolicy.active.is_(True))
        .order_by(m.LeavePolicy.name)
    ).all()
    attendance_rows = db.scalars(
        select(m.AttendanceRecord)
        .where(m.AttendanceRecord.employee_id == employee.id)
        .order_by(m.AttendanceRecord.work_date.desc())
        .limit(30)
    ).all()
    documents = db.scalars(
        select(m.EmployeeDocument)
        .where(m.EmployeeDocument.employee_id == employee.id)
        .order_by(m.EmployeeDocument.created_at.desc())
    ).all()
    salaries = db.scalars(
        select(m.SalaryStructure)
        .where(m.SalaryStructure.employee_id == employee.id, m.SalaryStructure.status == "ACTIVE")
        .order_by(m.SalaryStructure.effective_from.desc())
    ).all()
    performance_reviews = db.scalars(
        select(m.PerformanceReview)
        .where(m.PerformanceReview.employee_id == employee.id)
        .order_by(m.PerformanceReview.created_at.desc())
        .limit(20)
    ).all()
    exit_cases = db.scalars(
        select(m.ExitCase).where(m.ExitCase.employee_id == employee.id).order_by(m.ExitCase.created_at.desc()).limit(10)
    ).all()
    payslips = db.execute(
        select(m.PayrollEntry, m.PayrollRun)
        .join(m.PayrollRun, m.PayrollRun.id == m.PayrollEntry.payroll_run_id)
        .where(m.PayrollEntry.employee_id == employee.id, m.PayrollRun.organization_id == org_id(user))
        .order_by(m.PayrollRun.period_end.desc())
        .limit(12)
    ).all()
    policy_balances = []
    for policy in policies:
        used = (
            db.scalar(
                select(func.coalesce(func.sum(m.LeaveRequest.days), 0)).where(
                    m.LeaveRequest.employee_id == employee.id,
                    m.LeaveRequest.policy_id == policy.id,
                    m.LeaveRequest.status.in_(["PENDING", "APPROVED"]),
                )
            )
            or 0
        )
        policy_balances.append(
            {
                "id": policy.id,
                "name": policy.name,
                "leave_type": policy.leave_type,
                "annual_days": policy.annual_days,
                "used_days": float(used),
                "remaining_days": max(0.0, float(policy.annual_days) - float(used)),
            }
        )
    return {
        "employee": {
            "id": employee.id,
            "employee_number": employee.employee_number,
            "status": employee.status,
            "profile": employee.profile,
        },
        "leave_policies": policy_balances,
        "leave_requests": [
            {
                "id": x.id,
                "status": x.status,
                "days": x.days,
                "start_date": x.start_date.isoformat(),
                "end_date": x.end_date.isoformat(),
            }
            for x in leaves
        ],
        "attendance": [
            {"id": x.id, "work_date": x.work_date.isoformat(), "status": x.status, "hours": x.hours, "note": x.note}
            for x in attendance_rows
        ],
        "documents": [
            {
                "id": x.id,
                "document_type": x.document_type,
                "status": x.status,
                "expires_at": x.expires_at.isoformat() if x.expires_at else None,
            }
            for x in documents
        ],
        "salary": [
            {
                "id": x.id,
                "currency": x.currency,
                "components": x.components,
                "effective_from": x.effective_from.isoformat(),
            }
            for x in salaries
        ],
        "performance_reviews": [
            {"id": x.id, "cycle_id": x.cycle_id, "goals": x.goals, "rating": x.rating, "status": x.status}
            for x in performance_reviews
        ],
        "exit_cases": [
            {
                "id": x.id,
                "status": x.status,
                "requested_at": x.requested_at.isoformat(),
                "last_working_day": x.last_working_day.isoformat() if x.last_working_day else None,
                "settlement": x.settlement,
            }
            for x in exit_cases
        ],
        "payroll_entries": [
            {
                "id": entry.id,
                "period_start": run.period_start.isoformat(),
                "period_end": run.period_end.isoformat(),
                "run_status": run.status,
                "status": entry.status,
                "gross": entry.gross,
                "net": entry.net,
                "earnings": entry.earnings,
                "deductions": entry.deductions,
            }
            for entry, run in payslips
        ],
    }


@router.patch("/self-service/profile")
def update_self_service_profile(data: s.SelfServiceProfileInput, user=Depends(current_user), db=Depends(get_db)):
    employee = db.scalar(
        select(m.Employee).where(m.Employee.user_id == user.id, m.Employee.organization_id == org_id(user))
    )
    if not employee:
        raise HTTPException(404, "No employee profile is linked to this account")
    before = employee.profile or {}
    employee.profile = {**before, **data.model_dump()}
    audit(db, user.id, "employee.self_service.profile_updated", employee.id, changed=list(data.model_dump().keys()))
    db.commit()
    return {"id": employee.id, "profile": employee.profile}


@router.post("/self-service/leave", status_code=201)
def self_service_leave(data: s.LeaveRequestInput, user=Depends(current_user), db=Depends(get_db)):
    employee = db.scalar(
        select(m.Employee).where(m.Employee.user_id == user.id, m.Employee.organization_id == org_id(user))
    )
    if not employee:
        raise HTTPException(404, "No employee profile is linked to this account")
    policy = db.get(m.LeavePolicy, data.policy_id)
    if not policy or policy.organization_id != org_id(user) or not policy.active:
        raise HTTPException(404, "Leave policy not found")
    allowance = policy.annual_days
    if policy.prorate_enabled and employee.joined_at and employee.joined_at.year == data.start_date.year:
        remaining_months = 12 - employee.joined_at.month + 1
        allowance = round(policy.annual_days * remaining_months / 12, 2)
    used_days = (
        db.scalar(
            select(func.coalesce(func.sum(m.LeaveRequest.days), 0)).where(
                m.LeaveRequest.employee_id == employee.id,
                m.LeaveRequest.policy_id == policy.id,
                m.LeaveRequest.status.in_(["PENDING", "APPROVED"]),
            )
        )
        or 0
    )
    validate_leave_request(data.start_date, data.end_date, data.days, allowance, used_days, policy.weekend_rule)
    overlap = (
        db.scalar(
            select(func.count())
            .select_from(m.LeaveRequest)
            .where(
                m.LeaveRequest.employee_id == employee.id,
                m.LeaveRequest.status.in_(["PENDING", "APPROVED"]),
                m.LeaveRequest.start_date <= data.end_date,
                m.LeaveRequest.end_date >= data.start_date,
            )
        )
        or 0
    )
    if overlap:
        raise HTTPException(409, "Leave dates overlap an existing pending or approved request")
    leave = m.LeaveRequest(employee_id=employee.id, **data.model_dump())
    db.add(leave)
    db.flush()
    queue_approval(
        db,
        user.id,
        org_id(user),
        "LEAVE",
        "LEAVE_REQUEST",
        leave.id,
        data.reason or "Self-service leave request",
        {"employee_id": employee.id, "days": data.days},
    )
    audit(db, user.id, "leave.self_service.requested", leave.id, employee_id=employee.id)
    db.commit()
    db.refresh(leave)
    return {"id": leave.id, "status": leave.status}


@router.post("/self-service/attendance", status_code=201)
def self_service_attendance(data: s.AttendanceInput, user=Depends(current_user), db=Depends(get_db)):
    employee = db.scalar(
        select(m.Employee).where(m.Employee.user_id == user.id, m.Employee.organization_id == org_id(user))
    )
    if not employee:
        raise HTTPException(404, "No employee profile is linked to this account")
    day_start = data.work_date.replace(hour=0, minute=0, second=0, microsecond=0)
    existing = db.scalar(
        select(m.AttendanceRecord).where(
            m.AttendanceRecord.employee_id == employee.id,
            m.AttendanceRecord.work_date >= day_start,
            m.AttendanceRecord.work_date < day_start + timedelta(days=1),
        )
    )
    if existing:
        raise HTTPException(409, "Attendance already exists for this employee and work date")
    row = m.AttendanceRecord(employee_id=employee.id, source="SELF_SERVICE", **data.model_dump())
    db.add(row)
    audit(db, user.id, "attendance.self_service.recorded", row.id, employee_id=employee.id, status=row.status)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "status": row.status, "work_date": row.work_date.isoformat()}


@router.post("/self-service/exit", status_code=201)
def self_service_exit(data: s.ExitCaseInput, user=Depends(current_user), db=Depends(get_db)):
    employee = db.scalar(
        select(m.Employee).where(m.Employee.user_id == user.id, m.Employee.organization_id == org_id(user))
    )
    if not employee:
        raise HTTPException(404, "No employee profile is linked to this account")
    if employee.status in {"EXITED", "EXIT_PENDING"}:
        raise HTTPException(409, "An exit request is already active for this employee")
    case = m.ExitCase(employee_id=employee.id, requested_at=m.utcnow(), **data.model_dump())
    employee.status = "EXIT_PENDING"
    db.add(case)
    db.flush()
    queue_approval(
        db,
        user.id,
        org_id(user),
        "EXIT",
        "EXIT_CASE",
        case.id,
        data.reason,
        {
            "employee_id": employee.id,
            "last_working_day": data.last_working_day.isoformat() if data.last_working_day else None,
        },
    )
    audit(db, user.id, "employee.self_service.exit_requested", case.id, employee_id=employee.id)
    db.commit()
    db.refresh(case)
    return {"id": case.id, "status": case.status, "employee_status": employee.status}


@router.post("/employees/{employee_id}/performance", status_code=201)
def create_review(
    employee_id: str,
    cycle_id: str,
    data: s.PerformanceReviewInput,
    user=Depends(require_permission("performance.manage")),
    db=Depends(get_db),
):
    employee_for(db, user, employee_id)
    cycle = db.get(m.PerformanceCycle, cycle_id)
    if not cycle or cycle.organization_id != org_id(user):
        raise HTTPException(404, "Performance cycle not found")
    review = m.PerformanceReview(employee_id=employee_id, cycle_id=cycle_id, reviewer_id=user.id, **data.model_dump())
    db.add(review)
    audit(db, user.id, "performance.review.created", review.id, employee_id=employee_id)
    db.commit()
    db.refresh(review)
    return {"id": review.id, "status": review.status}


@router.post("/performance/cycles", status_code=201)
def create_performance_cycle(
    data: s.PerformanceCycleInput, user=Depends(require_permission("performance.manage")), db=Depends(get_db)
):
    validate_performance_cycle(data.starts_at, data.ends_at)
    cycle = m.PerformanceCycle(organization_id=org_id(user), **data.model_dump())
    db.add(cycle)
    audit(db, user.id, "performance.cycle.created", cycle.id, name=cycle.name)
    db.commit()
    db.refresh(cycle)
    return {
        "id": cycle.id,
        "name": cycle.name,
        "status": cycle.status,
        "starts_at": cycle.starts_at.isoformat(),
        "ends_at": cycle.ends_at.isoformat(),
    }


@router.get("/performance/cycles")
def performance_cycles(user=Depends(require_permission("performance.manage")), db=Depends(get_db)):
    rows = db.scalars(
        select(m.PerformanceCycle)
        .where(m.PerformanceCycle.organization_id == org_id(user))
        .order_by(m.PerformanceCycle.starts_at.desc())
    ).all()
    return {
        "items": [
            {
                "id": x.id,
                "name": x.name,
                "status": x.status,
                "starts_at": x.starts_at.isoformat(),
                "ends_at": x.ends_at.isoformat(),
            }
            for x in rows
        ]
    }


@router.get("/performance/reviews")
def performance_reviews(user=Depends(require_permission("performance.manage")), db=Depends(get_db)):
    rows = db.execute(
        select(m.PerformanceReview, m.Employee)
        .join(m.Employee, m.Employee.id == m.PerformanceReview.employee_id)
        .where(m.Employee.organization_id == org_id(user))
        .order_by(m.PerformanceReview.created_at.desc())
    ).all()
    return {
        "items": [
            {
                "id": review.id,
                "employee_id": employee.id,
                "employee_number": employee.employee_number,
                "cycle_id": review.cycle_id,
                "rating": review.rating,
                "status": review.status,
                "goals": review.goals,
            }
            for review, employee in rows
        ]
    }


@router.get("/employees/{employee_id}/performance")
def reviews(employee_id: str, user=Depends(require_permission("performance.manage")), db=Depends(get_db)):
    employee_for(db, user, employee_id)
    rows = db.scalars(
        select(m.PerformanceReview)
        .where(m.PerformanceReview.employee_id == employee_id)
        .order_by(m.PerformanceReview.created_at.desc())
    ).all()
    return {
        "items": [
            {"id": x.id, "cycle_id": x.cycle_id, "rating": x.rating, "status": x.status, "goals": x.goals} for x in rows
        ]
    }


@router.patch("/performance/reviews/{review_id}")
def update_review(
    review_id: str,
    data: s.PerformanceReviewInput,
    user=Depends(require_permission("performance.manage")),
    db=Depends(get_db),
):
    review = db.get(m.PerformanceReview, review_id)
    if not review:
        raise HTTPException(404, "Performance review not found")
    employee = employee_for(db, user, review.employee_id)
    if review.status == "ACKNOWLEDGED":
        raise HTTPException(409, "Acknowledged performance reviews cannot be changed")
    if data.status == "ACKNOWLEDGED" and data.rating is None:
        raise HTTPException(422, "A rating is required before acknowledging a review")
    review.goals = data.goals
    review.rating = data.rating
    review.status = data.status
    audit(db, user.id, "performance.review.updated", review.id, employee_id=employee.id, status=review.status)
    db.commit()
    return {"id": review.id, "status": review.status, "rating": review.rating, "goals": review.goals}


@router.post("/employees/{employee_id}/exit", status_code=201)
def open_exit(
    employee_id: str, data: s.ExitCaseInput, user=Depends(require_permission("exit.manage")), db=Depends(get_db)
):
    employee = employee_for(db, user, employee_id)
    if employee.status == "EXITED":
        raise HTTPException(409, "Employee has already exited")
    case = m.ExitCase(employee_id=employee_id, requested_at=m.utcnow(), **data.model_dump())
    employee.status = "EXIT_PENDING"
    db.add(case)
    db.flush()
    queue_approval(
        db,
        user.id,
        org_id(user),
        "EXIT",
        "EXIT_CASE",
        case.id,
        data.reason,
        {
            "employee_id": employee.id,
            "last_working_day": data.last_working_day.isoformat() if data.last_working_day else None,
        },
    )
    audit(db, user.id, "employee.exit.requested", case.id, employee_id=employee_id)
    db.commit()
    db.refresh(case)
    return {"id": case.id, "status": case.status, "employee_status": employee.status}


@router.get("/exit-cases")
def exit_cases(user=Depends(require_permission("exit.manage")), db=Depends(get_db)):
    employee_ids = select(m.Employee.id).where(m.Employee.organization_id == org_id(user))
    rows = db.scalars(
        select(m.ExitCase).where(m.ExitCase.employee_id.in_(employee_ids)).order_by(m.ExitCase.created_at.desc())
    ).all()
    return {
        "items": [
            {
                "id": x.id,
                "employee_id": x.employee_id,
                "status": x.status,
                "requested_at": x.requested_at.isoformat(),
                "last_working_day": x.last_working_day.isoformat() if x.last_working_day else None,
                "settlement": x.settlement,
            }
            for x in rows
        ]
    }


@router.post("/exit-cases/{case_id}/withdraw")
def withdraw_exit_case(case_id: str, user=Depends(current_user), db=Depends(get_db)):
    case = db.get(m.ExitCase, case_id)
    employee = db.get(m.Employee, case.employee_id) if case else None
    if not case or not employee or employee.organization_id != org_id(user):
        raise HTTPException(404, "Exit case not found")
    can_manage = user_has_permission(db, user.id, "exit.manage")
    if employee.user_id != user.id and not can_manage:
        raise HTTPException(403, "You cannot withdraw this exit case")
    if case.status not in {"REQUESTED", "PENDING"}:
        raise HTTPException(409, "Only an open exit case can be withdrawn")
    case.status = "WITHDRAWN"
    employee.status = "ACTIVE"
    case.checklist = {**(case.checklist or {}), "withdrawn_by": user.id, "withdrawn_at": m.utcnow().isoformat()}
    audit(db, user.id, "employee.exit.withdrawn", case.id, employee_id=employee.id)
    db.commit()
    return {"id": case.id, "status": case.status, "employee_status": employee.status}


@router.post("/employees/{employee_id}/documents", status_code=201)
def add_document(
    employee_id: str,
    data: s.EmployeeDocumentInput,
    user=Depends(require_permission("documents.manage")),
    db=Depends(get_db),
):
    employee_for(db, user, employee_id)
    doc = m.EmployeeDocument(employee_id=employee_id, organization_id=org_id(user), **data.model_dump())
    db.add(doc)
    audit(db, user.id, "employee.document.added", doc.id, employee_id=employee_id, document_type=doc.document_type)
    db.commit()
    db.refresh(doc)
    return {"id": doc.id, "status": doc.status, "document_type": doc.document_type}


@router.post("/employees/{employee_id}/onboarding/documents", status_code=201)
def upload_onboarding_document(
    employee_id: str,
    data: s.OnboardingDocumentUploadInput,
    user=Depends(require_permission("documents.manage")),
    db=Depends(get_db),
):
    """Store an encrypted additional onboarding document and create its review record."""
    employee_for(db, user, employee_id)
    try:
        content = base64.b64decode(data.base64_data, validate=True)
    except (ValueError, binascii.Error) as error:
        raise HTTPException(422, "base64_data must contain valid base64") from error
    max_bytes = settings().max_upload_mb * 1024 * 1024
    if len(content) > max_bytes:
        raise HTTPException(413, "Document exceeds the configured upload limit")
    key = f"employee-{employee_id}-{data.file_name}"
    try:
        storage.put(key, content)
    except ValueError as error:
        raise HTTPException(422, "Invalid document file name") from error
    doc = m.EmployeeDocument(
        employee_id=employee_id,
        organization_id=org_id(user),
        document_type=data.document_type,
        storage_key=key,
        expires_at=data.expires_at,
        metadata_json={"original_file_name": data.file_name, "source": "ONBOARDING"},
    )
    db.add(doc)
    audit(db, user.id, "employee.onboarding.document_uploaded", doc.id, employee_id=employee_id)
    db.commit()
    db.refresh(doc)
    return {"id": doc.id, "status": doc.status, "document_type": doc.document_type, "storage_key": key}


@router.patch("/documents/{document_id}")
def replace_document(
    document_id: str,
    data: s.EmployeeDocumentUpdateInput,
    user=Depends(require_permission("documents.manage")),
    db=Depends(get_db),
):
    document = db.get(m.EmployeeDocument, document_id)
    if not document or document.organization_id != org_id(user):
        raise HTTPException(404, "Employee document not found")
    before = {
        "storage_key": document.storage_key,
        "expires_at": document.expires_at.isoformat() if document.expires_at else None,
        "status": document.status,
    }
    values = data.model_dump(exclude_unset=True)
    for key, value in values.items():
        setattr(document, key, value)
    document.status = "PENDING"
    audit(
        db,
        user.id,
        "employee.document.replaced",
        document.id,
        employee_id=document.employee_id,
        before=before,
        after=values,
    )
    db.commit()
    return {
        "id": document.id,
        "status": document.status,
        "expires_at": document.expires_at.isoformat() if document.expires_at else None,
    }


@router.get("/compliance")
def compliance(user=Depends(require_permission("documents.read")), db=Depends(get_db)):
    rows = db.scalars(
        select(m.EmployeeDocument)
        .where(m.EmployeeDocument.organization_id == org_id(user))
        .order_by(m.EmployeeDocument.expires_at)
    ).all()
    now = m.utcnow()
    return {
        "items": [
            {
                "id": x.id,
                "employee_id": x.employee_id,
                "document_type": x.document_type,
                "status": x.status,
                "is_expired": bool(x.expires_at and x.expires_at < now and x.status != "REJECTED"),
                "expires_at": x.expires_at.isoformat() if x.expires_at else None,
            }
            for x in rows
        ]
    }


@router.get("/compliance/summary")
def compliance_summary(user=Depends(require_permission("documents.read")), db=Depends(get_db)):
    rows = db.scalars(select(m.EmployeeDocument).where(m.EmployeeDocument.organization_id == org_id(user))).all()
    now = m.utcnow()
    return {
        "total": len(rows),
        "verified": sum(x.status == "VERIFIED" for x in rows),
        "pending": sum(x.status not in {"VERIFIED", "REJECTED"} for x in rows),
        "rejected": sum(x.status == "REJECTED" for x in rows),
        "expired": sum(bool(x.expires_at and x.expires_at < now and x.status != "REJECTED") for x in rows),
    }


@router.post("/documents/{document_id}/verify")
def verify_document(
    document_id: str,
    data: s.StatusDecisionInput,
    user=Depends(require_permission("documents.manage")),
    db=Depends(get_db),
):
    document = db.get(m.EmployeeDocument, document_id)
    if not document or document.organization_id != org_id(user):
        raise HTTPException(404, "Employee document not found")
    if document.status in {"VERIFIED", "REJECTED"}:
        raise HTTPException(409, "Document has already been reviewed")
    if data.decision not in {"APPROVED", "REJECTED"}:
        raise HTTPException(422, "Invalid document decision")
    if data.decision == "REJECTED" and not data.note.strip():
        raise HTTPException(422, "A rejection reason is required")
    document.status = "VERIFIED" if data.decision == "APPROVED" else "REJECTED"
    document.verified_by = user.id
    document.verified_at = m.utcnow()
    document.metadata_json = {**(document.metadata_json or {}), "review_note": data.note}
    audit(db, user.id, "employee.document.verified", document.id, status=document.status, note=data.note)
    db.commit()
    return {"id": document.id, "status": document.status, "verified_at": document.verified_at.isoformat()}


@router.post("/employees/{employee_id}/attendance", status_code=201)
def add_attendance(
    employee_id: str, data: s.AttendanceInput, user=Depends(require_permission("leave.manage")), db=Depends(get_db)
):
    employee_for(db, user, employee_id)
    day_start = data.work_date.replace(hour=0, minute=0, second=0, microsecond=0)
    existing = db.scalar(
        select(m.AttendanceRecord).where(
            m.AttendanceRecord.employee_id == employee_id,
            m.AttendanceRecord.work_date >= day_start,
            m.AttendanceRecord.work_date < day_start + timedelta(days=1),
        )
    )
    if existing:
        raise HTTPException(409, "Attendance already exists for this employee and work date")
    row = m.AttendanceRecord(employee_id=employee_id, **data.model_dump())
    db.add(row)
    audit(db, user.id, "attendance.recorded", row.id, employee_id=employee_id, status=row.status)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "status": row.status, "work_date": row.work_date.isoformat()}


@router.post("/attendance/import")
def import_attendance(data: s.AttendanceBulkImportInput, user=Depends(require_permission("leave.manage")), db=Depends(get_db)):
    organization_id = org_id(user)
    errors = []
    seen = set()
    normalized = []
    for index, raw in enumerate(data.rows, start=1):
        row = s.AttendanceInput.model_validate({key: value for key, value in raw.items() if key != "employee_id"})
        employee = db.scalar(select(m.Employee).where(m.Employee.id == raw["employee_id"], m.Employee.organization_id == organization_id))
        day = row.work_date.replace(hour=0, minute=0, second=0, microsecond=0)
        key = (raw["employee_id"], day.date().isoformat())
        row_errors = []
        if not employee:
            row_errors.append("Employee does not belong to this organization")
        if key in seen:
            row_errors.append("Duplicate employee and work date in import")
        if db.scalar(select(m.AttendanceRecord.id).where(m.AttendanceRecord.employee_id == raw["employee_id"], m.AttendanceRecord.work_date >= day, m.AttendanceRecord.work_date < day + timedelta(days=1))):
            row_errors.append("Attendance already exists for this employee and work date")
        seen.add(key)
        if row_errors:
            errors.append({"row": index, "employee_id": raw["employee_id"], "errors": row_errors})
        normalized.append((raw["employee_id"], row))
    if errors or data.dry_run:
        return {"dry_run": data.dry_run, "total": len(data.rows), "valid": len(data.rows) - len(errors), "invalid": len(errors), "errors": errors}
    items = []
    for employee_id, row in normalized:
        record = m.AttendanceRecord(employee_id=employee_id, **row.model_dump())
        db.add(record)
        db.flush()
        audit(db, user.id, "attendance.imported", record.id, employee_id=employee_id, status=record.status)
        items.append({"id": record.id, "employee_id": employee_id, "work_date": record.work_date.isoformat(), "status": record.status})
    db.commit()
    return {"dry_run": False, "total": len(items), "valid": len(items), "invalid": 0, "items": items}


@router.get("/attendance/shifts")
def attendance_shifts(user=Depends(require_permission("leave.read")), db=Depends(get_db)):
    rows = db.scalars(select(m.WorkShift).where(m.WorkShift.organization_id == org_id(user), m.WorkShift.active.is_(True)).order_by(m.WorkShift.name)).all()
    return {"items": [{"id": row.id, "code": row.code, "name": row.name, "start_time": row.start_time, "end_time": row.end_time, "active": row.active} for row in rows]}


@router.post("/attendance/shifts", status_code=201)
def create_attendance_shift(data: s.WorkShiftInput, user=Depends(require_permission("leave.manage")), db=Depends(get_db)):
    if db.scalar(select(m.WorkShift.id).where(m.WorkShift.organization_id == org_id(user), m.WorkShift.code == data.code)):
        raise HTTPException(409, "Shift code already exists")
    row = m.WorkShift(organization_id=org_id(user), **data.model_dump())
    db.add(row)
    audit(db, user.id, "attendance.shift.created", row.id, code=row.code)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "code": row.code, "name": row.name}


@router.post("/attendance/shifts/assign", status_code=201)
def assign_attendance_shift(data: s.EmployeeShiftAssignmentInput, user=Depends(require_permission("leave.manage")), db=Depends(get_db)):
    employee = employee_for(db, user, data.employee_id)
    shift = db.scalar(select(m.WorkShift).where(m.WorkShift.id == data.shift_id, m.WorkShift.organization_id == org_id(user), m.WorkShift.active.is_(True)))
    if not shift:
        raise HTTPException(404, "Shift not found")
    row = m.EmployeeShiftAssignment(organization_id=org_id(user), employee_id=employee.id, shift_id=shift.id, effective_from=data.effective_from.astimezone().replace(tzinfo=None), effective_to=data.effective_to.astimezone().replace(tzinfo=None) if data.effective_to else None)
    db.add(row)
    audit(db, user.id, "attendance.shift.assigned", row.id, employee_id=employee.id, shift_id=shift.id)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "employee_id": row.employee_id, "shift_id": row.shift_id, "active": row.active}


@router.get("/attendance/shifts/{shift_id}/assignments")
def shift_assignments(shift_id: str, user=Depends(require_permission("leave.read")), db=Depends(get_db)):
    shift = db.scalar(select(m.WorkShift).where(m.WorkShift.id == shift_id, m.WorkShift.organization_id == org_id(user)))
    if not shift:
        raise HTTPException(404, "Shift not found")
    rows = db.scalars(select(m.EmployeeShiftAssignment).where(m.EmployeeShiftAssignment.shift_id == shift_id, m.EmployeeShiftAssignment.organization_id == org_id(user), m.EmployeeShiftAssignment.active.is_(True))).all()
    return {"shift_id": shift_id, "items": [{"id": row.id, "employee_id": row.employee_id, "effective_from": row.effective_from.isoformat(), "effective_to": row.effective_to.isoformat() if row.effective_to else None} for row in rows]}


@router.get("/employees/{employee_id}/attendance")
def attendance(employee_id: str, user=Depends(require_permission("leave.read")), db=Depends(get_db)):
    employee_for(db, user, employee_id)
    rows = db.scalars(
        select(m.AttendanceRecord)
        .where(m.AttendanceRecord.employee_id == employee_id)
        .order_by(m.AttendanceRecord.work_date.desc())
        .limit(90)
    ).all()
    return {
        "items": [
            {"id": x.id, "work_date": x.work_date.isoformat(), "status": x.status, "hours": x.hours, "note": x.note}
            for x in rows
        ]
    }


@router.get("/attendance")
def organization_attendance(user=Depends(require_permission("leave.read")), db=Depends(get_db)):
    rows = db.scalars(
        select(m.AttendanceRecord)
        .join(m.Employee, m.Employee.id == m.AttendanceRecord.employee_id)
        .where(m.Employee.organization_id == org_id(user))
        .order_by(m.AttendanceRecord.work_date.desc())
        .limit(200)
    ).all()
    return {
        "items": [
            {
                "id": x.id,
                "employee_id": x.employee_id,
                "work_date": x.work_date.isoformat(),
                "status": x.status,
                "hours": x.hours,
                "note": x.note,
            }
            for x in rows
        ]
    }


@router.post("/attendance/{attendance_id}/regularize", status_code=201)
def request_attendance_regularization(
    attendance_id: str,
    data: s.AttendanceRegularizationInput,
    user=Depends(current_user),
    db=Depends(get_db),
):
    attendance = db.get(m.AttendanceRecord, attendance_id)
    employee = db.get(m.Employee, attendance.employee_id) if attendance else None
    if not attendance or not employee or employee.organization_id != org_id(user):
        raise HTTPException(404, "Attendance record not found")
    if employee.user_id != user.id and not user_has_permission(db, user.id, "leave.manage"):
        raise HTTPException(403, "You cannot regularize this attendance record")
    existing = db.scalar(
        select(m.AttendanceRegularization).where(
            m.AttendanceRegularization.attendance_id == attendance.id,
            m.AttendanceRegularization.status == "PENDING",
        )
    )
    if existing:
        raise HTTPException(409, "A regularization request is already pending")
    request = m.AttendanceRegularization(
        attendance_id=attendance.id,
        employee_id=employee.id,
        organization_id=employee.organization_id,
        **data.model_dump(),
    )
    db.add(request)
    db.flush()
    queue_approval(
        db,
        user.id,
        org_id(user),
        "ATTENDANCE_REGULARIZATION",
        "ATTENDANCE_REGULARIZATION",
        request.id,
        data.reason,
    )
    audit(db, user.id, "attendance.regularization.requested", request.id, attendance_id=attendance.id)
    db.commit()
    return {"id": request.id, "status": request.status}


@router.get("/attendance/regularizations")
def attendance_regularizations(user=Depends(require_permission("leave.read")), db=Depends(get_db)):
    rows = db.scalars(
        select(m.AttendanceRegularization)
        .where(m.AttendanceRegularization.organization_id == org_id(user))
        .order_by(m.AttendanceRegularization.created_at.desc())
    ).all()
    return {
        "items": [
            {
                "id": x.id,
                "attendance_id": x.attendance_id,
                "employee_id": x.employee_id,
                "requested_status": x.requested_status,
                "requested_hours": x.requested_hours,
                "reason": x.reason,
                "status": x.status,
                "decision_note": x.decision_note,
            }
            for x in rows
        ]
    }


@router.post("/leave/{leave_id}/decision")
def decide_leave(
    leave_id: str, data: s.StatusDecisionInput, user=Depends(require_permission("leave.manage")), db=Depends(get_db)
):
    leave = db.get(m.LeaveRequest, leave_id)
    if not leave:
        raise HTTPException(404, "Leave request not found")
    if data.decision not in {"APPROVED", "REJECTED"}:
        raise HTTPException(422, "Invalid leave decision")
    if data.decision == "REJECTED" and not data.note.strip():
        raise HTTPException(422, "A rejection reason is required")
    employee_for(db, user, leave.employee_id)
    employee_user_id = db.scalar(select(m.Employee.user_id).where(m.Employee.id == leave.employee_id))
    if employee_user_id == user.id and db.scalar(
        select(m.ApprovalRequest.id).where(
            m.ApprovalRequest.target_type == "LEAVE_REQUEST",
            m.ApprovalRequest.target_id == leave.id,
            m.ApprovalRequest.status == "PENDING",
        )
    ):
        raise HTTPException(403, "The leave requester cannot decide their own request")
    if leave.status != "PENDING":
        raise HTTPException(409, "Leave request has already been decided")
    leave.status = data.decision
    leave.decided_by = user.id
    leave.decision_note = data.note
    audit(db, user.id, "leave.decided", leave.id, decision=data.decision, employee_id=leave.employee_id)
    db.commit()
    return {"id": leave.id, "status": leave.status}


@router.post("/payroll/runs/{run_id}/decision")
def decide_payroll(
    run_id: str, data: s.StatusDecisionInput, user=Depends(require_permission("payroll.manage")), db=Depends(get_db)
):
    run = db.get(m.PayrollRun, run_id)
    if not run or run.organization_id != org_id(user):
        raise HTTPException(404, "Payroll run not found")
    if db.scalar(
        select(m.ApprovalRequest.id).where(
            m.ApprovalRequest.target_type == "PAYROLL_RUN",
            m.ApprovalRequest.target_id == run.id,
            m.ApprovalRequest.requester_id == user.id,
            m.ApprovalRequest.status == "PENDING",
        )
    ):
        raise HTTPException(403, "The payroll requester cannot decide their own run")
    if data.decision == "PAID":
        if run.status != "APPROVED":
            raise HTTPException(409, "Only approved payroll can be marked paid")
    elif run.status != "CALCULATED":
        raise HTTPException(409, "Payroll must be calculated before approval or rejection")
    if data.decision not in {"APPROVED", "REJECTED", "PAID"}:
        raise HTTPException(422, "Invalid payroll decision")
    if data.decision == "REJECTED" and not data.note.strip():
        raise HTTPException(422, "A rejection reason is required")
    run.status = data.decision
    audit(db, user.id, "payroll.run.decided", run.id, decision=data.decision, note=data.note)
    db.commit()
    return {"id": run.id, "status": run.status, "totals": run.totals}


@router.post("/exit-cases/{case_id}/decision")
def decide_exit(
    case_id: str, data: s.StatusDecisionInput, user=Depends(require_permission("exit.manage")), db=Depends(get_db)
):
    case = db.get(m.ExitCase, case_id)
    if not case:
        raise HTTPException(404, "Exit case not found")
    employee = employee_for(db, user, case.employee_id)
    if data.decision not in {"COMPLETED", "CANCELLED"}:
        raise HTTPException(422, "Invalid exit decision")
    if data.decision == "CANCELLED" and not data.note.strip():
        raise HTTPException(422, "A cancellation reason is required")
    if case.status in {"COMPLETED", "CANCELLED"}:
        raise HTTPException(409, "Exit case is already closed")
    if data.decision == "COMPLETED" and case.status != "SETTLEMENT_READY":
        raise HTTPException(409, "Exit settlement must be calculated before completion")
    if data.decision == "COMPLETED" and not db.scalar(
        select(m.ApprovalRequest.id).where(
            m.ApprovalRequest.target_type == "EXIT_CASE",
            m.ApprovalRequest.target_id == case.id,
            m.ApprovalRequest.organization_id == org_id(user),
            m.ApprovalRequest.status == "APPROVED",
        )
    ):
        raise HTTPException(409, "Exit request must be approved before completion")
    case.status = data.decision
    if data.decision == "COMPLETED":
        employee.status = "EXITED"
    elif data.decision == "CANCELLED":
        employee.status = "ACTIVE"
    audit(
        db, user.id, "employee.exit.decided", case.id, decision=data.decision, employee_id=employee.id, note=data.note
    )
    db.commit()
    return {"id": case.id, "status": case.status, "employee_status": employee.status}


@router.post("/exit-cases/{case_id}/settlement")
def calculate_settlement(
    case_id: str, data: s.SettlementInput, user=Depends(require_permission("exit.manage")), db=Depends(get_db)
):
    case = db.get(m.ExitCase, case_id)
    if not case:
        raise HTTPException(404, "Exit case not found")
    employee_for(db, user, case.employee_id)
    if case.status in {"COMPLETED", "CANCELLED"}:
        raise HTTPException(409, "Closed exit cases cannot be recalculated")
    gross = data.final_salary + data.leave_encashment + data.reimbursements
    if data.deductions > gross:
        raise HTTPException(422, "Deductions cannot exceed the gross final settlement")
    net = gross - data.deductions
    case.settlement = {**data.model_dump(), "gross": gross, "net": net, "calculated_by": user.id}
    case.status = "SETTLEMENT_READY"
    audit(db, user.id, "employee.exit.settlement_calculated", case.id, gross=gross, net=net)
    db.commit()
    return {"id": case.id, "status": case.status, "settlement": case.settlement}
