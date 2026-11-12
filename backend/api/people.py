import base64
import binascii
import copy
import csv
import hashlib
import io
import json
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime, timedelta
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response, StreamingResponse
from sqlalchemy import func, select, union

from backend import models as m
from backend import schemas as s
from backend import storage, storage_cleanup, storage_manifest
from backend.benefits_service import benefits_from_profile, merge_benefits
from backend.candidate_lifecycle import ensure_onboarding_case, onboarding_review_complete, record_candidate_status
from backend.config import settings
from backend.db import get_db
from backend.hr_access import employee_for, employee_scope_predicate, organization_id_for
from backend.hr_approvals import queue_approval
from backend.hr_lifecycle import validate_employee_status_transition, validate_reporting_line
from backend.leave_service import (
    employee_leave_balance,
    granted_leave_days,
    remaining_leave_days,
    validate_leave_request,
)
from backend.lifecycle_relationships import record_employee_relationships
from backend.payroll_service import calculate_salary_components, evaluate_payroll_formula
from backend.performance_service import validate_performance_cycle
from backend.rbac import assign_role_to_user, user_has_permission, user_has_role
from backend.security import audit, current_user, require_organization_permission, require_permission
from backend.services import notify
from backend.upload_security import scan_upload

router = APIRouter(prefix="/api/people", tags=["People and payroll"])
LAUNCH_CONTROL_KEYS = {
    "staging_deployment",
    "hosted_ci",
    "browser_e2e",
    "legal_signoff",
    "external_penetration_test",
    "backup_restore_rehearsal",
}
PROFILE_CARD_SECTIONS = {
    "bank",
    "education",
    "passport",
    "personal",
    "family",
    "address",
    "language",
    "nomination",
    "career",
}


org_id = organization_id_for


def _payroll_state_history(run: m.PayrollRun) -> list:
    return list((run.totals or {}).get("state_history") or [])


def _record_payroll_state(run: m.PayrollRun, status: str, actor_id: str, note: str = "") -> None:
    totals = dict(run.totals or {})
    history = _payroll_state_history(run)
    history.append({"status": status, "actor_user_id": actor_id, "note": note, "at": m.utcnow().isoformat()})
    totals["state_history"] = history
    run.totals = totals


def cancel_pending_approvals(db, target_type: str, target_id: str, actor_id: str, note: str) -> None:
    rows = db.scalars(
        select(m.ApprovalRequest).where(
            m.ApprovalRequest.target_type == target_type,
            m.ApprovalRequest.target_id == target_id,
            m.ApprovalRequest.status == "PENDING",
        )
    ).all()
    for row in rows:
        row.status = "CANCELLED"
        row.approver_id = actor_id
        row.decision_note = note
        row.decided_at = m.utcnow()


@router.get("/monitoring/policy")
def get_monitoring_policy(user=Depends(require_permission("settings.read")), db=Depends(get_db)):
    organization_id = org_id(user)
    policy = db.scalar(
        select(m.WorkforceMonitoringPolicy).where(m.WorkforceMonitoringPolicy.organization_id == organization_id)
    )
    if not policy:
        policy = m.WorkforceMonitoringPolicy(organization_id=organization_id)
        db.add(policy)
        db.commit()
        db.refresh(policy)
    return {
        "data": {
            "id": policy.id,
            "version": policy.version,
            "status": policy.status,
            "collection_mode": policy.collection_mode,
            "consent_required": policy.consent_required,
            "idle_threshold_minutes": policy.idle_threshold_minutes,
            "retention_days": policy.retention_days,
            "allowed_signals": policy.allowed_signals,
            "prohibited_signals": policy.prohibited_signals,
            "published_at": policy.published_at,
        }
    }


@router.put("/monitoring/policy")
def update_monitoring_policy(
    data: s.WorkforceMonitoringPolicyInput, user=Depends(require_permission("settings.update")), db=Depends(get_db)
):
    organization_id = org_id(user)
    policy = db.scalar(
        select(m.WorkforceMonitoringPolicy).where(m.WorkforceMonitoringPolicy.organization_id == organization_id)
    )
    if not policy:
        policy = m.WorkforceMonitoringPolicy(organization_id=organization_id)
        db.add(policy)
    policy.version = int(policy.version or 0) + 1
    policy.status = "DRAFT"
    policy.collection_mode = data.collection_mode
    policy.consent_required = data.consent_required
    policy.idle_threshold_minutes = data.idle_threshold_minutes
    policy.retention_days = data.retention_days
    policy.allowed_signals = data.allowed_signals
    audit(db, user.id, "monitoring.policy.updated", policy.id, version=policy.version)
    db.commit()
    db.refresh(policy)
    return {"data": {"id": policy.id, "version": policy.version, "status": policy.status}}


@router.post("/monitoring/policy/publish")
def publish_monitoring_policy(user=Depends(require_permission("settings.update")), db=Depends(get_db)):
    organization_id = org_id(user)
    policy = db.scalar(
        select(m.WorkforceMonitoringPolicy).where(m.WorkforceMonitoringPolicy.organization_id == organization_id)
    )
    if not policy:
        raise HTTPException(404, "Create a monitoring policy before publishing")
    policy.status = "ACTIVE"
    policy.published_by = user.id
    policy.published_at = m.utcnow()
    audit(db, user.id, "monitoring.policy.published", policy.id, version=policy.version)
    db.commit()
    db.refresh(policy)
    return {
        "data": {
            "id": policy.id,
            "version": policy.version,
            "status": policy.status,
            "published_at": policy.published_at,
        }
    }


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


@router.get("/reports/catalog")
def report_catalog(user=Depends(require_permission("reports.read"))):
    """List the local report definitions available to the HR report gallery."""
    return {
        "items": [
            {
                "id": "WORKFORCE",
                "name": "Workforce summary",
                "path": "/people/reports/workforce",
                "supports_date_range": False,
            },
            {
                "id": "ATTENDANCE",
                "name": "Attendance report",
                "path": "/people/reports/attendance",
                "supports_date_range": True,
            },
            {
                "id": "LEAVE_BALANCE",
                "name": "Leave balances",
                "path": "/people/reports/data/LEAVE_BALANCE",
                "supports_date_range": False,
            },
            {
                "id": "PAYROLL",
                "name": "Payroll runs",
                "path": "/people/reports/data/PAYROLL",
                "supports_date_range": False,
            },
            {
                "id": "REIMBURSEMENTS",
                "name": "Reimbursement transactions",
                "path": "/people/reports/data/REIMBURSEMENTS",
                "supports_date_range": False,
            },
            {
                "id": "NEW_JOINEES",
                "name": "New joinees",
                "path": "/people/reports/data/NEW_JOINEES",
                "supports_date_range": True,
            },
            {
                "id": "HEADCOUNT",
                "name": "Headcount",
                "path": "/people/reports/data/HEADCOUNT",
                "supports_date_range": False,
            },
            {
                "id": "SALARY_REVISIONS",
                "name": "Salary revisions",
                "path": "/people/reports/data/SALARY_REVISIONS",
                "supports_date_range": True,
            },
            {
                "id": "LOANS",
                "name": "Loan statements",
                "path": "/people/reports/data/LOANS",
                "supports_date_range": False,
            },
            {
                "id": "ADVANCES",
                "name": "Advance statements",
                "path": "/people/reports/data/ADVANCES",
                "supports_date_range": False,
            },
            {
                "id": "CONFIRMATION",
                "name": "Employee confirmation",
                "path": "/people/reports/data/CONFIRMATION",
                "supports_date_range": False,
            },
            {
                "id": "ATTENDANCE_REGULARIZATIONS",
                "name": "Attendance regularizations",
                "path": "/people/reports/data/ATTENDANCE_REGULARIZATIONS",
                "supports_date_range": False,
            },
            {
                "id": "STATUTORY_CALENDAR",
                "name": "Statutory calendar",
                "path": "/statutory/calendar",
                "supports_date_range": False,
            },
        ]
    }


@router.post("/reports/modules")
def report_modules_compat(user=Depends(require_permission("reports.read"))):
    return report_catalog(user)


@router.post("/reports/columns")
def report_columns_compat(data: dict, user=Depends(require_permission("reports.read"))):
    columns = {
        "WORKFORCE": [
            "employee_status",
            "leave_status",
            "payroll_status",
            "job_lifecycle",
            "application_status",
            "offer_status",
        ],
        "ATTENDANCE": ["employee_number", "work_date", "status", "hours", "source"],
        "LEAVE_BALANCE": ["employee_number", "policy_name", "annual_days", "used_days", "remaining_days"],
        "PAYROLL": ["period_start", "period_end", "status", "totals"],
        "REIMBURSEMENTS": ["employee_number", "amount", "period_year", "period_month", "status", "note"],
        "NEW_JOINEES": ["employee_number", "joined_at", "status", "employment_type"],
        "HEADCOUNT": ["status", "employment_type", "count"],
        "SALARY_REVISIONS": ["employee_number", "effective_from", "effective_to", "currency", "components", "status"],
        "LOANS": ["employee_number", "principal", "installments", "interest_rate", "outstanding", "status", "note"],
        "ADVANCES": ["employee_number", "amount", "installments", "outstanding", "status", "note"],
        "CONFIRMATION": ["total_employees", "decisions", "letters_released"],
        "ATTENDANCE_REGULARIZATIONS": [
            "employee_id",
            "attendance_id",
            "requested_status",
            "requested_hours",
            "reason",
            "status",
            "decision_note",
        ],
    }
    report_id = str(data.get("report_id") or data.get("module") or "").upper()
    if report_id not in columns:
        raise HTTPException(404, "Report not found")
    return {"report_id": report_id, "columns": columns[report_id]}


@router.get("/reports/formats")
def report_formats(user=Depends(require_permission("reports.read")), db=Depends(get_db)):
    org = db.get(m.Organization, org_id(user))
    return {"items": (org.org_metadata or {}).get("report_formats", []) if org else []}


@router.put("/reports/formats")
def save_report_format(data: dict, user=Depends(require_permission("organization.manage")), db=Depends(get_db)):
    report_id = str(data.get("report_id") or "").upper()
    name = str(data.get("name") or "").strip()
    columns = data.get("columns")
    if not report_id or not name or not isinstance(columns, list) or not all(isinstance(item, str) for item in columns):
        raise HTTPException(422, "report_id, name, and columns are required")
    org = db.get(m.Organization, org_id(user))
    formats = [item for item in (org.org_metadata or {}).get("report_formats", []) if item.get("id") != data.get("id")]
    item = {"id": str(data.get("id") or uuid4()), "report_id": report_id, "name": name, "columns": columns}
    formats.append(item)
    org.org_metadata = {**(org.org_metadata or {}), "report_formats": formats}
    audit(db, user.id, "report.format.saved", item["id"], report_id=report_id)
    db.commit()
    return item


@router.get("/reports/data/{report_id}")
def dynamic_report_data(
    report_id: str,
    from_date: str | None = None,
    to_date: str | None = None,
    user=Depends(require_permission("reports.read")),
    db=Depends(get_db),
):
    organization_id = org_id(user)
    if report_id.upper() == "WORKFORCE":
        return workforce_report(user, db)
    if report_id.upper() == "ATTENDANCE":
        return attendance_report(from_date=from_date, to_date=to_date, employee_id=None, user=user, db=db)
    if report_id.upper() == "LEAVE_BALANCE":
        employees = db.scalars(
            select(m.Employee)
            .where(m.Employee.organization_id == organization_id, employee_scope_predicate(db, user))
            .order_by(m.Employee.employee_number)
        ).all()
        policies = db.scalars(
            select(m.LeavePolicy).where(
                m.LeavePolicy.organization_id == organization_id, m.LeavePolicy.active.is_(True)
            )
        ).all()
        items = []
        for employee in employees:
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
                items.append(
                    {
                        "employee_id": employee.id,
                        "employee_number": employee.employee_number,
                        "policy_id": policy.id,
                        "policy_name": policy.name,
                        "annual_days": policy.annual_days,
                        "used_days": float(used),
                        "remaining_days": max(0, float(policy.annual_days) - float(used)),
                    }
                )
        return {"report_id": "LEAVE_BALANCE", "items": items}
    if report_id.upper() == "PAYROLL":
        runs = db.scalars(
            select(m.PayrollRun)
            .where(m.PayrollRun.organization_id == organization_id)
            .order_by(m.PayrollRun.period_end.desc())
        ).all()
        return {
            "report_id": "PAYROLL",
            "items": [
                {
                    "id": run.id,
                    "period_start": run.period_start.isoformat(),
                    "period_end": run.period_end.isoformat(),
                    "status": run.status,
                    "totals": run.totals,
                }
                for run in runs
            ],
        }
    if report_id.upper() == "REIMBURSEMENTS":
        rows = db.execute(
            select(m.PayrollAdjustment, m.Employee.employee_number)
            .join(m.Employee, m.Employee.id == m.PayrollAdjustment.employee_id)
            .where(
                m.PayrollAdjustment.organization_id == organization_id,
                m.PayrollAdjustment.adjustment_type == "REIMBURSEMENT",
            )
            .order_by(m.PayrollAdjustment.period_year.desc(), m.PayrollAdjustment.period_month.desc())
        ).all()
        return {
            "report_id": "REIMBURSEMENTS",
            "items": [
                {
                    "id": adjustment.id,
                    "employee_number": employee_number,
                    "amount": adjustment.amount,
                    "period_year": adjustment.period_year,
                    "period_month": adjustment.period_month,
                    "status": adjustment.status,
                    "note": adjustment.note,
                }
                for adjustment, employee_number in rows
            ],
        }
    if report_id.upper() == "NEW_JOINEES":
        query = select(m.Employee).where(
            m.Employee.organization_id == organization_id,
            m.Employee.joined_at.is_not(None),
        )
        if from_date:
            query = query.where(m.Employee.joined_at >= from_date)
        if to_date:
            query = query.where(m.Employee.joined_at < to_date)
        employees = db.scalars(query.order_by(m.Employee.joined_at.desc())).all()
        return {
            "report_id": "NEW_JOINEES",
            "items": [
                {
                    "id": employee.id,
                    "employee_number": employee.employee_number,
                    "joined_at": employee.joined_at.isoformat(),
                    "status": employee.status,
                    "employment_type": employee.employment_type,
                }
                for employee in employees
            ],
        }
    if report_id.upper() == "HEADCOUNT":
        rows = db.execute(
            select(m.Employee.status, m.Employee.employment_type, func.count(m.Employee.id))
            .where(m.Employee.organization_id == organization_id)
            .group_by(m.Employee.status, m.Employee.employment_type)
            .order_by(m.Employee.status, m.Employee.employment_type)
        ).all()
        return {
            "report_id": "HEADCOUNT",
            "items": [
                {"status": status, "employment_type": employment_type, "count": count}
                for status, employment_type, count in rows
            ],
        }
    if report_id.upper() == "SALARY_REVISIONS":
        query = (
            select(m.SalaryStructure, m.Employee.employee_number)
            .join(m.Employee, m.Employee.id == m.SalaryStructure.employee_id)
            .where(m.SalaryStructure.organization_id == organization_id)
        )
        if from_date:
            query = query.where(m.SalaryStructure.effective_from >= from_date)
        if to_date:
            query = query.where(m.SalaryStructure.effective_from < to_date)
        rows = db.execute(query.order_by(m.SalaryStructure.effective_from.desc())).all()
        return {
            "report_id": "SALARY_REVISIONS",
            "items": [
                {
                    "id": salary.id,
                    "employee_number": employee_number,
                    "effective_from": salary.effective_from.isoformat(),
                    "effective_to": salary.effective_to.isoformat() if salary.effective_to else None,
                    "currency": salary.currency,
                    "components": salary.components,
                    "status": salary.status,
                }
                for salary, employee_number in rows
            ],
        }
    if report_id.upper() == "LOANS":
        rows = db.execute(
            select(m.PayrollLoan, m.Employee.employee_number)
            .join(m.Employee, m.Employee.id == m.PayrollLoan.employee_id)
            .where(m.PayrollLoan.organization_id == organization_id)
            .order_by(m.PayrollLoan.created_at.desc())
        ).all()
        return {
            "report_id": "LOANS",
            "items": [
                {
                    "id": loan.id,
                    "employee_number": employee_number,
                    "principal": loan.principal,
                    "installments": loan.installments,
                    "interest_rate": loan.interest_rate,
                    "outstanding": loan.outstanding,
                    "status": loan.status,
                    "note": loan.note,
                }
                for loan, employee_number in rows
            ],
        }
    if report_id.upper() == "ADVANCES":
        rows = db.execute(
            select(m.PayrollAdvance, m.Employee.employee_number)
            .join(m.Employee, m.Employee.id == m.PayrollAdvance.employee_id)
            .where(m.PayrollAdvance.organization_id == organization_id)
            .order_by(m.PayrollAdvance.created_at.desc())
        ).all()
        return {
            "report_id": "ADVANCES",
            "items": [
                {
                    "id": advance.id,
                    "employee_number": employee_number,
                    "amount": advance.amount,
                    "installments": advance.installments,
                    "outstanding": advance.outstanding,
                    "status": advance.status,
                    "note": advance.note,
                }
                for advance, employee_number in rows
            ],
        }
    if report_id.upper() == "CONFIRMATION":
        return {"report_id": "CONFIRMATION", **confirmation_report(user, db)}
    if report_id.upper() == "ATTENDANCE_REGULARIZATIONS":
        rows = db.scalars(
            select(m.AttendanceRegularization)
            .where(m.AttendanceRegularization.organization_id == organization_id)
            .order_by(m.AttendanceRegularization.created_at.desc())
        ).all()
        return {
            "report_id": "ATTENDANCE_REGULARIZATIONS",
            "items": [
                {
                    "id": row.id,
                    "employee_id": row.employee_id,
                    "attendance_id": row.attendance_id,
                    "requested_status": row.requested_status,
                    "requested_hours": row.requested_hours,
                    "reason": row.reason,
                    "status": row.status,
                    "decision_note": row.decision_note,
                }
                for row in rows
            ],
        }
    raise HTTPException(404, "Report not found")


@router.get("/reports/data/{report_id}/export")
def dynamic_report_export(
    report_id: str,
    from_date: str | None = None,
    to_date: str | None = None,
    user=Depends(require_permission("reports.read")),
    db=Depends(get_db),
):
    """Export any local report-gallery dataset as a portable CSV file."""
    payload = dynamic_report_data(report_id, from_date, to_date, user, db)
    items = payload.get("items") if isinstance(payload, dict) else None
    if not isinstance(items, list):
        items = (
            [{"report_id": report_id.upper(), **payload}]
            if isinstance(payload, dict)
            else [{"report_id": report_id.upper(), "value": payload}]
        )
    rows = [item for item in items if isinstance(item, dict)]
    fields = list(dict.fromkeys(key for row in rows for key in row))
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=fields or ["report_id"], extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow(
            {
                key: value if isinstance(value, (str, int, float, type(None))) else json.dumps(value)
                for key, value in row.items()
            }
        )
    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{report_id.lower()}-report.csv"'},
    )


@router.get("/reports/attendance")
def attendance_report(
    from_date: str | None = None,
    to_date: str | None = None,
    employee_id: str | None = None,
    user=Depends(require_permission("reports.read")),
    db=Depends(get_db),
):
    """Return organization-scoped attendance rows for the admin attendance report."""
    query = (
        select(m.AttendanceRecord, m.Employee.employee_number)
        .join(m.Employee, m.Employee.id == m.AttendanceRecord.employee_id)
        .where(m.Employee.organization_id == org_id(user), employee_scope_predicate(db, user))
    )
    if employee_id:
        query = query.where(m.AttendanceRecord.employee_id == employee_id)
    if from_date:
        query = query.where(m.AttendanceRecord.work_date >= from_date)
    if to_date:
        query = query.where(m.AttendanceRecord.work_date < to_date)
    rows = db.execute(query.order_by(m.AttendanceRecord.work_date.desc())).all()
    return {
        "items": [
            {
                "id": record.id,
                "employee_id": record.employee_id,
                "employee_number": number,
                "work_date": record.work_date.isoformat(),
                "status": record.status,
                "hours": record.hours,
                "source": record.source,
                "note": record.note,
            }
            for record, number in rows
        ]
    }


@router.get("/reports/attendance/export")
def export_attendance_report(
    from_date: str | None = None,
    to_date: str | None = None,
    employee_id: str | None = None,
    user=Depends(require_permission("reports.read")),
    db=Depends(get_db),
):
    query = (
        select(m.AttendanceRecord, m.Employee.employee_number)
        .join(m.Employee, m.Employee.id == m.AttendanceRecord.employee_id)
        .where(m.Employee.organization_id == org_id(user), employee_scope_predicate(db, user))
    )
    if employee_id:
        query = query.where(m.AttendanceRecord.employee_id == employee_id)
    if from_date:
        query = query.where(m.AttendanceRecord.work_date >= from_date)
    if to_date:
        query = query.where(m.AttendanceRecord.work_date < to_date)
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["employee_number", "work_date", "status", "hours", "source", "note"])
    for record, number in db.execute(query.order_by(m.AttendanceRecord.work_date.desc())).all():
        writer.writerow([number, record.work_date.isoformat(), record.status, record.hours, record.source, record.note])
    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="attendance-report.csv"'},
    )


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


@router.get("/exit-cases/{case_id}/checklist")
def get_exit_checklist(case_id: str, user=Depends(require_permission("exit.manage")), db=Depends(get_db)):
    case = db.scalar(
        select(m.ExitCase)
        .join(m.Employee, m.Employee.id == m.ExitCase.employee_id)
        .where(m.ExitCase.id == case_id, m.Employee.organization_id == org_id(user))
    )
    if not case:
        raise HTTPException(404, "Exit case not found")
    return {"id": case.id, "employee_id": case.employee_id, "checklist": case.checklist or {}}


@router.put("/exit-cases/{case_id}/checklist")
def update_exit_checklist(
    case_id: str, data: dict, user=Depends(require_permission("exit.manage")), db=Depends(get_db)
):
    case = db.scalar(
        select(m.ExitCase)
        .join(m.Employee, m.Employee.id == m.ExitCase.employee_id)
        .where(m.ExitCase.id == case_id, m.Employee.organization_id == org_id(user))
    )
    if not case:
        raise HTTPException(404, "Exit case not found")
    previous_status = (case.checklist or {}).get("previous_employee_status")
    case.checklist = {**data, **({"previous_employee_status": previous_status} if previous_status else {})}
    audit(
        db,
        user.id,
        "employee.exit.checklist.updated",
        case.id,
        employee_id=case.employee_id,
        sections=list(data.keys()),
    )
    db.commit()
    return {"id": case.id, "employee_id": case.employee_id, "checklist": case.checklist}


@router.get("/exit-cases/{case_id}/relieving-letter")
def get_relieving_letter(case_id: str, user=Depends(require_permission("exit.manage")), db=Depends(get_db)):
    case = db.scalar(
        select(m.ExitCase)
        .join(m.Employee, m.Employee.id == m.ExitCase.employee_id)
        .where(m.ExitCase.id == case_id, m.Employee.organization_id == org_id(user))
    )
    if not case:
        raise HTTPException(404, "Exit case not found")
    return {"id": case.id, "letter": (case.checklist or {}).get("relieving_letter")}


@router.post("/exit-cases/{case_id}/relieving-letter/release")
def release_relieving_letter(
    case_id: str, data: s.RelievingLetterInput, user=Depends(require_permission("exit.manage")), db=Depends(get_db)
):
    case = db.scalar(
        select(m.ExitCase)
        .join(m.Employee, m.Employee.id == m.ExitCase.employee_id)
        .where(m.ExitCase.id == case_id, m.Employee.organization_id == org_id(user))
    )
    if not case:
        raise HTTPException(404, "Exit case not found")
    if case.status not in {"APPROVED", "COMPLETED", "SETTLED"}:
        raise HTTPException(409, "Exit case must be approved before releasing the relieving letter")
    checklist = case.checklist or {}
    existing = checklist.get("relieving_letter")
    if existing and existing.get("released_at"):
        raise HTTPException(409, "Relieving letter is already released")
    letter = {"status": "RELEASED", "released_at": m.utcnow().isoformat(), "released_by": user.id, "note": data.note}
    case.checklist = {**checklist, "relieving_letter": letter}
    audit(db, user.id, "employee.exit.relieving_letter.released", case.id, employee_id=case.employee_id)
    db.commit()
    return {"id": case.id, "letter": letter}


@router.post("/exit-cases/{case_id}/early-relief")
def submit_early_relief(case_id: str, data: dict, user=Depends(require_permission("exit.manage")), db=Depends(get_db)):
    case = db.get(m.ExitCase, case_id)
    if not case or not db.scalar(
        select(m.Employee.id).where(m.Employee.id == case.employee_id, m.Employee.organization_id == org_id(user))
    ):
        raise HTTPException(404, "Exit case not found")
    if case.status in {"COMPLETED", "CANCELLED", "WITHDRAWN"}:
        raise HTTPException(409, "Exit case is already closed")
    try:
        requested = datetime.fromisoformat(str(data.get("last_working_day")))
    except (TypeError, ValueError):
        raise HTTPException(422, "last_working_day must be an ISO date") from None
    if case.last_working_day and requested >= case.last_working_day:
        raise HTTPException(422, "Early relief date must be earlier than the current last working day")
    case.last_working_day = requested
    case.checklist = {
        **(case.checklist or {}),
        "early_relief": {
            "requested_at": m.utcnow().isoformat(),
            "requested_by": user.id,
            "reason": str(data.get("reason") or ""),
        },
    }
    audit(
        db,
        user.id,
        "employee.exit.early_relief.requested",
        case.id,
        employee_id=case.employee_id,
        last_working_day=requested.isoformat(),
    )
    db.commit()
    return {
        "id": case.id,
        "last_working_day": case.last_working_day.isoformat(),
        "status": case.status,
        "early_relief": case.checklist["early_relief"],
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
    validate_reporting_line(db, org_id(user), None, data.manager_id)
    profile = {
        **data.profile,
        "source_offer_id": offer.id,
        "source_application_id": application.id,
        "offer_title": offer.title,
        "offer_salary": offer.salary,
        "offer_currency": offer.currency,
    }
    onboarding = ensure_onboarding_case(db, offer, application, job)
    employee = m.Employee(
        organization_id=org_id(user),
        user_id=data.user_id,
        employee_number=data.employee_number,
        unit_id=data.unit_id,
        position_id=data.position_id,
        manager_id=data.manager_id,
        employment_type=data.employment_type,
        joined_at=data.joined_at or offer.start_date,
        source_application_id=application.id,
        source_offer_id=offer.id,
        profile=profile,
        status="ONBOARDING",
    )
    db.add(employee)
    db.flush()
    onboarding.employee_id = employee.id
    onboarding.status = "IN_PROGRESS"
    candidate = db.get(m.User, data.user_id)
    if candidate:
        candidate.employee_status = "ONBOARDING"
        if candidate.candidate_status not in {"ONBOARDING", "EMPLOYEE"}:
            record_candidate_status(
                db,
                candidate,
                "ONBOARDING",
                actor_id=user.id,
                note="Company started the onboarding case.",
                application_id=application.id,
                offer_id=offer.id,
                validate=False,
            )
    record_employee_relationships(db, employee, user)
    # A candidate keeps the same account, but the accepted company offer makes
    # the employee self-service portal the primary workspace for this login.
    # The original candidate role remains attached as history/eligibility data
    # without exposing candidate navigation as the default experience.
    assign_role_to_user(db, data.user_id, "employee", is_primary=True, assigned_by=user.id)
    audit(
        db,
        user.id,
        "offer.converted_to_employee",
        offer.id,
        employee_number=data.employee_number,
        application_id=application.id,
        onboarding_case_id=onboarding.id,
    )
    db.commit()
    db.refresh(employee)
    return {
        "id": employee.id,
        "employee_number": employee.employee_number,
        "status": employee.status,
        "offer_id": offer.id,
        "application_id": application.id,
        "onboarding_case_id": onboarding.id,
    }


@router.post("/offers/{offer_id}/decline")
def decline_offer(
    offer_id: str, data: dict | None = None, user=Depends(require_permission("employees.manage")), db=Depends(get_db)
):
    row = db.execute(
        select(m.Offer, m.Application, m.Job)
        .join(m.Application, m.Application.id == m.Offer.application_id)
        .join(m.Job, m.Job.id == m.Application.job_id)
        .where(m.Offer.id == offer_id, m.Job.organization_id == org_id(user))
    ).first()
    if not row:
        raise HTTPException(404, "Offer not found")
    offer, application, _job = row
    if offer.status not in {"SENT", "ACCEPTED"}:
        raise HTTPException(409, "Only sent or accepted offers can be declined")
    reason = (data or {}).get("reason", "")
    offer.status = "DECLINED"
    application.status = "REJECTED"
    audit(db, user.id, "offer.declined", offer.id, reason=reason)
    db.commit()
    return {"id": offer.id, "status": offer.status, "reason": reason}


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
        select(m.Employee)
        .where(m.Employee.organization_id == org_id(user), employee_scope_predicate(db, user))
        .order_by(m.Employee.employee_number)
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
                "confirmation_decision": (x.profile or {}).get("confirmation_decision"),
            }
            for x in rows
        ]
    }


@router.get("/employees/master-dropdowns")
def employee_master_dropdowns(user=Depends(require_permission("employees.read")), db=Depends(get_db)):
    organization_id = org_id(user)
    units = db.scalars(
        select(m.OrganizationUnit)
        .where(m.OrganizationUnit.organization_id == organization_id, m.OrganizationUnit.active.is_(True))
        .order_by(m.OrganizationUnit.name)
    ).all()
    positions = db.scalars(
        select(m.Position)
        .where(m.Position.organization_id == organization_id, m.Position.active.is_(True))
        .order_by(m.Position.title)
    ).all()
    shifts = db.scalars(
        select(m.WorkShift)
        .where(m.WorkShift.organization_id == organization_id, m.WorkShift.active.is_(True))
        .order_by(m.WorkShift.name)
    ).all()
    return {
        "units": [{"id": row.id, "code": row.code, "name": row.name, "unit_type": row.unit_type} for row in units],
        "positions": [{"id": row.id, "code": row.code, "title": row.title, "level": row.level} for row in positions],
        "shifts": [{"id": row.id, "code": row.code, "name": row.name} for row in shifts],
        "statuses": ["ONBOARDING", "ACTIVE", "EXIT_PENDING", "EXITED", "INACTIVE"],
        "employment_types": ["FULL_TIME", "PART_TIME", "CONTRACT", "CONSULTANT", "INTERN"],
        "local_only": True,
    }


@router.get("/employees/series")
def employee_series(prefix: str = "EMP", user=Depends(require_permission("employees.read")), db=Depends(get_db)):
    prefix = (prefix or "EMP").strip().upper()[:20]
    numbers = db.scalars(
        select(m.Employee.employee_number).where(
            m.Employee.organization_id == org_id(user), m.Employee.employee_number.like(prefix + "%")
        )
    ).all()
    highest = 0
    for number in numbers:
        suffix = str(number)[len(prefix) :]
        if suffix.isdigit():
            highest = max(highest, int(suffix))
    return {
        "prefix": prefix,
        "next_employee_number": f"{prefix}{highest + 1:04d}",
        "existing_count": len(numbers),
        "local_only": True,
    }


@router.get("/employees/paged")
def employees_paged(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    search: str | None = Query(default=None),
    status: str | None = Query(default=None),
    user=Depends(require_permission("employees.read")),
    db=Depends(get_db),
):
    query = select(m.Employee).where(m.Employee.organization_id == org_id(user), employee_scope_predicate(db, user))
    if search:
        query = query.where(m.Employee.employee_number.ilike(f"%{search.strip()}%"))
    if status:
        query = query.where(m.Employee.status == status)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.scalars(query.order_by(m.Employee.employee_number).offset((page - 1) * page_size).limit(page_size)).all()
    return {
        "items": [
            {
                "id": row.id,
                "employee_number": row.employee_number,
                "status": row.status,
                "employment_type": row.employment_type,
                "joined_at": row.joined_at.isoformat() if row.joined_at else None,
            }
            for row in rows
        ],
        "page": page,
        "page_size": page_size,
        "total": total,
        "pages": (total + page_size - 1) // page_size,
    }


@router.get("/onboarding")
def onboarding_queue(
    status: str | None = Query(default=None),
    user=Depends(require_permission("employees.read")),
    db=Depends(get_db),
):
    """List organization-scoped pre-onboarding records for the HR queue."""
    query = select(m.Employee).where(m.Employee.organization_id == org_id(user), employee_scope_predicate(db, user))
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


@router.get("/candidate-onboarding")
def candidate_onboarding_queue(
    status: str | None = Query(default=None),
    user=Depends(require_permission("employees.read")),
    db=Depends(get_db),
):
    """Return the organization-scoped candidate onboarding review queue."""
    query = select(m.OnboardingCase).where(m.OnboardingCase.organization_id == org_id(user))
    if status:
        query = query.where(m.OnboardingCase.status == status.upper())
    rows = db.scalars(query.order_by(m.OnboardingCase.updated_at.desc())).all()
    return {
        "items": [
            {
                "id": row.id,
                "candidate_user_id": row.candidate_user_id,
                "application_id": row.application_id,
                "offer_id": row.offer_id,
                "employee_id": row.employee_id,
                "status": row.status,
                "required_items": row.required_items,
                "item_status": row.item_status,
                "candidate_data": row.candidate_data,
                "progress": {
                    "completed": sum(
                        (row.item_status or {}).get(item) in {"UPLOADED", "ACCEPTED", "COMPLETED"}
                        for item in (row.required_items or [])
                    ),
                    "total": len(row.required_items or []),
                },
                "candidate": {
                    "id": candidate.id,
                    "name": candidate.name,
                    "email": candidate.email,
                }
                if (candidate := db.get(m.User, row.candidate_user_id))
                else None,
            }
            for row in rows
        ]
    }


@router.get("/candidate-onboarding/{case_id}")
def candidate_onboarding_review_case(
    case_id: str, user=Depends(require_permission("employees.read")), db=Depends(get_db)
):
    row = db.scalar(
        select(m.OnboardingCase).where(
            m.OnboardingCase.id == case_id,
            m.OnboardingCase.organization_id == org_id(user),
        )
    )
    if not row:
        raise HTTPException(404, "Candidate onboarding case not found")
    documents = db.scalars(
        select(m.EmployeeDocument)
        .where(m.EmployeeDocument.onboarding_case_id == row.id, m.EmployeeDocument.organization_id == org_id(user))
        .order_by(m.EmployeeDocument.document_type, m.EmployeeDocument.version.desc())
    ).all()
    reviews = db.scalars(
        select(m.CandidateOnboardingItemReview)
        .where(m.CandidateOnboardingItemReview.case_id == row.id)
        .order_by(m.CandidateOnboardingItemReview.created_at.desc())
    ).all()
    return {
        "id": row.id,
        "status": row.status,
        "candidate_user_id": row.candidate_user_id,
        "candidate": {
            "id": candidate.id,
            "name": candidate.name,
            "email": candidate.email,
        }
        if (candidate := db.get(m.User, row.candidate_user_id))
        else None,
        "required_items": row.required_items,
        "item_status": row.item_status,
        "candidate_data": row.candidate_data,
        "documents": [
            {
                "id": document.id,
                "document_type": document.document_type,
                "file_name": (document.metadata_json or {}).get("original_file_name", "document"),
                "status": document.status,
                "version": document.version,
                "review_note": document.review_note or (document.metadata_json or {}).get("review_note", ""),
                "expires_at": document.expires_at.isoformat() if document.expires_at else None,
            }
            for document in documents
        ],
        "reviews": [
            {
                "item_key": review.item_key,
                "status": review.status,
                "note": review.note,
                "reviewer_user_id": review.reviewer_user_id,
                "created_at": review.created_at.isoformat(),
            }
            for review in reviews
        ],
    }


@router.post("/candidate-onboarding/{case_id}/items/{item_key}/review")
def review_candidate_onboarding_item(
    case_id: str,
    item_key: str,
    data: s.CandidateOnboardingItemReviewInput,
    user=Depends(require_permission("employees.manage")),
    db=Depends(get_db),
):
    row = db.scalar(
        select(m.OnboardingCase).where(
            m.OnboardingCase.id == case_id,
            m.OnboardingCase.organization_id == org_id(user),
        )
    )
    if not row:
        raise HTTPException(404, "Candidate onboarding case not found")
    normalized_item = item_key.upper()
    if normalized_item not in (row.required_items or []):
        raise HTTPException(422, "This item is not required for the onboarding case")
    if row.status in {"COMPLETED", "CANCELLED"}:
        raise HTTPException(409, "This onboarding case is closed")
    row.item_status = {**(row.item_status or {}), normalized_item: data.status}
    review = m.CandidateOnboardingItemReview(
        case_id=row.id,
        item_key=normalized_item,
        status=data.status,
        note=data.note,
        reviewer_user_id=user.id,
    )
    db.add(review)
    if any(
        (row.item_status or {}).get(item) in {"REJECTED", "RESUBMISSION_REQUIRED"}
        for item in (row.required_items or [])
    ):
        row.status = "RESUBMISSION_REQUIRED"
    else:
        row.status = "APPROVED" if onboarding_review_complete(row) else "UNDER_REVIEW"
    row.reviewed_at = m.utcnow()
    row.reviewed_by = user.id
    notify(
        db,
        row.candidate_user_id,
        "Onboarding item reviewed",
        f"{normalized_item.replace('_', ' ').title()} is now {data.status.replace('_', ' ').lower()}.",
        "/candidate/onboarding",
        "onboarding",
    )
    audit(
        db,
        user.id,
        "candidate.onboarding.item_reviewed",
        review.id,
        case_id=row.id,
        item_key=normalized_item,
        status=data.status,
    )
    db.commit()
    return {
        "id": review.id,
        "case_id": row.id,
        "item_key": normalized_item,
        "status": data.status,
        "case_status": row.status,
    }


@router.post("/employees", status_code=201)
def create_employee(
    data: s.EmployeeInput,
    user=Depends(require_organization_permission("employees.manage")),
    db=Depends(get_db),
):
    linked_user = db.get(m.User, data.user_id)
    if not linked_user or linked_user.organization_id != org_id(user):
        raise HTTPException(422, "Employee user must belong to this organization")
    accepted_offer = db.execute(
        select(m.Offer, m.Application, m.Job)
        .join(m.Application, m.Application.id == m.Offer.application_id)
        .join(m.Job, m.Job.id == m.Application.job_id)
        .where(
            m.Application.user_id == data.user_id,
            m.Job.organization_id == org_id(user),
            m.Offer.status == "ACCEPTED",
        )
        .order_by(m.Offer.created_at.desc())
    ).first()
    if accepted_offer:
        offer, application, job = accepted_offer
        case = db.scalar(select(m.OnboardingCase).where(m.OnboardingCase.offer_id == offer.id))
        if not case or case.status not in {"APPROVED", "COMPLETED"} or not onboarding_review_complete(case):
            raise HTTPException(
                409, "Accepted offers must complete the approved onboarding case before employee creation"
            )
        if case.employee_id:
            raise HTTPException(409, "The approved onboarding case is already linked to an employee")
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
    validate_reporting_line(db, org_id(user), None, data.manager_id)
    row = m.Employee(organization_id=org_id(user), status="ONBOARDING", **data.model_dump())
    if accepted_offer:
        offer, application, _job = accepted_offer
        row.source_application_id = application.id
        row.source_offer_id = offer.id
        row.profile = {
            **(row.profile or {}),
            "source_application_id": application.id,
            "source_offer_id": offer.id,
            "offer_title": offer.title,
        }
    db.add(row)
    db.flush()
    linked_user.employee_status = "ONBOARDING"
    if accepted_offer:
        accepted_offer[0].status = "ACCEPTED"
        case.employee_id = row.id
        case.status = "APPROVED"
        record_employee_relationships(db, row, user)
    audit(db, user.id, "employee.created", row.id, employee_number=row.employee_number)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "employee_number": row.employee_number, "status": row.status}


@router.post("/employees/import")
def import_employees(
    data: s.EmployeeBulkImportInput, user=Depends(require_permission("employees.manage")), db=Depends(get_db)
):
    organization_id = org_id(user)
    employee_numbers = [row.employee_number for row in data.rows]
    user_ids = [row.user_id for row in data.rows]
    errors = []
    duplicate_employee_numbers = {value for value in employee_numbers if employee_numbers.count(value) > 1}
    duplicate_user_ids = {value for value in user_ids if user_ids.count(value) > 1}
    existing = set(
        db.scalars(
            select(m.Employee.employee_number).where(
                m.Employee.organization_id == organization_id, m.Employee.employee_number.in_(employee_numbers)
            )
        ).all()
    )
    for index, row in enumerate(data.rows, start=1):
        row_errors = []
        if row.employee_number in duplicate_employee_numbers:
            row_errors.append("Duplicate employee number in import")
        if row.user_id in duplicate_user_ids:
            row_errors.append("A user may appear only once in an employee import")
        linked_user = db.get(m.User, row.user_id)
        if not linked_user or linked_user.organization_id != organization_id:
            row_errors.append("Employee user must belong to this organization")
        if row.employee_number in existing:
            row_errors.append("Employee number already exists in this organization")
        if db.scalar(
            select(m.Employee.id).where(
                m.Employee.organization_id == organization_id, m.Employee.user_id == row.user_id
            )
        ):
            row_errors.append("User is already linked to an employee in this organization")
        if row.unit_id and not db.scalar(
            select(m.OrganizationUnit.id).where(
                m.OrganizationUnit.id == row.unit_id,
                m.OrganizationUnit.organization_id == organization_id,
            )
        ):
            row_errors.append("Employee unit does not belong to this organization")
        if row.position_id and not db.scalar(
            select(m.Position.id).where(
                m.Position.id == row.position_id,
                m.Position.organization_id == organization_id,
            )
        ):
            row_errors.append("Employee position does not belong to this organization")
        if row.manager_id and not db.scalar(
            select(m.Employee.id).where(
                m.Employee.id == row.manager_id,
                m.Employee.organization_id == organization_id,
            )
        ):
            row_errors.append("Employee manager does not belong to this organization")
        if row_errors:
            errors.append({"row": index, "employee_number": row.employee_number, "errors": row_errors})
    if errors or data.dry_run:
        return {
            "dry_run": data.dry_run,
            "total": len(data.rows),
            "valid": len(data.rows) - len(errors),
            "invalid": len(errors),
            "errors": errors,
        }
    created = []
    for row in data.rows:
        employee = m.Employee(organization_id=organization_id, status="ONBOARDING", **row.model_dump())
        db.add(employee)
        db.flush()
        audit(db, user.id, "employee.imported", employee.id, employee_number=employee.employee_number)
        created.append({"id": employee.id, "employee_number": employee.employee_number, "status": employee.status})
    db.commit()
    return {"dry_run": False, "total": len(data.rows), "valid": len(created), "invalid": 0, "items": created}


@router.get("/employees/import-template")
def employee_import_template(user=Depends(require_permission("employees.manage"))):
    """Download the local employee import contract used by CSV/XLSX imports."""
    content = "user_id,employee_number,employment_type,unit_id,position_id,manager_id\n"
    return Response(
        content=content,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="employee-import-template.csv"'},
    )


@router.post("/employees/import-spreadsheet")
def import_employees_spreadsheet(
    data: s.EmployeeSpreadsheetImportInput, user=Depends(require_permission("employees.manage")), db=Depends(get_db)
):
    """Parse a local CSV/XLSX employee sheet and reuse the validated import path."""
    try:
        raw = base64.b64decode(data.base64_data, validate=True)
        suffix = data.file_name.lower().rsplit(".", 1)[-1]
        if suffix == "csv":
            rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
        elif suffix == "xlsx":
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                ns = {"x": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
                shared = []
                if "xl/sharedStrings.xml" in archive.namelist():
                    root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
                    shared = ["".join(node.itertext()) for node in root.findall("x:si", ns)]
                sheet = ET.fromstring(archive.read("xl/worksheets/sheet1.xml"))
                parsed = []
                for row in sheet.findall("x:sheetData/x:row", ns):
                    values = []
                    for cell in row.findall("x:c", ns):
                        value = cell.find("x:v", ns)
                        text = "" if value is None else value.text or ""
                        if cell.get("t") == "s" and text.isdigit() and int(text) < len(shared):
                            text = shared[int(text)]
                        values.append(text)
                    parsed.append(values)
                rows = [dict(zip(parsed[0], values)) for values in parsed[1:]] if parsed else []
        else:
            raise HTTPException(422, "Only CSV and XLSX employee spreadsheets are supported")
        if not rows:
            raise HTTPException(422, "The spreadsheet contains no data rows")
        normalized = [
            s.EmployeeInput(**{key: value for key, value in row.items() if value not in (None, "")}).model_dump()
            for row in rows
        ]
        return import_employees(s.EmployeeBulkImportInput(rows=normalized, dry_run=data.dry_run), user, db)
    except (ValueError, UnicodeDecodeError, zipfile.BadZipFile, ET.ParseError) as exc:
        raise HTTPException(422, f"Invalid employee spreadsheet: {exc}") from exc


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


@router.post("/employees/{employee_id}/custom-parameters")
def save_employee_custom_parameters(
    employee_id: str, data: dict, user=Depends(require_permission("employees.manage")), db=Depends(get_db)
):
    """Persist dynamic employee-detail fields in the local profile document."""
    row = employee_for(db, user, employee_id)
    if not isinstance(data, dict):
        raise HTTPException(422, "Custom parameters must be an object")
    profile = dict(row.profile or {})
    current = dict(profile.get("custom_parameters") or {})
    current.update(data)
    profile["custom_parameters"] = current
    row.profile = profile
    audit(db, user.id, "employee.custom_parameters.saved", row.id, keys=sorted(data.keys()))
    db.commit()
    return {"employee_id": row.id, "parameters": current, "local_only": True}


@router.get("/employees/{employee_id}/custom-parameters")
def employee_custom_parameters(
    employee_id: str, user=Depends(require_permission("employees.read")), db=Depends(get_db)
):
    row = employee_for(db, user, employee_id)
    return {"employee_id": row.id, "parameters": (row.profile or {}).get("custom_parameters", {}), "local_only": True}


@router.get("/employees/{employee_id}/internal-external")
def employee_internal_external(
    employee_id: str, user=Depends(require_permission("employees.read")), db=Depends(get_db)
):
    row = employee_for(db, user, employee_id)
    profile = row.profile or {}
    classification = str(
        profile.get("employee_classification")
        or profile.get("worker_category")
        or ("INTERNAL" if row.employment_type not in {"CONTRACT", "CONSULTANT", "VENDOR"} else "EXTERNAL")
    ).upper()
    if classification not in {"INTERNAL", "EXTERNAL"}:
        classification = "INTERNAL"
    return {
        "employee_id": row.id,
        "classification": classification,
        "employment_type": row.employment_type,
        "local_only": True,
    }


@router.get("/employees/{employee_id}/benefits")
def employee_benefits(employee_id: str, user=Depends(require_permission("employees.read")), db=Depends(get_db)):
    row = employee_for(db, user, employee_id)
    return {"employee_id": row.id, "benefits": benefits_from_profile(row.profile)}


@router.get("/employees/{employee_id}/profile-sections/{section}")
def get_employee_profile_section(
    employee_id: str, section: str, user=Depends(require_permission("employees.read")), db=Depends(get_db)
):
    row = employee_for(db, user, employee_id)
    if section not in PROFILE_CARD_SECTIONS:
        raise HTTPException(404, "Profile section not found")
    return {"employee_id": row.id, "section": section, "data": (row.profile or {}).get(f"profile_{section}", {})}


@router.put("/employees/{employee_id}/profile-sections/{section}")
def save_employee_profile_section(
    employee_id: str, section: str, data: dict, user=Depends(require_permission("employees.manage")), db=Depends(get_db)
):
    row = employee_for(db, user, employee_id)
    if section not in PROFILE_CARD_SECTIONS:
        raise HTTPException(404, "Profile section not found")
    if not isinstance(data, dict):
        raise HTTPException(422, "Profile section data must be an object")
    row.profile = {**(row.profile or {}), f"profile_{section}": data}
    audit(db, user.id, "employee.profile_section.saved", row.id, employee_id=employee_id, section=section)
    db.commit()
    return {"employee_id": row.id, "section": section, "data": data}


@router.delete("/employees/{employee_id}/profile-sections/{section}")
def delete_employee_profile_section(
    employee_id: str, section: str, user=Depends(require_permission("employees.manage")), db=Depends(get_db)
):
    row = employee_for(db, user, employee_id)
    if section not in PROFILE_CARD_SECTIONS:
        raise HTTPException(404, "Profile section not found")
    profile = dict(row.profile or {})
    profile.pop(f"profile_{section}", None)
    row.profile = profile
    audit(db, user.id, "employee.profile_section.deleted", row.id, employee_id=employee_id, section=section)
    db.commit()
    return {"employee_id": row.id, "section": section, "data": {}}


@router.put("/employees/{employee_id}/benefits")
def save_employee_benefits(
    employee_id: str,
    data: s.EmployeeBenefitsInput,
    user=Depends(require_permission("employees.manage")),
    db=Depends(get_db),
):
    row = employee_for(db, user, employee_id)
    benefits = data.model_dump()
    row.profile = merge_benefits(row.profile, benefits)
    audit(db, user.id, "employee.benefits.updated", row.id, employee_id=row.id)
    db.commit()
    return {"employee_id": row.id, "benefits": benefits}


@router.get("/employees/{employee_id}/insurance")
def employee_insurance(employee_id: str, user=Depends(require_permission("employees.read")), db=Depends(get_db)):
    row = employee_for(db, user, employee_id)
    benefits = benefits_from_profile(row.profile)
    return {
        "employee_id": row.id,
        "insurance": {**benefits, "final_status": (row.profile or {}).get("insurance_final_status", "DRAFT")},
    }


@router.post("/employees/{employee_id}/insurance/finalize")
def finalize_employee_insurance(
    employee_id: str, user=Depends(require_permission("employees.manage")), db=Depends(get_db)
):
    row = employee_for(db, user, employee_id)
    profile = dict(row.profile or {})
    benefits = benefits_from_profile(profile)
    if not benefits.get("insurance_provider") or not benefits.get("insurance_policy_number"):
        raise HTTPException(422, "Insurance provider and policy number are required before finalization")
    profile["insurance_final_status"] = "FINAL"
    row.profile = profile
    audit(db, user.id, "employee.insurance.finalized", row.id, employee_id=row.id)
    db.commit()
    return {"employee_id": row.id, "final_status": "FINAL"}


@router.get("/employees/{employee_id}/assets")
def employee_assets(employee_id: str, user=Depends(require_permission("employees.read")), db=Depends(get_db)):
    employee_for(db, user, employee_id)
    rows = db.scalars(
        select(m.EmployeeAsset)
        .where(m.EmployeeAsset.employee_id == employee_id, m.EmployeeAsset.organization_id == org_id(user))
        .order_by(m.EmployeeAsset.created_at.desc())
    ).all()
    return {
        "items": [
            {
                "id": x.id,
                "asset_code": x.asset_code,
                "asset_type": x.asset_type,
                "description": x.description,
                "issued_at": x.issued_at.isoformat(),
                "returned_at": x.returned_at.isoformat() if x.returned_at else None,
                "status": x.status,
            }
            for x in rows
        ]
    }


@router.get("/employees/{employee_id}/projects")
def employee_projects(employee_id: str, user=Depends(require_permission("employees.read")), db=Depends(get_db)):
    employee_for(db, user, employee_id)
    rows = db.scalars(
        select(m.EmployeeProject)
        .where(m.EmployeeProject.employee_id == employee_id, m.EmployeeProject.organization_id == org_id(user))
        .order_by(m.EmployeeProject.starts_at.desc())
    ).all()
    return {
        "items": [
            {
                "id": x.id,
                "project_code": x.project_code,
                "project_name": x.project_name,
                "role": x.role,
                "starts_at": x.starts_at.isoformat(),
                "ends_at": x.ends_at.isoformat() if x.ends_at else None,
                "status": x.status,
            }
            for x in rows
        ]
    }


@router.post("/employees/{employee_id}/projects", status_code=201)
def assign_employee_project(
    employee_id: str,
    data: s.EmployeeProjectInput,
    user=Depends(require_permission("employees.manage")),
    db=Depends(get_db),
):
    employee_for(db, user, employee_id)
    if data.employee_id != employee_id:
        raise HTTPException(422, "Employee id does not match project path")
    if data.ends_at and data.ends_at < data.starts_at:
        raise HTTPException(422, "Project end must be after project start")
    row = m.EmployeeProject(organization_id=org_id(user), **data.model_dump())
    db.add(row)
    audit(db, user.id, "employee.project.assigned", row.id, employee_id=employee_id, project_code=data.project_code)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "status": row.status, "project_code": row.project_code}


@router.delete("/employees/projects/{project_id}")
def remove_employee_project(project_id: str, user=Depends(require_permission("employees.manage")), db=Depends(get_db)):
    row = db.scalar(
        select(m.EmployeeProject).where(
            m.EmployeeProject.id == project_id, m.EmployeeProject.organization_id == org_id(user)
        )
    )
    if not row:
        raise HTTPException(404, "Employee project not found")
    row.status = "REMOVED"
    audit(db, user.id, "employee.project.removed", row.id, employee_id=row.employee_id)
    db.commit()
    return {"id": row.id, "status": row.status}


@router.post("/employees/{employee_id}/assets", status_code=201)
def issue_employee_asset(
    employee_id: str,
    data: s.EmployeeAssetInput,
    user=Depends(require_permission("employees.manage")),
    db=Depends(get_db),
):
    employee_for(db, user, employee_id)
    if data.employee_id != employee_id:
        raise HTTPException(422, "Employee id does not match asset path")
    if db.scalar(
        select(m.EmployeeAsset.id).where(
            m.EmployeeAsset.organization_id == org_id(user),
            m.EmployeeAsset.asset_code == data.asset_code,
            m.EmployeeAsset.status == "ISSUED",
        )
    ):
        raise HTTPException(409, "This asset is already issued; return it before issuing it again")
    row = m.EmployeeAsset(organization_id=org_id(user), **data.model_dump())
    db.add(row)
    audit(db, user.id, "employee.asset.issued", row.id, employee_id=employee_id, asset_code=data.asset_code)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "status": row.status, "asset_code": row.asset_code}


@router.post("/employees/assets/{asset_id}/return")
def return_employee_asset(asset_id: str, user=Depends(require_permission("employees.manage")), db=Depends(get_db)):
    row = db.scalar(
        select(m.EmployeeAsset).where(m.EmployeeAsset.id == asset_id, m.EmployeeAsset.organization_id == org_id(user))
    )
    if not row:
        raise HTTPException(404, "Employee asset not found")
    if row.status == "RETURNED":
        raise HTTPException(409, "Asset already returned")
    row.status, row.returned_at = "RETURNED", datetime.utcnow()
    audit(db, user.id, "employee.asset.returned", row.id, employee_id=row.employee_id)
    db.commit()
    return {"id": row.id, "status": row.status, "returned_at": row.returned_at.isoformat()}


@router.get("/it-declarations")
def it_declarations(user=Depends(require_permission("payroll.read")), db=Depends(get_db)):
    rows = db.scalars(
        select(m.ItDeclaration)
        .where(m.ItDeclaration.organization_id == org_id(user))
        .order_by(m.ItDeclaration.created_at.desc())
    ).all()
    return {
        "items": [
            {
                "id": row.id,
                "employee_id": row.employee_id,
                "financial_year": row.financial_year,
                "tax_regime": row.tax_regime,
                "components": row.components,
                "total_declared": row.total_declared,
                "status": row.status,
                "review_note": row.review_note,
            }
            for row in rows
        ]
    }


@router.get("/it-declarations/{employee_id}/form16")
def form16_summary(
    employee_id: str, financial_year: str, user=Depends(require_permission("payroll.read")), db=Depends(get_db)
):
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
        .where(
            m.PayrollEntry.employee_id == employee_id,
            m.PayrollRun.organization_id == org_id(user),
            m.PayrollRun.period_end >= start,
            m.PayrollRun.period_end < end,
            m.PayrollRun.status.in_(["APPROVED", "PAID"]),
        )
    ).all()
    declaration = db.scalar(
        select(m.ItDeclaration).where(
            m.ItDeclaration.organization_id == org_id(user),
            m.ItDeclaration.employee_id == employee_id,
            m.ItDeclaration.financial_year == financial_year,
            m.ItDeclaration.status.in_(["APPROVED", "RELEASED"]),
        )
    )
    gross = round(sum(entry.gross for entry, _ in entries), 2)
    deductions = round(sum(sum((entry.deductions or {}).values()) for entry, _ in entries), 2)
    net = round(sum(entry.net for entry, _ in entries), 2)
    return {
        "employee_id": employee_id,
        "financial_year": financial_year,
        "payroll_periods": len(entries),
        "gross_income": gross,
        "payroll_deductions": deductions,
        "net_income": net,
        "approved_declarations": declaration.components
        if declaration and declaration.status in {"APPROVED", "RELEASED"}
        else {},
        "approved_declaration_total": declaration.total_declared
        if declaration and declaration.status in {"APPROVED", "RELEASED"}
        else 0,
    }


@router.get("/it-declarations/{employee_id}/tax-tabs")
def employee_tax_tabs(
    employee_id: str, financial_year: str, user=Depends(require_permission("payroll.read")), db=Depends(get_db)
):
    employee_for(db, user, employee_id)
    row = db.scalar(
        select(m.ItDeclaration).where(
            m.ItDeclaration.organization_id == org_id(user),
            m.ItDeclaration.employee_id == employee_id,
            m.ItDeclaration.financial_year == financial_year,
        )
    )
    return {
        "employee_id": employee_id,
        "financial_year": financial_year,
        "tax_regime": row.tax_regime if row else "OLD",
        "components": row.components if row else {},
        "total_declared": row.total_declared if row else 0,
        "status": row.status if row else "NOT_STARTED",
    }


@router.put("/it-declarations/{employee_id}/tax-tabs")
def save_employee_tax_tabs(
    employee_id: str, data: dict, user=Depends(require_permission("payroll.manage")), db=Depends(get_db)
):
    employee_for(db, user, employee_id)
    financial_year = str(data.get("financial_year") or "")
    components = data.get("components") or {}
    if not financial_year or not isinstance(components, dict):
        raise HTTPException(422, "financial_year and components are required")
    row = db.scalar(
        select(m.ItDeclaration).where(
            m.ItDeclaration.organization_id == org_id(user),
            m.ItDeclaration.employee_id == employee_id,
            m.ItDeclaration.financial_year == financial_year,
        )
    )
    if not row:
        row = m.ItDeclaration(organization_id=org_id(user), employee_id=employee_id, financial_year=financial_year)
        db.add(row)
    row.tax_regime = str(data.get("tax_regime") or row.tax_regime or "OLD")
    row.components = components
    row.total_declared = round(sum(float(value) for value in components.values() if isinstance(value, (int, float))), 2)
    row.status = "DRAFT"
    audit(
        db, user.id, "payroll.it_declaration.tabs.saved", row.id, employee_id=employee_id, financial_year=financial_year
    )
    db.commit()
    db.refresh(row)
    return {
        "id": row.id,
        "employee_id": employee_id,
        "financial_year": financial_year,
        "components": row.components,
        "total_declared": row.total_declared,
        "status": row.status,
    }


@router.put("/it-declarations/{employee_id}/rent-override")
def save_employee_rent_override(
    employee_id: str, data: dict, user=Depends(require_permission("payroll.manage")), db=Depends(get_db)
):
    employee_for(db, user, employee_id)
    financial_year = str(data.get("financial_year") or "")
    try:
        rent_paid_monthly = float(data.get("rent_paid_monthly"))
    except (TypeError, ValueError):
        raise HTTPException(422, "rent_paid_monthly must be numeric") from None
    if not financial_year or rent_paid_monthly < 0:
        raise HTTPException(422, "financial_year and a non-negative rent value are required")
    row = db.scalar(
        select(m.ItDeclaration).where(
            m.ItDeclaration.organization_id == org_id(user),
            m.ItDeclaration.employee_id == employee_id,
            m.ItDeclaration.financial_year == financial_year,
        )
    )
    if not row:
        row = m.ItDeclaration(
            organization_id=org_id(user), employee_id=employee_id, financial_year=financial_year, components={}
        )
        db.add(row)
    row.components = {**(row.components or {}), "rent_paid_monthly": rent_paid_monthly}
    row.total_declared = round(
        sum(float(value) for value in row.components.values() if isinstance(value, (int, float))), 2
    )
    row.status = "DRAFT"
    audit(
        db,
        user.id,
        "payroll.it_declaration.rent_override.saved",
        row.id,
        employee_id=employee_id,
        financial_year=financial_year,
    )
    db.commit()
    return {
        "id": row.id,
        "employee_id": employee_id,
        "financial_year": financial_year,
        "rent_paid_monthly": rent_paid_monthly,
        "status": row.status,
    }


@router.post("/self-service/it-declarations", status_code=201)
def submit_it_declaration(data: s.ItDeclarationInput, user=Depends(current_user), db=Depends(get_db)):
    employee = db.scalar(
        select(m.Employee).where(m.Employee.user_id == user.id, m.Employee.organization_id == org_id(user))
    )
    if not employee:
        raise HTTPException(404, "Employee profile not found")
    row = db.scalar(
        select(m.ItDeclaration).where(
            m.ItDeclaration.organization_id == org_id(user),
            m.ItDeclaration.employee_id == employee.id,
            m.ItDeclaration.financial_year == data.financial_year,
        )
    )
    if row and row.status in {"SUBMITTED", "APPROVED"}:
        raise HTTPException(409, "A submitted declaration already exists for this financial year")
    row = row or m.ItDeclaration(
        organization_id=org_id(user), employee_id=employee.id, financial_year=data.financial_year
    )
    row.tax_regime, row.components = data.tax_regime, data.components
    row.total_declared, row.status, row.review_note = round(sum(data.components.values()), 2), "SUBMITTED", ""
    db.add(row)
    audit(
        db,
        user.id,
        "payroll.it_declaration.submitted",
        row.id,
        employee_id=employee.id,
        financial_year=data.financial_year,
    )
    db.commit()
    db.refresh(row)
    return {
        "id": row.id,
        "financial_year": row.financial_year,
        "total_declared": row.total_declared,
        "status": row.status,
    }


@router.get("/self-service/reimbursements")
def self_service_reimbursements(user=Depends(current_user), db=Depends(get_db)):
    employee = db.scalar(
        select(m.Employee).where(m.Employee.user_id == user.id, m.Employee.organization_id == org_id(user))
    )
    if not employee:
        raise HTTPException(404, "Employee profile not found")
    rows = db.scalars(
        select(m.PayrollAdjustment)
        .where(
            m.PayrollAdjustment.organization_id == org_id(user),
            m.PayrollAdjustment.employee_id == employee.id,
            m.PayrollAdjustment.adjustment_type == "REIMBURSEMENT",
        )
        .order_by(m.PayrollAdjustment.created_at.desc())
    ).all()
    return {
        "items": [
            {
                "id": row.id,
                "amount": row.amount,
                "period_year": row.period_year,
                "period_month": row.period_month,
                "status": row.status,
                "note": row.note,
            }
            for row in rows
        ]
    }


@router.post("/self-service/reimbursements", status_code=201)
def submit_self_service_reimbursement(
    data: s.SelfServiceReimbursementInput, user=Depends(current_user), db=Depends(get_db)
):
    employee = db.scalar(
        select(m.Employee).where(m.Employee.user_id == user.id, m.Employee.organization_id == org_id(user))
    )
    if not employee:
        raise HTTPException(404, "Employee profile not found")
    if employee.status not in {"ONBOARDING", "ACTIVE"}:
        raise HTTPException(409, "Reimbursements are unavailable for this employee status")
    row = m.PayrollAdjustment(
        organization_id=org_id(user),
        employee_id=employee.id,
        adjustment_type="REIMBURSEMENT",
        amount=data.amount,
        period_year=data.period_year,
        period_month=data.period_month,
        note=data.note,
        status="PENDING",
    )
    db.add(row)
    audit(db, user.id, "payroll.reimbursement.submitted", row.id, employee_id=employee.id, amount=data.amount)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "amount": row.amount, "status": row.status, "note": row.note}


@router.get("/self-service/it-declarations")
def self_service_it_declarations(user=Depends(current_user), db=Depends(get_db)):
    employee = db.scalar(
        select(m.Employee).where(m.Employee.user_id == user.id, m.Employee.organization_id == org_id(user))
    )
    if not employee:
        raise HTTPException(404, "Employee profile not found")
    rows = db.scalars(
        select(m.ItDeclaration)
        .where(m.ItDeclaration.organization_id == org_id(user), m.ItDeclaration.employee_id == employee.id)
        .order_by(m.ItDeclaration.financial_year.desc())
    ).all()
    return {
        "items": [
            {
                "id": row.id,
                "financial_year": row.financial_year,
                "tax_regime": row.tax_regime,
                "components": row.components,
                "total_declared": row.total_declared,
                "status": row.status,
                "review_note": row.review_note,
            }
            for row in rows
        ]
    }


@router.get("/self-service/it-declarations/{declaration_id}/download")
def download_self_service_it_declaration(declaration_id: str, user=Depends(current_user), db=Depends(get_db)):
    employee = db.scalar(
        select(m.Employee).where(m.Employee.user_id == user.id, m.Employee.organization_id == org_id(user))
    )
    declaration = db.scalar(
        select(m.ItDeclaration).where(
            m.ItDeclaration.id == declaration_id,
            m.ItDeclaration.organization_id == org_id(user),
            m.ItDeclaration.employee_id == (employee.id if employee else ""),
        )
    )
    if not declaration:
        raise HTTPException(404, "IT declaration not found")
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["FINANCIAL_YEAR", "TAX_REGIME", "COMPONENT", "AMOUNT", "STATUS"])
    for component, amount in (declaration.components or {}).items():
        writer.writerow([declaration.financial_year, declaration.tax_regime, component, amount, declaration.status])
    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="it-declaration-{declaration.financial_year}.csv"'},
    )


@router.post("/self-service/it-declarations/{declaration_id}/mail")
def request_it_declaration_mail(declaration_id: str, user=Depends(current_user), db=Depends(get_db)):
    employee = db.scalar(
        select(m.Employee).where(m.Employee.user_id == user.id, m.Employee.organization_id == org_id(user))
    )
    declaration = db.scalar(
        select(m.ItDeclaration).where(
            m.ItDeclaration.id == declaration_id,
            m.ItDeclaration.organization_id == org_id(user),
            m.ItDeclaration.employee_id == (employee.id if employee else ""),
        )
    )
    if not declaration:
        raise HTTPException(404, "IT declaration not found")
    notification = m.Notification(
        user_id=user.id,
        title="IT declaration export requested",
        body=f"Local export is ready for financial year {declaration.financial_year}.",
        category="payroll",
        href=f"/api/people/self-service/it-declarations/{declaration.id}/download",
    )
    db.add(notification)
    audit(
        db,
        user.id,
        "payroll.it_declaration.export_requested",
        declaration.id,
        financial_year=declaration.financial_year,
    )
    db.commit()
    return {
        "id": notification.id,
        "status": "QUEUED",
        "download_path": f"/api/people/self-service/it-declarations/{declaration.id}/download",
    }


@router.get("/self-service/hr-forms")
def self_service_hr_forms(user=Depends(current_user), db=Depends(get_db)):
    rows = db.scalars(
        select(m.FormDefinition)
        .where(m.FormDefinition.organization_id == org_id(user), m.FormDefinition.active.is_(True))
        .order_by(m.FormDefinition.name)
    ).all()
    return {
        "items": [
            {
                "id": row.id,
                "code": row.code,
                "name": row.name,
                "description": row.description,
                "fields": row.fields,
                "category": "POLICY" if "POLICY" in row.code.upper() else "FORM",
            }
            for row in rows
        ]
    }


@router.post("/it-declarations/{declaration_id}/decision")
def decide_it_declaration(
    declaration_id: str,
    data: s.ItDeclarationDecisionInput,
    user=Depends(require_permission("payroll.manage")),
    db=Depends(get_db),
):
    row = db.scalar(
        select(m.ItDeclaration).where(
            m.ItDeclaration.id == declaration_id, m.ItDeclaration.organization_id == org_id(user)
        )
    )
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


@router.post("/payroll/income-tax/it-release")
def release_income_tax_declarations(data: dict, user=Depends(require_permission("payroll.manage")), db=Depends(get_db)):
    """Release approved local IT declarations for payroll processing."""
    declaration_ids = data.get("declaration_ids") or ([data["declaration_id"]] if data.get("declaration_id") else [])
    if not declaration_ids:
        raise HTTPException(422, "declaration_ids is required")
    rows = db.scalars(
        select(m.ItDeclaration).where(
            m.ItDeclaration.organization_id == org_id(user), m.ItDeclaration.id.in_(declaration_ids)
        )
    ).all()
    if len(rows) != len(set(declaration_ids)):
        raise HTTPException(404, "One or more IT declarations were not found")
    if any(row.status != "APPROVED" for row in rows):
        raise HTTPException(409, "Only approved IT declarations can be released")
    note = str(data.get("note") or "Released for local payroll processing")
    for row in rows:
        row.status, row.review_note = "RELEASED", note
        audit(db, user.id, "payroll.it_declaration.released", row.id, financial_year=row.financial_year)
    db.commit()
    return {"released": [row.id for row in rows], "count": len(rows), "status": "RELEASED", "local_only": True}


@router.get("/it-declarations/{declaration_id}/proofs")
def list_it_proofs(declaration_id: str, user=Depends(require_permission("payroll.read")), db=Depends(get_db)):
    declaration = db.scalar(
        select(m.ItDeclaration).where(
            m.ItDeclaration.id == declaration_id, m.ItDeclaration.organization_id == org_id(user)
        )
    )
    if not declaration:
        raise HTTPException(404, "IT declaration not found")
    rows = db.scalars(
        select(m.ItProofDocument)
        .where(m.ItProofDocument.declaration_id == declaration_id)
        .order_by(m.ItProofDocument.created_at)
    ).all()
    return {
        "items": [
            {
                "id": x.id,
                "component": x.component,
                "file_name": x.file_name,
                "vouched_amount": x.vouched_amount,
                "status": x.status,
                "review_note": x.review_note,
            }
            for x in rows
        ]
    }


@router.get("/it-declarations/{declaration_id}/proofs/download")
def download_it_proofs(declaration_id: str, user=Depends(require_permission("payroll.read")), db=Depends(get_db)):
    declaration = db.scalar(
        select(m.ItDeclaration).where(
            m.ItDeclaration.id == declaration_id, m.ItDeclaration.organization_id == org_id(user)
        )
    )
    if not declaration:
        raise HTTPException(404, "IT declaration not found")
    rows = db.scalars(
        select(m.ItProofDocument)
        .where(m.ItProofDocument.declaration_id == declaration_id, m.ItProofDocument.organization_id == org_id(user))
        .order_by(m.ItProofDocument.created_at)
    ).all()
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as bundle:
        for index, row in enumerate(rows, start=1):
            try:
                content = base64.b64decode(row.content_base64, validate=True)
            except (ValueError, binascii.Error):
                continue
            file_name = row.file_name.replace("/", "_").replace("\\", "_") or f"proof-{index}.bin"
            bundle.writestr(f"{index:03d}-{file_name}", content)
    audit(db, user.id, "payroll.it_proof.bulk_downloaded", declaration_id, count=len(rows))
    db.commit()
    return Response(
        content=archive.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="it-proofs-{declaration.financial_year}.zip"'},
    )


@router.post("/self-service/it-declarations/proofs", status_code=201)
def submit_it_proof(data: s.ItProofDocumentInput, user=Depends(current_user), db=Depends(get_db)):
    employee = db.scalar(
        select(m.Employee).where(m.Employee.user_id == user.id, m.Employee.organization_id == org_id(user))
    )
    declaration = db.scalar(
        select(m.ItDeclaration).where(
            m.ItDeclaration.id == data.declaration_id,
            m.ItDeclaration.organization_id == org_id(user),
            m.ItDeclaration.employee_id == employee.id if employee else "",
        )
    )
    if not employee or not declaration:
        raise HTTPException(404, "IT declaration not found")
    if declaration.status not in {"SUBMITTED", "APPROVED"}:
        raise HTTPException(409, "Submit the IT declaration before uploading proof")
    try:
        proof_content = base64.b64decode(data.content_base64, validate=True)
    except (ValueError, binascii.Error):
        raise HTTPException(422, "content_base64 must contain valid base64") from None
    if scan_error := scan_upload(proof_content, data.file_name):
        raise HTTPException(422, f"Proof rejected by the security scanner: {scan_error}")
    proof_values = data.model_dump(exclude={"declaration_id"})
    row = m.ItProofDocument(
        organization_id=org_id(user), declaration_id=declaration.id, employee_id=employee.id, **proof_values
    )
    db.add(row)
    audit(db, user.id, "payroll.it_proof.submitted", row.id, declaration_id=declaration.id)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "status": row.status}


@router.post("/it-declarations/proofs/{proof_id}/decision")
def decide_it_proof(
    proof_id: str, data: s.ItProofDecisionInput, user=Depends(require_permission("payroll.manage")), db=Depends(get_db)
):
    row = db.scalar(
        select(m.ItProofDocument).where(
            m.ItProofDocument.id == proof_id, m.ItProofDocument.organization_id == org_id(user)
        )
    )
    if not row:
        raise HTTPException(404, "IT proof document not found")
    if row.status not in {"SUBMITTED", "PENDING"}:
        raise HTTPException(409, "IT proof document was already reviewed")
    if data.decision == "REJECTED" and not data.note.strip():
        raise HTTPException(422, "A rejection note is required")
    row.status, row.review_note = data.decision, data.note
    if data.vouched_amount is not None:
        row.vouched_amount = data.vouched_amount
    audit(db, user.id, "payroll.it_proof.reviewed", row.id, decision=data.decision)
    db.commit()
    return {"id": row.id, "status": row.status, "vouched_amount": row.vouched_amount, "review_note": row.review_note}


@router.get("/employees/{employee_id}/transfers")
def employee_transfers(employee_id: str, user=Depends(require_permission("employees.read")), db=Depends(get_db)):
    row = employee_for(db, user, employee_id)
    return {"items": (row.profile or {}).get("career_transactions", [])}


@router.post("/employees/{employee_id}/transfers", status_code=201)
def transfer_employee(
    employee_id: str,
    data: s.EmployeeTransferInput,
    user=Depends(require_permission("employees.manage")),
    db=Depends(get_db),
):
    row = employee_for(db, user, employee_id)
    if data.effective_at.tzinfo is None:
        raise HTTPException(422, "Transfer effective date must include a timezone")
    if data.unit_id and not db.scalar(
        select(m.OrganizationUnit.id).where(
            m.OrganizationUnit.id == data.unit_id, m.OrganizationUnit.organization_id == org_id(user)
        )
    ):
        raise HTTPException(404, "Target unit not found")
    if data.position_id and not db.scalar(
        select(m.Position.id).where(m.Position.id == data.position_id, m.Position.organization_id == org_id(user))
    ):
        raise HTTPException(404, "Target position not found")
    transaction = {
        "transaction_id": str(uuid4()),
        "effective_at": data.effective_at.isoformat(),
        "from_unit_id": row.unit_id,
        "from_position_id": row.position_id,
        "to_unit_id": data.unit_id,
        "to_position_id": data.position_id,
        "reason": data.reason,
        "recorded_by": user.id,
    }
    transactions = list((row.profile or {}).get("career_transactions", []))
    transactions.append(transaction)
    row.unit_id, row.position_id = data.unit_id, data.position_id
    row.profile = {**(row.profile or {}), "career_transactions": transactions}
    audit(
        db, user.id, "employee.transfer.created", row.id, effective_at=data.effective_at.isoformat(), reason=data.reason
    )
    db.commit()
    return {"employee_id": row.id, "unit_id": row.unit_id, "position_id": row.position_id, "transaction": transaction}


@router.put("/employees/{employee_id}/transfers/{transaction_id}")
def update_employee_transfer(
    employee_id: str,
    transaction_id: str,
    data: s.EmployeeTransferInput,
    user=Depends(require_permission("employees.manage")),
    db=Depends(get_db),
):
    row = employee_for(db, user, employee_id)
    if data.effective_at.tzinfo is None:
        raise HTTPException(422, "Transfer effective date must include a timezone")
    if data.unit_id and not db.scalar(
        select(m.OrganizationUnit.id).where(
            m.OrganizationUnit.id == data.unit_id,
            m.OrganizationUnit.organization_id == org_id(user),
        )
    ):
        raise HTTPException(404, "Target unit not found")
    if data.position_id and not db.scalar(
        select(m.Position.id).where(
            m.Position.id == data.position_id,
            m.Position.organization_id == org_id(user),
        )
    ):
        raise HTTPException(404, "Target position not found")
    transactions = list((row.profile or {}).get("career_transactions", []))
    transaction = next((item for item in transactions if item.get("transaction_id") == transaction_id), None)
    if not transaction:
        raise HTTPException(404, "Career transaction not found")
    transaction.update(
        {
            "effective_at": data.effective_at.isoformat(),
            "to_unit_id": data.unit_id,
            "to_position_id": data.position_id,
            "reason": data.reason,
            "updated_by": user.id,
        }
    )
    row.profile = {**(row.profile or {}), "career_transactions": transactions}
    audit(db, user.id, "employee.transfer.updated", row.id, transaction_id=transaction_id)
    db.commit()
    return {"employee_id": row.id, "transaction": transaction}


@router.delete("/employees/{employee_id}/transfers/{transaction_id}")
def delete_employee_transfer(
    employee_id: str, transaction_id: str, user=Depends(require_permission("employees.manage")), db=Depends(get_db)
):
    row = employee_for(db, user, employee_id)
    transactions = list((row.profile or {}).get("career_transactions", []))
    remaining = [item for item in transactions if item.get("transaction_id") != transaction_id]
    if len(remaining) == len(transactions):
        raise HTTPException(404, "Career transaction not found")
    row.profile = {**(row.profile or {}), "career_transactions": remaining}
    audit(db, user.id, "employee.transfer.deleted", row.id, transaction_id=transaction_id)
    db.commit()
    return {"employee_id": row.id, "transaction_id": transaction_id, "status": "DELETED"}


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
    if "manager_id" in values:
        validate_reporting_line(db, org_id(user), row.id, values["manager_id"])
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
    case = db.scalar(select(m.OnboardingCase).where(m.OnboardingCase.employee_id == row.id))
    if case:
        if case.status != "APPROVED" or not onboarding_review_complete(case):
            raise HTTPException(409, "Candidate onboarding requires explicit HR approval for every checklist item")
    row.status = "ACTIVE"
    row.profile = {**(row.profile or {}), "onboarding_checklist": data.checklist, "onboarding_note": data.note}
    candidate = db.get(m.User, row.user_id)
    if candidate:
        candidate.employee_status = "ACTIVE"
        if candidate.candidate_status != "EMPLOYEE":
            record_candidate_status(
                db,
                candidate,
                "EMPLOYEE",
                actor_id=user.id,
                note="HR approved onboarding and activated the employee record.",
                application_id=row.source_application_id,
                offer_id=row.source_offer_id,
                validate=False,
            )
    if case:
        case.status = "COMPLETED"
        case.completed_at = m.utcnow()
        case.reviewed_at = m.utcnow()
        case.reviewed_by = user.id
        record_employee_relationships(db, row, user)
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


@router.get("/employees/{employee_id}/confirmation/letters")
def confirmation_letters(employee_id: str, user=Depends(require_permission("employees.read")), db=Depends(get_db)):
    row = employee_for(db, user, employee_id)
    return {
        "employee_id": row.id,
        "items": [
            {"letter_type": key, **value}
            for key, value in ((row.profile or {}).get("confirmation_letters", {})).items()
        ],
    }


@router.get("/confirmation/report")
def confirmation_report(user=Depends(require_permission("reports.read")), db=Depends(get_db)):
    rows = db.scalars(
        select(m.Employee).where(
            m.Employee.organization_id == org_id(user),
            employee_scope_predicate(db, user),
        )
    ).all()
    decisions = {"CONFIRM": 0, "EXTEND": 0, "DO_NOT_CONFIRM": 0, "PENDING": 0}
    released = 0
    for row in rows:
        decision = (row.profile or {}).get("confirmation_decision")
        decisions[decision if decision in decisions else "PENDING"] += 1
        released += len((row.profile or {}).get("confirmation_letters", {}))
    return {"total_employees": len(rows), "decisions": decisions, "letters_released": released}


@router.post("/employees/{employee_id}/confirmation/letters/release")
def release_confirmation_letter(
    employee_id: str,
    data: s.ConfirmationLetterInput,
    user=Depends(require_permission("employees.manage")),
    db=Depends(get_db),
):
    row = employee_for(db, user, employee_id)
    if (row.profile or {}).get("confirmation_decision") != "CONFIRM":
        raise HTTPException(409, "An approved confirmation decision is required before releasing a letter")
    letters = dict((row.profile or {}).get("confirmation_letters", {}))
    if data.letter_type in letters:
        raise HTTPException(409, "This confirmation letter has already been released")
    letters[data.letter_type] = {"released_at": m.utcnow().isoformat(), "released_by": user.id, "note": data.note}
    row.profile = {**(row.profile or {}), "confirmation_letters": letters}
    audit(db, user.id, "employee.confirmation_letter.released", row.id, letter_type=data.letter_type)
    db.commit()
    return {"employee_id": row.id, "letter_type": data.letter_type, **letters[data.letter_type]}


@router.post("/self-service/confirmation/letters/{letter_type}/sign")
def sign_confirmation_letter(letter_type: str, user=Depends(current_user), db=Depends(get_db)):
    if letter_type not in {"CONFIRMATION", "FINAL_CONFIRMATION"}:
        raise HTTPException(422, "Invalid confirmation letter type")
    row = db.scalar(select(m.Employee).where(m.Employee.user_id == user.id, m.Employee.organization_id == org_id(user)))
    if not row:
        raise HTTPException(404, "Employee profile not found")
    letters = dict((row.profile or {}).get("confirmation_letters", {}))
    letter = letters.get(letter_type)
    if not letter:
        raise HTTPException(404, "Confirmation letter has not been released")
    if letter.get("signed_at"):
        raise HTTPException(409, "Confirmation letter is already acknowledged")
    letters[letter_type] = {**letter, "signed_at": m.utcnow().isoformat(), "signed_by": user.id}
    row.profile = {**(row.profile or {}), "confirmation_letters": letters}
    audit(db, user.id, "employee.confirmation_letter.signed", row.id, letter_type=letter_type)
    db.commit()
    return {"employee_id": row.id, "letter_type": letter_type, **letters[letter_type]}


@router.get("/self-service/confirmation/letters")
def self_service_confirmation_letters(user=Depends(current_user), db=Depends(get_db)):
    row = db.scalar(select(m.Employee).where(m.Employee.user_id == user.id, m.Employee.organization_id == org_id(user)))
    if not row:
        raise HTTPException(404, "Employee profile not found")
    letters = (row.profile or {}).get("confirmation_letters", {})
    return {"employee_id": row.id, "items": [{"letter_type": key, **value} for key, value in letters.items()]}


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


@router.get("/employees/{employee_id}/salary-data")
def employee_salary_data(
    employee_id: str,
    effective_date: datetime | None = None,
    user=Depends(require_permission("payroll.read")),
    db=Depends(get_db),
):
    row = employee_for(db, user, employee_id)
    query = select(m.SalaryStructure).where(
        m.SalaryStructure.employee_id == row.id, m.SalaryStructure.organization_id == org_id(user)
    )
    if effective_date is not None:
        query = query.where(
            m.SalaryStructure.effective_from <= effective_date,
            (m.SalaryStructure.effective_to.is_(None) | (m.SalaryStructure.effective_to >= effective_date)),
        )
    salaries = db.scalars(query.order_by(m.SalaryStructure.effective_from.desc())).all()
    return {
        "employee_id": row.id,
        "items": [
            {
                "id": item.id,
                "currency": item.currency,
                "components": item.components or {},
                "effective_from": item.effective_from.isoformat(),
                "effective_to": item.effective_to.isoformat() if item.effective_to else None,
                "status": item.status,
            }
            for item in salaries
        ],
        "local_only": True,
    }


@router.get("/employees/{employee_id}/salary-data/current")
def employee_current_salary_data(
    employee_id: str, user=Depends(require_permission("payroll.read")), db=Depends(get_db)
):
    result = employee_salary_data(employee_id, None, user, db)
    result["current"] = next(
        (item for item in result["items"] if item["status"] == "ACTIVE"),
        result["items"][0] if result["items"] else None,
    )
    return result


@router.get("/employees/{employee_id}/ctc")
def employee_ctc(employee_id: str, user=Depends(require_permission("payroll.read")), db=Depends(get_db)):
    """Return the organization-scoped current CTC view used by the legacy employee card."""
    row = employee_for(db, user, employee_id)
    salary = db.scalar(
        select(m.SalaryStructure)
        .where(
            m.SalaryStructure.employee_id == row.id,
            m.SalaryStructure.organization_id == org_id(user),
            m.SalaryStructure.status == "ACTIVE",
        )
        .order_by(m.SalaryStructure.effective_from.desc())
    )
    components = dict(salary.components or {}) if salary else {}
    earnings = {key: value for key, value in components.items() if not key.startswith("deduction_")}
    deductions = {key: value for key, value in components.items() if key.startswith("deduction_")}
    monthly_gross = round(sum(float(value) for value in earnings.values()), 2)
    monthly_deductions = round(sum(float(value) for value in deductions.values()), 2)
    return {
        "employee_id": row.id,
        "employee_number": row.employee_number,
        "currency": salary.currency if salary else "INR",
        "effective_from": salary.effective_from.isoformat() if salary else None,
        "components": components,
        "monthly_gross": monthly_gross,
        "monthly_deductions": monthly_deductions,
        "monthly_net": round(monthly_gross - monthly_deductions, 2),
        "annual_ctc": round(monthly_gross * 12, 2),
    }


@router.post("/employees/{employee_id}/salary/{salary_id}/release")
def release_salary(
    employee_id: str, salary_id: str, user=Depends(require_permission("payroll.manage")), db=Depends(get_db)
):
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
def payroll_advances(
    employee_id: str | None = None, user=Depends(require_permission("payroll.read")), db=Depends(get_db)
):
    query = select(m.PayrollAdvance).where(m.PayrollAdvance.organization_id == org_id(user))
    if employee_id:
        query = query.where(m.PayrollAdvance.employee_id == employee_id)
    rows = db.scalars(query.order_by(m.PayrollAdvance.created_at.desc())).all()
    return {
        "items": [
            {
                "id": row.id,
                "employee_id": row.employee_id,
                "amount": row.amount,
                "installments": row.installments,
                "outstanding": row.outstanding,
                "status": row.status,
                "note": row.note,
            }
            for row in rows
        ]
    }


@router.get("/payroll/loans")
def payroll_loans(employee_id: str | None = None, user=Depends(require_permission("payroll.read")), db=Depends(get_db)):
    query = select(m.PayrollLoan).where(m.PayrollLoan.organization_id == org_id(user))
    if employee_id:
        query = query.where(m.PayrollLoan.employee_id == employee_id)
    rows = db.scalars(query.order_by(m.PayrollLoan.created_at.desc())).all()
    return {
        "items": [
            {
                "id": x.id,
                "employee_id": x.employee_id,
                "principal": x.principal,
                "installments": x.installments,
                "interest_rate": x.interest_rate,
                "outstanding": x.outstanding,
                "status": x.status,
                "note": x.note,
            }
            for x in rows
        ]
    }


@router.get("/payroll/services")
def payroll_service_enablements(
    employee_id: str | None = None, user=Depends(require_permission("payroll.read")), db=Depends(get_db)
):
    query = select(m.Employee).where(
        m.Employee.organization_id == org_id(user),
        employee_scope_predicate(db, user),
    )
    if employee_id:
        query = query.where(m.Employee.id == employee_id)
    rows = db.scalars(query.order_by(m.Employee.employee_number)).all()
    return {
        "items": [
            {
                "employee_id": row.id,
                "employee_number": row.employee_number,
                "fbp_enabled": bool((row.profile or {}).get("payroll_services", {}).get("fbp_enabled", False)),
                "investment_enabled": bool(
                    (row.profile or {}).get("payroll_services", {}).get("investment_enabled", True)
                ),
                "tax_regime": (row.profile or {}).get("payroll_services", {}).get("tax_regime", "OLD"),
            }
            for row in rows
        ]
    }


@router.patch("/payroll/services/enable/{service}/{employee_id}")
def update_payroll_service(
    service: str,
    employee_id: str,
    data: s.PayrollServiceEnablementInput,
    user=Depends(require_permission("payroll.manage")),
    db=Depends(get_db),
):
    if data.employee_id != employee_id or service not in {"fbp", "investment"}:
        raise HTTPException(422, "Invalid payroll service request")
    employee = employee_for(db, user, employee_id)
    services = {**(employee.profile or {}).get("payroll_services", {}), f"{service}_enabled": data.enabled}
    employee.profile = {**(employee.profile or {}), "payroll_services": services}
    audit(db, user.id, f"payroll.service.{service}", employee.id, employee_id=employee.id, enabled=data.enabled)
    db.commit()
    return {"employee_id": employee.id, "service": service, "enabled": data.enabled}


@router.patch("/payroll/services/tax-regime/{employee_id}")
def update_payroll_tax_regime(
    employee_id: str, data: s.ItDeclarationInput, user=Depends(require_permission("payroll.manage")), db=Depends(get_db)
):
    employee = employee_for(db, user, employee_id)
    services = {**(employee.profile or {}).get("payroll_services", {}), "tax_regime": data.tax_regime}
    employee.profile = {**(employee.profile or {}), "payroll_services": services}
    audit(db, user.id, "payroll.service.tax_regime", employee.id, employee_id=employee.id, tax_regime=data.tax_regime)
    db.commit()
    return {"employee_id": employee.id, "tax_regime": data.tax_regime}


@router.post("/payroll/loans", status_code=201)
def create_payroll_loan(
    data: s.PayrollLoanInput, user=Depends(require_permission("payroll.manage")), db=Depends(get_db)
):
    employee = employee_for(db, user, data.employee_id)
    loan = m.PayrollLoan(
        organization_id=org_id(user),
        employee_id=employee.id,
        principal=data.principal,
        installments=data.installments,
        interest_rate=data.interest_rate,
        outstanding=data.principal,
        note=data.note,
    )
    db.add(loan)
    audit(db, user.id, "payroll.loan.created", loan.id, employee_id=employee.id, principal=data.principal)
    db.commit()
    db.refresh(loan)
    return {
        "id": loan.id,
        "employee_id": loan.employee_id,
        "principal": loan.principal,
        "outstanding": loan.outstanding,
        "status": loan.status,
    }


@router.post("/payroll/loans/{loan_id}/decision")
def decide_payroll_loan(
    loan_id: str, data: s.StatusDecisionInput, user=Depends(require_permission("payroll.manage")), db=Depends(get_db)
):
    loan = db.scalar(
        select(m.PayrollLoan).where(m.PayrollLoan.id == loan_id, m.PayrollLoan.organization_id == org_id(user))
    )
    if not loan:
        raise HTTPException(404, "Payroll loan not found")
    if loan.status != "PENDING":
        raise HTTPException(409, "Only pending loans can be decided")
    if data.decision not in {"APPROVED", "REJECTED"}:
        raise HTTPException(422, "Decision must be APPROVED or REJECTED")
    loan.status = data.decision
    audit(db, user.id, f"payroll.loan.{data.decision.lower()}", loan.id, employee_id=loan.employee_id, note=data.note)
    db.commit()
    return {"id": loan.id, "status": loan.status}


@router.get("/payroll/adjustments")
def payroll_adjustments(
    employee_id: str | None = None, user=Depends(require_permission("payroll.read")), db=Depends(get_db)
):
    query = select(m.PayrollAdjustment).where(m.PayrollAdjustment.organization_id == org_id(user))
    if employee_id:
        query = query.where(m.PayrollAdjustment.employee_id == employee_id)
    rows = db.scalars(
        query.order_by(m.PayrollAdjustment.period_year.desc(), m.PayrollAdjustment.period_month.desc())
    ).all()
    return {
        "items": [
            {
                "id": row.id,
                "employee_id": row.employee_id,
                "adjustment_type": row.adjustment_type,
                "amount": row.amount,
                "period_year": row.period_year,
                "period_month": row.period_month,
                "status": row.status,
                "note": row.note,
            }
            for row in rows
        ]
    }


@router.put("/payroll/advances/{advance_id}")
def update_payroll_advance(
    advance_id: str, data: s.PayrollAdvanceInput, user=Depends(require_permission("payroll.manage")), db=Depends(get_db)
):
    advance = db.scalar(
        select(m.PayrollAdvance).where(
            m.PayrollAdvance.id == advance_id, m.PayrollAdvance.organization_id == org_id(user)
        )
    )
    employee_for(db, user, data.employee_id)
    if not advance:
        raise HTTPException(404, "Payroll advance not found")
    if advance.status != "ACTIVE" or advance.outstanding != advance.amount:
        raise HTTPException(409, "Only an unreleased payroll advance can be edited")
    advance.employee_id, advance.amount, advance.installments, advance.outstanding, advance.note = (
        data.employee_id,
        data.amount,
        data.installments,
        data.amount,
        data.note,
    )
    audit(db, user.id, "payroll.advance.updated", advance.id, employee_id=advance.employee_id, amount=advance.amount)
    db.commit()
    return {
        "id": advance.id,
        "employee_id": advance.employee_id,
        "amount": advance.amount,
        "installments": advance.installments,
        "outstanding": advance.outstanding,
        "status": advance.status,
    }


@router.delete("/payroll/advances/{advance_id}")
def delete_payroll_advance(advance_id: str, user=Depends(require_permission("payroll.manage")), db=Depends(get_db)):
    advance = db.scalar(
        select(m.PayrollAdvance).where(
            m.PayrollAdvance.id == advance_id, m.PayrollAdvance.organization_id == org_id(user)
        )
    )
    if not advance:
        raise HTTPException(404, "Payroll advance not found")
    if advance.status != "ACTIVE" or advance.outstanding != advance.amount:
        raise HTTPException(409, "Only an unreleased payroll advance can be deleted")
    db.delete(advance)
    audit(db, user.id, "payroll.advance.deleted", advance_id, employee_id=advance.employee_id)
    db.commit()
    return {"id": advance_id, "status": "DELETED"}


@router.post("/payroll/adjustments", status_code=201)
def create_payroll_adjustment(
    data: s.PayrollAdjustmentInput, user=Depends(require_permission("payroll.manage")), db=Depends(get_db)
):
    employee = employee_for(db, user, data.employee_id)
    adjustment = m.PayrollAdjustment(organization_id=org_id(user), **data.model_dump())
    db.add(adjustment)
    audit(
        db,
        user.id,
        "payroll.adjustment.created",
        adjustment.id,
        employee_id=employee.id,
        adjustment_type=data.adjustment_type,
        amount=data.amount,
    )
    db.commit()
    db.refresh(adjustment)
    return {
        "id": adjustment.id,
        "employee_id": adjustment.employee_id,
        "adjustment_type": adjustment.adjustment_type,
        "amount": adjustment.amount,
        "status": adjustment.status,
    }


@router.post("/payroll/adjustments/{adjustment_id}/approve")
def approve_payroll_adjustment(
    adjustment_id: str, user=Depends(require_permission("payroll.manage")), db=Depends(get_db)
):
    adjustment = db.scalar(
        select(m.PayrollAdjustment).where(
            m.PayrollAdjustment.id == adjustment_id, m.PayrollAdjustment.organization_id == org_id(user)
        )
    )
    if not adjustment:
        raise HTTPException(404, "Payroll adjustment not found")
    if adjustment.status != "PENDING":
        raise HTTPException(409, "Only pending payroll adjustments can be approved")
    adjustment.status = "APPROVED"
    audit(db, user.id, "payroll.adjustment.approved", adjustment.id, employee_id=adjustment.employee_id)
    db.commit()
    return {"id": adjustment.id, "status": adjustment.status}


@router.put("/payroll/adjustments/{adjustment_id}")
def update_payroll_adjustment(
    adjustment_id: str,
    data: s.PayrollAdjustmentInput,
    user=Depends(require_permission("payroll.manage")),
    db=Depends(get_db),
):
    adjustment = db.scalar(
        select(m.PayrollAdjustment).where(
            m.PayrollAdjustment.id == adjustment_id, m.PayrollAdjustment.organization_id == org_id(user)
        )
    )
    employee_for(db, user, data.employee_id)
    if not adjustment:
        raise HTTPException(404, "Payroll adjustment not found")
    if adjustment.status != "PENDING":
        raise HTTPException(409, "Only pending payroll adjustments can be edited")
    for key, value in data.model_dump().items():
        setattr(adjustment, key, value)
    audit(
        db,
        user.id,
        "payroll.adjustment.updated",
        adjustment.id,
        employee_id=adjustment.employee_id,
        adjustment_type=adjustment.adjustment_type,
    )
    db.commit()
    return {
        "id": adjustment.id,
        "employee_id": adjustment.employee_id,
        "adjustment_type": adjustment.adjustment_type,
        "amount": adjustment.amount,
        "status": adjustment.status,
    }


@router.delete("/payroll/adjustments/{adjustment_id}")
def delete_payroll_adjustment(
    adjustment_id: str, user=Depends(require_permission("payroll.manage")), db=Depends(get_db)
):
    adjustment = db.scalar(
        select(m.PayrollAdjustment).where(
            m.PayrollAdjustment.id == adjustment_id, m.PayrollAdjustment.organization_id == org_id(user)
        )
    )
    if not adjustment:
        raise HTTPException(404, "Payroll adjustment not found")
    if adjustment.status != "PENDING":
        raise HTTPException(409, "Only pending payroll adjustments can be deleted")
    db.delete(adjustment)
    audit(db, user.id, "payroll.adjustment.deleted", adjustment_id, employee_id=adjustment.employee_id)
    db.commit()
    return {"id": adjustment_id, "status": "DELETED"}


@router.get("/payroll/flexi/components")
def payroll_flexi_components(user=Depends(require_permission("payroll.read")), db=Depends(get_db)):
    """Return the local component catalogue used by flexi allocations."""
    rows = db.scalars(select(m.SalaryStructure).where(m.SalaryStructure.organization_id == org_id(user))).all()
    names = {str(name).upper() for row in rows for name in (row.components or {}).keys()}
    names.update({"MEAL", "TRAVEL", "TELEPHONE", "WELLNESS"})
    return {"items": [{"code": name, "name": name.replace("_", " ").title()} for name in sorted(names)]}


@router.get("/payroll/flexi/allocations")
def payroll_flexi_allocations(
    employee_id: str | None = None, user=Depends(require_permission("payroll.read")), db=Depends(get_db)
):
    query = select(m.PayrollAdjustment).where(
        m.PayrollAdjustment.organization_id == org_id(user),
        m.PayrollAdjustment.adjustment_type == "FLEXI_ALLOCATION",
    )
    if employee_id:
        query = query.where(m.PayrollAdjustment.employee_id == employee_id)
    rows = db.scalars(
        query.order_by(m.PayrollAdjustment.period_year.desc(), m.PayrollAdjustment.period_month.desc())
    ).all()
    return {
        "items": [
            {
                "id": row.id,
                "employee_id": row.employee_id,
                "component": row.note.split(" | ", 1)[0].removeprefix("component="),
                "amount": row.amount,
                "period_year": row.period_year,
                "period_month": row.period_month,
                "status": row.status,
                "note": row.note,
            }
            for row in rows
        ]
    }


@router.post("/payroll/flexi/allocations", status_code=201)
def create_payroll_flexi_allocation(
    data: s.FlexiAllocationInput, user=Depends(require_permission("payroll.manage")), db=Depends(get_db)
):
    employee = employee_for(db, user, data.employee_id)
    allocation = m.PayrollAdjustment(
        organization_id=org_id(user),
        employee_id=employee.id,
        adjustment_type="FLEXI_ALLOCATION",
        amount=data.amount,
        period_year=data.period_year,
        period_month=data.period_month,
        note=f"component={data.component} | {data.note}".strip(" |"),
    )
    db.add(allocation)
    audit(
        db,
        user.id,
        "payroll.flexi.created",
        allocation.id,
        employee_id=employee.id,
        component=data.component,
        amount=data.amount,
    )
    db.commit()
    db.refresh(allocation)
    return {
        "id": allocation.id,
        "employee_id": allocation.employee_id,
        "component": data.component,
        "amount": allocation.amount,
        "status": allocation.status,
    }


@router.post("/payroll/flexi/allocations/{allocation_id}/decision")
def decide_payroll_flexi_allocation(
    allocation_id: str,
    data: s.StatusDecisionInput,
    user=Depends(require_permission("payroll.manage")),
    db=Depends(get_db),
):
    allocation = db.scalar(
        select(m.PayrollAdjustment).where(
            m.PayrollAdjustment.id == allocation_id,
            m.PayrollAdjustment.organization_id == org_id(user),
            m.PayrollAdjustment.adjustment_type == "FLEXI_ALLOCATION",
        )
    )
    if not allocation:
        raise HTTPException(404, "Flexi allocation not found")
    if allocation.status != "PENDING":
        raise HTTPException(409, "Only pending flexi allocations can be decided")
    if data.decision not in {"APPROVED", "REJECTED"}:
        raise HTTPException(422, "Decision must be APPROVED or REJECTED")
    allocation.status = data.decision
    audit(
        db,
        user.id,
        f"payroll.flexi.{data.decision.lower()}",
        allocation.id,
        employee_id=allocation.employee_id,
        note=data.note,
    )
    db.commit()
    return {"id": allocation.id, "status": allocation.status}


@router.post("/payroll/advances", status_code=201)
def create_payroll_advance(
    data: s.PayrollAdvanceInput, user=Depends(require_permission("payroll.manage")), db=Depends(get_db)
):
    employee = employee_for(db, user, data.employee_id)
    advance = m.PayrollAdvance(
        organization_id=org_id(user),
        employee_id=employee.id,
        amount=data.amount,
        installments=data.installments,
        outstanding=data.amount,
        note=data.note,
    )
    db.add(advance)
    audit(db, user.id, "payroll.advance.created", advance.id, employee_id=employee.id, amount=data.amount)
    db.commit()
    db.refresh(advance)
    return {
        "id": advance.id,
        "employee_id": advance.employee_id,
        "amount": advance.amount,
        "outstanding": advance.outstanding,
        "status": advance.status,
    }


@router.post("/payroll/advances/{advance_id}/release")
def release_payroll_advance(advance_id: str, user=Depends(require_permission("payroll.manage")), db=Depends(get_db)):
    advance = db.scalar(
        select(m.PayrollAdvance).where(
            m.PayrollAdvance.id == advance_id, m.PayrollAdvance.organization_id == org_id(user)
        )
    )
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
        "items": [
            {
                "id": x.id,
                "name": x.name,
                "leave_type": x.leave_type,
                "annual_days": x.annual_days,
                "requires_approval": x.requires_approval,
                "grant_frequency": x.grant_frequency,
                "carry_forward_days": x.carry_forward_days,
                "weekend_rule": x.weekend_rule,
                "prorate_enabled": x.prorate_enabled,
                "year_end_action": x.year_end_action,
            }
            for x in rows
        ]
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
    leave_year_start = datetime(data.start_date.year, 1, 1)
    leave_year_end = datetime(data.start_date.year + 1, 1, 1)
    used_days = (
        db.scalar(
            select(func.coalesce(func.sum(m.LeaveRequest.days), 0)).where(
                m.LeaveRequest.employee_id == row.id,
                m.LeaveRequest.policy_id == policy.id,
                m.LeaveRequest.status.in_(["PENDING", "APPROVED"]),
                m.LeaveRequest.start_date >= leave_year_start,
                m.LeaveRequest.start_date < leave_year_end,
            )
        )
        or 0
    )
    grant_days = granted_leave_days(db, org_id(user), row.id, policy.id, data.start_date.year)
    allowance = policy.annual_days
    if policy.prorate_enabled and row.joined_at:
        joined = row.joined_at.date()
        if joined.year == data.start_date.year:
            months_remaining = 12 - joined.month + 1
            allowance = round(policy.annual_days * months_remaining / 12, 2)
    allowance += grant_days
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
    if policy.requires_approval:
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
    else:
        leave.status = "APPROVED"
        leave.decision_note = "Automatically approved by leave policy"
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


@router.get("/leave/employees/{employee_id}/history")
def employee_leave_history(employee_id: str, user=Depends(require_permission("leave.read")), db=Depends(get_db)):
    employee_for(db, user, employee_id)
    rows = db.scalars(
        select(m.LeaveRequest)
        .where(m.LeaveRequest.employee_id == employee_id)
        .order_by(m.LeaveRequest.start_date.desc())
    ).all()
    return {
        "employee_id": employee_id,
        "items": [
            {
                "id": row.id,
                "policy_id": row.policy_id,
                "status": row.status,
                "days": row.days,
                "start_date": row.start_date.isoformat(),
                "end_date": row.end_date.isoformat(),
                "reason": row.reason,
                "decision_note": row.decision_note,
            }
            for row in rows
        ],
    }


@router.get("/leave/employees/{employee_id}/summary")
def employee_leave_summary(employee_id: str, user=Depends(require_permission("leave.read")), db=Depends(get_db)):
    employee_for(db, user, employee_id)
    rows = db.scalars(select(m.LeaveRequest).where(m.LeaveRequest.employee_id == employee_id)).all()
    return {
        "employee_id": employee_id,
        "total_requested_days": round(sum(row.days for row in rows), 2),
        "approved_days": round(sum(row.days for row in rows if row.status == "APPROVED"), 2),
        "pending_days": round(sum(row.days for row in rows if row.status == "PENDING"), 2),
        "by_status": {status: sum(row.status == status for row in rows) for status in {row.status for row in rows}},
    }


@router.get("/leave/calendar")
def leave_calendar(
    year: int = Query(default=2026, ge=2000, le=2200),
    user=Depends(require_permission("leave.read")),
    db=Depends(get_db),
):
    """Return the local organization leave and holiday calendar for an employment year."""
    org = org_id(user)
    start, end = datetime(year, 1, 1), datetime(year + 1, 1, 1)
    requests = db.execute(
        select(m.LeaveRequest, m.Employee.employee_number)
        .join(m.Employee, m.Employee.id == m.LeaveRequest.employee_id)
        .where(
            m.Employee.organization_id == org,
            m.LeaveRequest.status == "APPROVED",
            m.LeaveRequest.start_date < end,
            m.LeaveRequest.end_date >= start,
        )
        .order_by(m.LeaveRequest.start_date)
    ).all()
    holidays = db.scalars(
        select(m.StatutoryHoliday)
        .where(
            m.StatutoryHoliday.organization_id == org,
            m.StatutoryHoliday.active.is_(True),
            m.StatutoryHoliday.holiday_date >= start,
            m.StatutoryHoliday.holiday_date < end,
        )
        .order_by(m.StatutoryHoliday.holiday_date)
    ).all()
    return {
        "year": year,
        "leave": [
            {
                "id": row.id,
                "employee_id": row.employee_id,
                "employee_number": number,
                "start_date": row.start_date.isoformat(),
                "end_date": row.end_date.isoformat(),
                "days": row.days,
                "status": row.status,
            }
            for row, number in requests
        ],
        "holidays": [
            {"id": row.id, "date": row.holiday_date.isoformat(), "name": row.name, "state": row.state}
            for row in holidays
        ],
    }


@router.get("/workforce/calendar")
def workforce_calendar(
    from_date: str | None = Query(default=None),
    to_date: str | None = Query(default=None),
    user=Depends(require_permission("reports.read")),
    db=Depends(get_db),
):
    """Return one tenant-scoped calendar feed for leave, attendance, and interviews."""
    now = datetime.utcnow()

    def parse_bound(value, fallback):
        if not value:
            return fallback
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise HTTPException(422, "Calendar bounds must be ISO timestamps") from exc
        return parsed.replace(tzinfo=None)

    start = parse_bound(from_date, now - timedelta(days=30))
    end = parse_bound(to_date, now + timedelta(days=30))
    if end <= start or (end - start).days > 366:
        raise HTTPException(422, "Calendar range must be positive and no longer than 366 days")
    organization_id = org_id(user)
    employee_filter = employee_scope_predicate(db, user)
    leave_rows = db.execute(
        select(m.LeaveRequest, m.Employee.employee_number)
        .join(m.Employee, m.Employee.id == m.LeaveRequest.employee_id)
        .where(
            m.Employee.organization_id == organization_id,
            employee_filter,
            m.LeaveRequest.status.in_(["PENDING", "APPROVED"]),
            m.LeaveRequest.start_date < end,
            m.LeaveRequest.end_date >= start,
        )
        .order_by(m.LeaveRequest.start_date)
    ).all()
    attendance_rows = db.execute(
        select(m.AttendanceRecord, m.Employee.employee_number)
        .join(m.Employee, m.Employee.id == m.AttendanceRecord.employee_id)
        .where(
            m.Employee.organization_id == organization_id,
            employee_filter,
            m.AttendanceRecord.work_date >= start,
            m.AttendanceRecord.work_date < end,
        )
        .order_by(m.AttendanceRecord.work_date)
    ).all()
    interview_rows = db.execute(
        select(m.InterviewSession, m.Application, m.Job)
        .join(m.Application, m.Application.id == m.InterviewSession.application_id)
        .join(m.Job, m.Job.id == m.Application.job_id)
        .where(
            m.Job.organization_id == organization_id,
            m.InterviewSession.scheduled_for.is_not(None),
            m.InterviewSession.scheduled_for >= start,
            m.InterviewSession.scheduled_for < end,
        )
        .order_by(m.InterviewSession.scheduled_for)
    ).all()
    return {
        "from": start.isoformat(),
        "to": end.isoformat(),
        "items": [
            {
                "id": row.id,
                "type": "LEAVE",
                "employee_id": row.employee_id,
                "employee_number": number,
                "start": row.start_date.isoformat(),
                "end": row.end_date.isoformat(),
                "status": row.status,
                "title": "Leave",
            }
            for row, number in leave_rows
        ]
        + [
            {
                "id": row.id,
                "type": "ATTENDANCE",
                "employee_id": row.employee_id,
                "employee_number": number,
                "start": row.work_date.isoformat(),
                "end": row.work_date.isoformat(),
                "status": row.status,
                "hours": row.hours,
                "title": "Attendance",
            }
            for row, number in attendance_rows
        ]
        + [
            {
                "id": row.id,
                "type": "INTERVIEW",
                "application_id": application.id,
                "job_id": job.id,
                "start": row.scheduled_for.isoformat(),
                "end": row.scheduled_for.isoformat(),
                "status": row.status,
                "title": job.title,
            }
            for row, application, job in interview_rows
        ],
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
    cancel_pending_approvals(db, "LEAVE_REQUEST", leave.id, user.id, leave.decision_note)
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
    cancel_pending_approvals(db, "LEAVE_REQUEST", leave.id, user.id, leave.decision_note)
    audit(db, user.id, "leave.withdrawn", leave.id, employee_id=employee.id)
    db.commit()
    return {"id": leave.id, "status": leave.status}


@router.get("/leave/balances")
def leave_balances(user=Depends(require_permission("leave.read")), db=Depends(get_db)):
    employees = db.scalars(
        select(m.Employee)
        .where(m.Employee.organization_id == org_id(user), employee_scope_predicate(db, user))
        .order_by(m.Employee.employee_number)
    ).all()
    policies = db.scalars(
        select(m.LeavePolicy)
        .where(m.LeavePolicy.organization_id == org_id(user), m.LeavePolicy.active.is_(True))
        .order_by(m.LeavePolicy.name)
    ).all()
    items = []
    today = m.utcnow()
    balance_year_start = datetime(today.year, 1, 1)
    balance_year_end = datetime(today.year + 1, 1, 1)
    for employee in employees:
        for policy in policies:
            allowance = policy.annual_days
            if policy.grant_frequency == "MONTHLY":
                allowance = round(policy.annual_days / 12 * today.month, 2)
            if policy.prorate_enabled and employee.joined_at and employee.joined_at.year == today.year:
                if policy.grant_frequency == "MONTHLY":
                    eligible_months = max(0, today.month - employee.joined_at.month + 1)
                    allowance = round(policy.annual_days / 12 * eligible_months, 2)
                else:
                    allowance = round(policy.annual_days * (12 - employee.joined_at.month + 1) / 12, 2)
            grants = granted_leave_days(db, org_id(user), employee.id, policy.id, today.year)
            allowance += float(grants)
            used = (
                db.scalar(
                    select(func.coalesce(func.sum(m.LeaveRequest.days), 0)).where(
                        m.LeaveRequest.employee_id == employee.id,
                        m.LeaveRequest.policy_id == policy.id,
                        m.LeaveRequest.status.in_(["PENDING", "APPROVED"]),
                        m.LeaveRequest.start_date >= balance_year_start,
                        m.LeaveRequest.start_date < balance_year_end,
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


@router.get("/onboarding/reference-data")
def onboarding_reference_data(user=Depends(require_permission("employees.read")), db=Depends(get_db)):
    """Return local reference values used by the pre-onboarding form."""
    states = db.scalars(
        select(m.StatutoryLocation.state)
        .where(m.StatutoryLocation.organization_id == org_id(user), m.StatutoryLocation.active.is_(True))
        .distinct()
    ).all()
    return {
        "states": sorted({value for value in states if value}),
        "nationalities": ["INDIAN", "OTHER"],
        "relationships": ["SPOUSE", "CHILD", "PARENT", "SIBLING", "OTHER"],
        "blood_groups": ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"],
        "cities": [],
        "qualifications": ["HIGH_SCHOOL", "DIPLOMA", "BACHELOR", "MASTER", "DOCTORATE", "OTHER"],
        "local_only": True,
    }


@router.get("/employees/{employee_id}/onboarding/validation")
def onboarding_submission_validation(
    employee_id: str, user=Depends(require_permission("employees.read")), db=Depends(get_db)
):
    """Validate the local onboarding record before HR final submission."""
    row = db.scalar(select(m.Employee).where(m.Employee.id == employee_id, m.Employee.organization_id == org_id(user)))
    if not row:
        raise HTTPException(404, "Employee not found")
    profile = row.profile or {}
    review = profile.get("onboarding_review") or {}
    documents = db.scalars(
        select(m.EmployeeDocument).where(
            m.EmployeeDocument.employee_id == row.id, m.EmployeeDocument.organization_id == org_id(user)
        )
    ).all()
    required_fields = ["full_name", "date_of_birth", "gender", "present_address", "permanent_address"]
    missing_fields = [field for field in required_fields if not review.get(field) and not profile.get(field)]
    pending_documents = [doc.id for doc in documents if doc.status in {"PENDING", "REJECTED"}]
    errors = [f"Missing {field}" for field in missing_fields]
    if pending_documents:
        errors.append("All onboarding documents must be verified")
    return {
        "employee_id": row.id,
        "valid": not errors,
        "errors": errors,
        "missing_fields": missing_fields,
        "pending_document_ids": pending_documents,
        "status": row.status,
    }


@router.get("/leave/grants")
def leave_grants(user=Depends(require_permission("leave.read")), db=Depends(get_db)):
    rows = db.scalars(
        select(m.LeaveGrant)
        .where(m.LeaveGrant.organization_id == org_id(user), m.LeaveGrant.active.is_(True))
        .order_by(m.LeaveGrant.created_at.desc())
    ).all()
    return {
        "items": [
            {
                "id": x.id,
                "employee_id": x.employee_id,
                "policy_id": x.policy_id,
                "grant_year": x.grant_year,
                "days": x.days,
                "reason": x.reason,
            }
            for x in rows
        ]
    }


@router.post("/leave/grants", status_code=201)
def create_leave_grant(data: s.LeaveGrantInput, user=Depends(require_permission("leave.manage")), db=Depends(get_db)):
    employee = employee_for(db, user, data.employee_id)
    policy = db.scalar(
        select(m.LeavePolicy).where(
            m.LeavePolicy.id == data.policy_id,
            m.LeavePolicy.organization_id == org_id(user),
            m.LeavePolicy.active.is_(True),
        )
    )
    if not policy:
        raise HTTPException(404, "Leave policy not found")
    row = m.LeaveGrant(organization_id=org_id(user), employee_id=employee.id, **data.model_dump())
    db.add(row)
    audit(db, user.id, "leave.grant.created", row.id, employee_id=employee.id, policy_id=policy.id, days=data.days)
    db.commit()
    db.refresh(row)
    return {
        "id": row.id,
        "employee_id": row.employee_id,
        "policy_id": row.policy_id,
        "grant_year": row.grant_year,
        "days": row.days,
        "reason": row.reason,
    }


@router.post("/leave/grants/batch", status_code=201)
def create_leave_grant_batch(data: dict, user=Depends(require_permission("leave.manage")), db=Depends(get_db)):
    items = data.get("items") or []
    if not items:
        raise HTTPException(422, "items is required")
    created = []
    for item in items:
        grant_data = s.LeaveGrantInput.model_validate(item)
        employee = employee_for(db, user, grant_data.employee_id)
        policy = db.scalar(
            select(m.LeavePolicy).where(
                m.LeavePolicy.id == grant_data.policy_id,
                m.LeavePolicy.organization_id == org_id(user),
                m.LeavePolicy.active.is_(True),
            )
        )
        if not policy:
            raise HTTPException(404, f"Leave policy not found: {grant_data.policy_id}")
        grant_values = grant_data.model_dump(exclude={"employee_id"})
        row = m.LeaveGrant(organization_id=org_id(user), employee_id=employee.id, **grant_values)
        db.add(row)
        db.flush()
        created.append(
            {
                "id": row.id,
                "employee_id": row.employee_id,
                "policy_id": row.policy_id,
                "grant_year": row.grant_year,
                "days": row.days,
            }
        )
        audit(
            db,
            user.id,
            "leave.grant.batch_created",
            row.id,
            employee_id=employee.id,
            policy_id=policy.id,
            days=row.days,
        )
    db.commit()
    return {"items": created, "count": len(created)}


@router.post("/leave/grants/rollback")
def rollback_leave_grants(data: dict, user=Depends(require_permission("leave.manage")), db=Depends(get_db)):
    try:
        grant_year = int(data.get("grant_year"))
    except (TypeError, ValueError):
        raise HTTPException(422, "grant_year is required") from None
    query = select(m.LeaveGrant).where(
        m.LeaveGrant.organization_id == org_id(user),
        m.LeaveGrant.grant_year == grant_year,
        m.LeaveGrant.active.is_(True),
    )
    if data.get("policy_id"):
        query = query.where(m.LeaveGrant.policy_id == data["policy_id"])
    rows = db.scalars(query).all()
    for row in rows:
        row.active = False
        audit(db, user.id, "leave.grant.rolled_back", row.id, grant_year=grant_year)
    db.commit()
    return {"grant_year": grant_year, "rolled_back": len(rows)}


@router.put("/leave/requests/{leave_id}/admin")
def admin_update_leave_request(
    leave_id: str, data: dict, user=Depends(require_permission("leave.manage")), db=Depends(get_db)
):
    """Update an existing leave transaction using local, organization-scoped records."""
    row = db.scalar(
        select(m.LeaveRequest)
        .join(m.Employee)
        .where(m.LeaveRequest.id == leave_id, m.Employee.organization_id == org_id(user))
    )
    if not row:
        raise HTTPException(404, "Leave request not found")
    if data.get("status") and data["status"] not in {"PENDING", "APPROVED", "REJECTED", "CANCELLED", "WITHDRAWN"}:
        raise HTTPException(422, "Unsupported leave status")
    for field in ("reason", "decision_note", "status"):
        if field in data:
            setattr(row, field, str(data[field]))
    if data.get("status") in {"APPROVED", "REJECTED"}:
        row.decided_by = user.id
    audit(db, user.id, "leave.request.admin_updated", row.id, status=row.status)
    db.commit()
    return {"id": row.id, "status": row.status, "reason": row.reason, "decision_note": row.decision_note}


@router.delete("/leave/requests/{leave_id}/admin")
def admin_remove_leave_request(leave_id: str, user=Depends(require_permission("leave.manage")), db=Depends(get_db)):
    row = db.scalar(
        select(m.LeaveRequest)
        .join(m.Employee)
        .where(m.LeaveRequest.id == leave_id, m.Employee.organization_id == org_id(user))
    )
    if not row:
        raise HTTPException(404, "Leave request not found")
    row.status = "CANCELLED"
    row.decision_note = "Removed by leave administrator"
    row.decided_by = user.id
    audit(db, user.id, "leave.request.admin_removed", row.id)
    db.commit()
    return {"id": row.id, "status": row.status, "removed": True}


@router.get("/leave/reports/consolidated")
def consolidated_leave_report(
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    status: str | None = None,
    user=Depends(require_permission("leave.read")),
    db=Depends(get_db),
):
    query = (
        select(m.LeaveRequest, m.Employee, m.LeavePolicy)
        .join(m.Employee, m.Employee.id == m.LeaveRequest.employee_id)
        .join(m.LeavePolicy, m.LeavePolicy.id == m.LeaveRequest.policy_id)
        .where(m.Employee.organization_id == org_id(user))
    )
    if date_from:
        query = query.where(m.LeaveRequest.end_date >= date_from)
    if date_to:
        query = query.where(m.LeaveRequest.start_date <= date_to)
    if status:
        query = query.where(m.LeaveRequest.status == status.upper())
    rows = db.execute(query.order_by(m.LeaveRequest.start_date.desc())).all()
    return {
        "items": [
            {
                "id": leave.id,
                "employee_id": employee.id,
                "employee_number": employee.employee_number,
                "policy_id": policy.id,
                "leave_type": policy.leave_type,
                "start_date": leave.start_date.isoformat(),
                "end_date": leave.end_date.isoformat(),
                "days": leave.days,
                "status": leave.status,
                "reason": leave.reason,
            }
            for leave, employee, policy in rows
        ],
        "count": len(rows),
        "local_only": True,
    }


def _leave_admin_settings(db, user):
    organization = db.get(m.Organization, org_id(user))
    metadata = dict(organization.org_metadata or {}) if organization else {}
    settings = dict(metadata.get("leave_admin") or {})
    return organization, metadata, settings


@router.get("/leave/admin-settings")
def leave_admin_settings(user=Depends(require_permission("leave.read")), db=Depends(get_db)):
    _, _, settings = _leave_admin_settings(db, user)
    return {
        "categories": settings.get("categories", []),
        "schemes": settings.get("schemes", []),
        "options": settings.get("options", {"year": datetime.utcnow().year, "allow_only_current_year": True}),
        "local_only": True,
    }


@router.put("/leave/admin-settings")
def save_leave_admin_settings(data: dict, user=Depends(require_permission("leave.manage")), db=Depends(get_db)):
    organization, metadata, settings = _leave_admin_settings(db, user)
    if not organization:
        raise HTTPException(404, "Organization not found")
    for key in ("categories", "schemes", "options"):
        if key in data:
            if not isinstance(data[key], (list, dict)):
                raise HTTPException(422, f"{key} must be an object or array")
            settings[key] = data[key]
    organization.org_metadata = {**metadata, "leave_admin": settings}
    audit(db, user.id, "leave.admin_settings.saved", organization.id, keys=sorted(data.keys()))
    db.commit()
    return {**settings, "local_only": True}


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


@router.get("/payroll/month-data")
def payroll_month_data(
    period_year: int | None = None,
    period_month: int | None = None,
    user=Depends(require_permission("payroll.read")),
    db=Depends(get_db),
):
    """Return payroll month headers and employee-level data from local runs."""
    query = select(m.PayrollRun).where(m.PayrollRun.organization_id == org_id(user))
    if period_year is not None:
        query = query.where(func.extract("year", m.PayrollRun.period_end) == period_year)
    if period_month is not None:
        query = query.where(func.extract("month", m.PayrollRun.period_end) == period_month)
    runs = db.scalars(query.order_by(m.PayrollRun.period_end.desc())).all()
    return {
        "items": [
            {
                "id": run.id,
                "period_start": run.period_start.isoformat(),
                "period_end": run.period_end.isoformat(),
                "status": run.status,
                "totals": run.totals,
                "entries_path": f"/api/people/payroll/runs/{run.id}/entries",
            }
            for run in runs
        ],
        "local_only": True,
    }


@router.get("/payroll/month-logs")
def payroll_month_logs(run_id: str | None = None, user=Depends(require_permission("payroll.read")), db=Depends(get_db)):
    """Return organization-scoped audit events for payroll month processing."""
    query = (
        select(m.Audit)
        .join(m.User, m.User.id == m.Audit.user_id)
        .where(m.User.organization_id == org_id(user), m.Audit.action.like("payroll.%"))
    )
    if run_id:
        query = query.where(m.Audit.target_id == run_id)
    rows = db.scalars(query.order_by(m.Audit.created_at.desc()).limit(200)).all()
    return {
        "items": [
            {
                "id": row.id,
                "action": row.action,
                "target_id": row.target_id,
                "detail": row.detail,
                "created_at": row.created_at.isoformat(),
            }
            for row in rows
        ],
        "local_only": True,
    }


@router.post("/payroll/formula/evaluate")
def evaluate_payroll_formula_endpoint(data: dict, user=Depends(require_permission("payroll.read"))):
    try:
        value = evaluate_payroll_formula(str(data.get("formula") or ""), data.get("values") or {})
    except (TypeError, ValueError, SyntaxError, ZeroDivisionError) as error:
        raise HTTPException(422, str(error)) from None
    return {"formula": data["formula"], "value": value, "local_only": True}


@router.get("/payroll/components")
def payroll_components(user=Depends(require_permission("payroll.read")), db=Depends(get_db)):
    organization = db.get(m.Organization, org_id(user))
    settings = (organization.org_metadata or {}).get("payroll_components", {}) if organization else {}
    return {
        "items": [
            {"code": code, **(value if isinstance(value, dict) else {"name": code, "formula": str(value)})}
            for code, value in sorted(settings.items())
        ],
        "local_only": True,
    }


@router.put("/payroll/components")
def save_payroll_component(data: dict, user=Depends(require_permission("payroll.manage")), db=Depends(get_db)):
    code = str(data.get("code") or "").strip().upper()
    name = str(data.get("name") or code).strip()
    formula = str(data.get("formula") or "").strip()
    if not code or not name or not formula:
        raise HTTPException(422, "code, name, and formula are required")
    if len(code) > 50 or any(character not in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_" for character in code):
        raise HTTPException(422, "code must contain only letters, numbers, and underscores")
    # Formulas are evaluated later by the same safe arithmetic evaluator used
    # by payroll runs; this endpoint only stores the definition.
    organization = db.get(m.Organization, org_id(user))
    if not organization:
        raise HTTPException(404, "Organization not found")
    metadata = dict(organization.org_metadata or {})
    components = dict(metadata.get("payroll_components") or {})
    components[code] = {"name": name, "formula": formula, "active": bool(data.get("active", True))}
    organization.org_metadata = {**metadata, "payroll_components": components}
    audit(db, user.id, "payroll.component.saved", code, name=name)
    db.commit()
    return {"code": code, **components[code], "local_only": True}


def _purchase_orders(db, user):
    organization = db.get(m.Organization, org_id(user))
    metadata = dict(organization.org_metadata or {}) if organization else {}
    return organization, metadata, copy.deepcopy(metadata.get("purchase_orders") or [])


@router.get("/purchase-orders")
def list_purchase_orders(
    search: str | None = None,
    status: str | None = None,
    user=Depends(require_permission("employees.read")),
    db=Depends(get_db),
):
    _, _, rows = _purchase_orders(db, user)
    if search:
        needle = search.casefold()
        rows = [
            row
            for row in rows
            if needle in str(row.get("po_number", "")).casefold() or needle in str(row.get("vendor", "")).casefold()
        ]
    if status:
        rows = [row for row in rows if row.get("status") == status.upper()]
    return {"items": rows, "count": len(rows), "local_only": True}


@router.get("/purchase-orders/{po_id}")
def get_purchase_order(po_id: str, user=Depends(require_permission("employees.read")), db=Depends(get_db)):
    _, _, rows = _purchase_orders(db, user)
    row = next((item for item in rows if item.get("id") == po_id), None)
    if not row:
        raise HTTPException(404, "Purchase order not found")
    return row


@router.post("/purchase-orders", status_code=201)
def create_purchase_order(data: dict, user=Depends(require_permission("employees.manage")), db=Depends(get_db)):
    organization, metadata, rows = _purchase_orders(db, user)
    if not organization:
        raise HTTPException(404, "Organization not found")
    po_number = str(data.get("po_number") or "").strip()
    vendor = str(data.get("vendor") or "").strip()
    if not po_number or not vendor:
        raise HTTPException(422, "po_number and vendor are required")
    if any(item.get("po_number") == po_number for item in rows):
        raise HTTPException(409, "PO number already exists")
    row = {
        "id": str(uuid4()),
        "po_number": po_number,
        "vendor": vendor,
        "deputed_company": str(data.get("deputed_company") or "").strip(),
        "status": str(data.get("status") or "DRAFT").upper(),
        "start_date": data.get("start_date"),
        "end_date": data.get("end_date"),
        "employees": [],
        "attachments": [],
    }
    rows.append(row)
    organization.org_metadata = {**metadata, "purchase_orders": rows}
    audit(db, user.id, "purchase_order.created", row["id"], po_number=po_number)
    db.commit()
    return row


@router.put("/purchase-orders/{po_id}")
def update_purchase_order(
    po_id: str, data: dict, user=Depends(require_permission("employees.manage")), db=Depends(get_db)
):
    organization, metadata, rows = _purchase_orders(db, user)
    row = next((item for item in rows if item.get("id") == po_id), None)
    if not organization or not row:
        raise HTTPException(404, "Purchase order not found")
    for field in ("po_number", "vendor", "deputed_company", "start_date", "end_date"):
        if field in data:
            row[field] = str(data[field]).strip()
    if "status" in data:
        row["status"] = str(data["status"]).upper()
    organization.org_metadata = {**metadata, "purchase_orders": rows}
    audit(db, user.id, "purchase_order.updated", po_id)
    db.commit()
    return row


@router.delete("/purchase-orders/{po_id}")
def delete_purchase_order(po_id: str, user=Depends(require_permission("employees.manage")), db=Depends(get_db)):
    organization, metadata, rows = _purchase_orders(db, user)
    if not organization or not any(item.get("id") == po_id for item in rows):
        raise HTTPException(404, "Purchase order not found")
    organization.org_metadata = {**metadata, "purchase_orders": [item for item in rows if item.get("id") != po_id]}
    audit(db, user.id, "purchase_order.deleted", po_id)
    db.commit()
    return {"id": po_id, "deleted": True}


@router.post("/purchase-orders/{po_id}/employees")
def add_purchase_order_employee(
    po_id: str, data: dict, user=Depends(require_permission("employees.manage")), db=Depends(get_db)
):
    organization, metadata, rows = _purchase_orders(db, user)
    row = next((item for item in rows if item.get("id") == po_id), None)
    employee = employee_for(db, user, str(data.get("employee_id") or ""))
    if not organization or not row:
        raise HTTPException(404, "Purchase order not found")
    assignment = {
        "id": str(uuid4()),
        "employee_id": employee.id,
        "employee_number": employee.employee_number,
        "role": str(data.get("role") or ""),
        "status": "ACTIVE",
    }
    row.setdefault("employees", []).append(assignment)
    organization.org_metadata = {**metadata, "purchase_orders": rows}
    audit(db, user.id, "purchase_order.employee_added", po_id, employee_id=employee.id)
    db.commit()
    return assignment


@router.delete("/purchase-orders/{po_id}/employees/{assignment_id}")
def remove_purchase_order_employee(
    po_id: str, assignment_id: str, user=Depends(require_permission("employees.manage")), db=Depends(get_db)
):
    organization, metadata, rows = _purchase_orders(db, user)
    row = next((item for item in rows if item.get("id") == po_id), None)
    if not organization or not row:
        raise HTTPException(404, "Purchase order not found")
    before = len(row.get("employees", []))
    row["employees"] = [item for item in row.get("employees", []) if item.get("id") != assignment_id]
    if len(row["employees"]) == before:
        raise HTTPException(404, "PO employee assignment not found")
    organization.org_metadata = {**metadata, "purchase_orders": rows}
    audit(db, user.id, "purchase_order.employee_removed", po_id, assignment_id=assignment_id)
    db.commit()
    return {"id": assignment_id, "deleted": True}


@router.post("/purchase-orders/{po_id}/attachments")
def add_purchase_order_attachment(
    po_id: str, data: dict, user=Depends(require_permission("documents.manage")), db=Depends(get_db)
):
    organization, metadata, rows = _purchase_orders(db, user)
    row = next((item for item in rows if item.get("id") == po_id), None)
    if not organization or not row:
        raise HTTPException(404, "Purchase order not found")
    name = str(data.get("file_name") or "").strip()
    content = str(data.get("content_base64") or "").strip()
    if not name or not content:
        raise HTTPException(422, "file_name and content_base64 are required")
    try:
        attachment_bytes = base64.b64decode(content, validate=True)
    except (ValueError, binascii.Error):
        raise HTTPException(422, "content_base64 must contain valid base64") from None
    if scan_error := scan_upload(attachment_bytes, name):
        raise HTTPException(422, f"Attachment rejected by the security scanner: {scan_error}")
    attachment = {
        "id": str(uuid4()),
        "file_name": name,
        "content_base64": content,
        "created_at": datetime.utcnow().isoformat(),
    }
    row.setdefault("attachments", []).append(attachment)
    organization.org_metadata = {**metadata, "purchase_orders": rows}
    audit(db, user.id, "purchase_order.attachment_added", po_id, file_name=name)
    db.commit()
    return {k: v for k, v in attachment.items() if k != "content_base64"}


@router.post("/payroll/salary-card/employees")
def salary_card_employees(
    data: dict | None = None, user=Depends(require_permission("payroll.read")), db=Depends(get_db)
):
    """Return the local employee list used by salary-card consumers."""
    organization_id = org_id(user)
    query = (
        select(m.Employee)
        .where(
            m.Employee.organization_id == organization_id,
            employee_scope_predicate(db, user),
        )
        .order_by(m.Employee.employee_number)
    )
    requested = (data or {}).get("employee_ids") or []
    if requested:
        query = query.where(m.Employee.id.in_(requested))
    rows = db.scalars(query).all()
    return {
        "items": [
            {
                "id": row.id,
                "employee_id": row.id,
                "employee_number": row.employee_number,
                "status": row.status,
                "profile": row.profile or {},
            }
            for row in rows
        ]
    }


@router.post("/payroll/salary-card/details")
def salary_card_details(data: dict, user=Depends(require_permission("payroll.read")), db=Depends(get_db)):
    employee_ids = data.get("employee_ids") or ([data["employee_id"]] if data.get("employee_id") else [])
    if not employee_ids:
        raise HTTPException(422, "employee_ids is required")
    rows = db.execute(
        select(m.Employee, m.SalaryStructure)
        .outerjoin(m.SalaryStructure, m.SalaryStructure.employee_id == m.Employee.id)
        .where(
            m.Employee.organization_id == org_id(user),
            employee_scope_predicate(db, user),
            m.Employee.id.in_(employee_ids),
        )
        .order_by(m.Employee.employee_number, m.SalaryStructure.effective_from.desc())
    ).all()
    result = {}
    for employee, salary in rows:
        result.setdefault(
            employee.id, {"employee_id": employee.id, "employee_number": employee.employee_number, "salary": []}
        )
        if salary and salary.organization_id == org_id(user):
            result[employee.id]["salary"].append(
                {
                    "id": salary.id,
                    "currency": salary.currency,
                    "components": salary.components,
                    "effective_from": salary.effective_from.isoformat(),
                    "effective_to": salary.effective_to.isoformat() if salary.effective_to else None,
                    "status": salary.status,
                }
            )
    return {"items": list(result.values())}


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


@router.get("/payroll/runs/{run_id}/progress")
def payroll_run_progress(run_id: str, user=Depends(require_permission("payroll.read")), db=Depends(get_db)):
    """Return local payroll processing progress for legacy progress consumers."""
    run = db.scalar(select(m.PayrollRun).where(m.PayrollRun.id == run_id, m.PayrollRun.organization_id == org_id(user)))
    if not run:
        raise HTTPException(404, "Payroll run not found")
    total_employees = (
        db.scalar(
            select(func.count(m.Employee.id)).where(
                m.Employee.organization_id == org_id(user), m.Employee.status.in_(["ACTIVE", "ONBOARDING"])
            )
        )
        or 0
    )
    calculated = (
        db.scalar(
            select(func.count(m.PayrollEntry.id))
            .join(m.Employee, m.Employee.id == m.PayrollEntry.employee_id)
            .where(m.PayrollEntry.payroll_run_id == run.id, m.Employee.organization_id == org_id(user))
        )
        or 0
    )
    return {
        "run_id": run.id,
        "status": run.status,
        "total_employees": total_employees,
        "calculated_entries": calculated,
        "percent": round((calculated / total_employees) * 100, 2) if total_employees else 0,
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
def create_payroll_run(
    data: s.PayrollRunInput,
    user=Depends(require_organization_permission("payroll.manage")),
    db=Depends(get_db),
):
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


@router.delete("/payroll/runs/{run_id}")
def delete_payroll_run(run_id: str, user=Depends(require_permission("payroll.manage")), db=Depends(get_db)):
    run = db.scalar(select(m.PayrollRun).where(m.PayrollRun.id == run_id, m.PayrollRun.organization_id == org_id(user)))
    if not run:
        raise HTTPException(404, "Payroll run not found")
    if run.status not in {"DRAFT", "REJECTED", "REOPENED"}:
        raise HTTPException(409, "Only draft, rejected, or reopened payroll runs can be deleted")
    db.delete(run)
    audit(db, user.id, "payroll.run.deleted", run_id)
    db.commit()
    return {"id": run_id, "deleted": True}


@router.post("/payroll/runs/{run_id}/calculate")
def calculate_payroll(
    run_id: str,
    user=Depends(require_organization_permission("payroll.manage")),
    db=Depends(get_db),
):
    run = db.scalar(
        select(m.PayrollRun)
        .where(m.PayrollRun.id == run_id, m.PayrollRun.organization_id == org_id(user))
        .with_for_update()
    )
    if not run:
        raise HTTPException(404, "Payroll run not found")
    if run.status in {"APPROVED", "PAID"}:
        raise HTTPException(409, "Approved or paid payroll cannot be recalculated")
    if run.status not in {"DRAFT", "REJECTED", "REOPENED", "CALCULATED"}:
        raise HTTPException(409, "Payroll run is not in a calculable state")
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
    snapshot = [
        {"employee_id": entry.employee_id, "gross": entry.gross, "deductions": entry.deductions, "net": entry.net}
        for entry in entries
    ]
    run.totals = {
        "employees": len(entries),
        "gross": gross_total,
        "deductions": gross_total - net_total,
        "net": net_total,
        "input_snapshot": snapshot,
        "input_snapshot_hash": hashlib.sha256(json.dumps(snapshot, sort_keys=True, default=str).encode()).hexdigest(),
    }
    _record_payroll_state(run, "CALCULATED", user.id, "Payroll inputs calculated and snapshot recorded.")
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
    assets = db.scalars(
        select(m.EmployeeAsset).where(
            m.EmployeeAsset.employee_id == employee.id, m.EmployeeAsset.organization_id == org_id(user)
        )
    ).all()
    shifts = db.execute(
        select(m.EmployeeShiftAssignment, m.WorkShift)
        .join(m.WorkShift, m.WorkShift.id == m.EmployeeShiftAssignment.shift_id)
        .where(
            m.EmployeeShiftAssignment.employee_id == employee.id,
            m.EmployeeShiftAssignment.organization_id == org_id(user),
            m.WorkShift.organization_id == org_id(user),
            m.EmployeeShiftAssignment.active.is_(True),
            m.WorkShift.active.is_(True),
        )
        .order_by(m.EmployeeShiftAssignment.effective_from.desc())
    ).all()
    regularizations = db.scalars(
        select(m.AttendanceRegularization)
        .where(
            m.AttendanceRegularization.employee_id == employee.id,
            m.AttendanceRegularization.organization_id == org_id(user),
        )
        .order_by(m.AttendanceRegularization.created_at.desc())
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
        policy_balances.append(
            {
                "id": policy.id,
                "name": policy.name,
                "leave_type": policy.leave_type,
                **employee_leave_balance(db, employee, policy, m.utcnow()),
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
        "assets": [
            {"id": row.id, "asset_code": row.asset_code, "asset_type": row.asset_type, "status": row.status}
            for row in assets
        ],
        "shifts": [
            {
                "id": assignment.id,
                "name": shift.name,
                "start_time": shift.start_time,
                "end_time": shift.end_time,
                "effective_from": assignment.effective_from.isoformat(),
                "effective_to": assignment.effective_to.isoformat() if assignment.effective_to else None,
            }
            for assignment, shift in shifts
        ],
        "attendance_regularizations": [
            {
                "id": row.id,
                "attendance_id": row.attendance_id,
                "status": row.status,
                "reason": row.reason,
                "requested_status": row.requested_status,
                "requested_hours": row.requested_hours,
                "decision_note": row.decision_note,
            }
            for row in regularizations
        ],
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


@router.get("/self-service/onboarding")
def self_service_onboarding(user=Depends(current_user), db=Depends(get_db)):
    """Return the linked employee's pre-onboarding review for self-service completion."""
    employee = db.scalar(
        select(m.Employee).where(m.Employee.user_id == user.id, m.Employee.organization_id == org_id(user))
    )
    if not employee:
        raise HTTPException(404, "Employee profile not found")
    profile = employee.profile or {}
    return {
        "employee_id": employee.id,
        "status": employee.status,
        "review": profile.get("onboarding_review") or {},
        "documents": profile.get("onboarding_documents") or [],
        "editable": employee.status == "ONBOARDING",
    }


@router.put("/self-service/onboarding")
def save_self_service_onboarding(data: s.OnboardingReviewInput, user=Depends(current_user), db=Depends(get_db)):
    """Save candidate-provided pre-onboarding data without changing HR status."""
    employee = db.scalar(
        select(m.Employee).where(m.Employee.user_id == user.id, m.Employee.organization_id == org_id(user))
    )
    if not employee:
        raise HTTPException(404, "Employee profile not found")
    if employee.status != "ONBOARDING":
        raise HTTPException(409, "Pre-onboarding details can only be edited before confirmation")
    values = data.model_dump(mode="json")
    if values.get("same_as_permanent_address"):
        values["present_address"] = values.get("permanent_address", "")
    employee.profile = {**(employee.profile or {}), "onboarding_review": values}
    audit(db, user.id, "employee.self_service.onboarding.updated", employee.id, fields=list(values.keys()))
    db.commit()
    return {"employee_id": employee.id, "status": employee.status, "review": values, "saved": True}


@router.post("/self-service/onboarding/documents", status_code=201)
def upload_self_service_onboarding_document(
    data: s.OnboardingDocumentUploadInput, user=Depends(current_user), db=Depends(get_db)
):
    """Allow an onboarding employee to submit a document for HR review."""
    employee = db.scalar(
        select(m.Employee).where(m.Employee.user_id == user.id, m.Employee.organization_id == org_id(user))
    )
    if not employee:
        raise HTTPException(404, "Employee profile not found")
    if employee.status != "ONBOARDING":
        raise HTTPException(409, "Onboarding documents can only be submitted before confirmation")
    try:
        content = base64.b64decode(data.base64_data, validate=True)
    except (ValueError, binascii.Error) as error:
        raise HTTPException(422, "base64_data must contain valid base64") from error
    if len(content) > settings().max_upload_mb * 1024 * 1024:
        raise HTTPException(413, "Document exceeds the configured upload limit")
    if scan_error := scan_upload(content, data.file_name):
        raise HTTPException(422, f"Document rejected by the security scanner: {scan_error}")
    key = f"employee-{employee.id}-{data.file_name}"
    try:
        storage.put(key, content)
    except ValueError as error:
        raise HTTPException(422, "Invalid document file name") from error
    doc = m.EmployeeDocument(
        employee_id=employee.id,
        organization_id=org_id(user),
        document_type=data.document_type,
        storage_key=key,
        expires_at=data.expires_at,
        metadata_json={"original_file_name": data.file_name, "source": "SELF_SERVICE_ONBOARDING"},
    )
    db.add(doc)
    db.flush()
    storage_manifest.register(
        db,
        key,
        content,
        user_id=user.id,
        organization_id=org_id(user),
        owner_type="ORGANIZATION",
        owner_id=org_id(user),
        source_type="EMPLOYEE_DOCUMENT",
        source_id=doc.id,
        document_category=data.document_type,
        retention_category="employee_documents",
    )
    audit(db, user.id, "employee.self_service.onboarding.document_uploaded", doc.id, employee_id=employee.id)
    db.commit()
    db.refresh(doc)
    return {"id": doc.id, "status": doc.status, "document_type": doc.document_type}


@router.get("/self-service/profile-sections/{section}")
def self_service_profile_section(section: str, user=Depends(current_user), db=Depends(get_db)):
    if section not in PROFILE_CARD_SECTIONS:
        raise HTTPException(404, "Profile section not found")
    employee = db.scalar(
        select(m.Employee).where(m.Employee.user_id == user.id, m.Employee.organization_id == org_id(user))
    )
    if not employee:
        raise HTTPException(404, "Employee profile not found")
    return {"section": section, "data": (employee.profile or {}).get(section, {})}


@router.put("/self-service/profile-sections/{section}")
def save_self_service_profile_section(section: str, data: dict, user=Depends(current_user), db=Depends(get_db)):
    if section not in PROFILE_CARD_SECTIONS:
        raise HTTPException(404, "Profile section not found")
    if not isinstance(data, dict):
        raise HTTPException(422, "Profile section data must be an object")
    employee = db.scalar(
        select(m.Employee).where(m.Employee.user_id == user.id, m.Employee.organization_id == org_id(user))
    )
    if not employee:
        raise HTTPException(404, "Employee profile not found")
    if employee.status not in {"ONBOARDING", "ACTIVE"}:
        raise HTTPException(409, "Profile details cannot be edited for this employee status")
    profile = dict(employee.profile or {})
    profile[section] = data
    employee.profile = profile
    audit(db, user.id, "employee.self_service.profile_section.updated", employee.id, section=section)
    db.commit()
    return {"section": section, "data": data, "saved": True}


@router.get("/self-service/dashboard")
def self_service_dashboard(user=Depends(current_user), db=Depends(get_db)):
    """Local equivalent of the legacy employee dashboard aggregate."""
    employee = db.scalar(
        select(m.Employee).where(m.Employee.user_id == user.id, m.Employee.organization_id == org_id(user))
    )
    if not employee:
        raise HTTPException(404, "Employee profile not found")
    reportees = db.scalars(
        select(m.Employee).where(m.Employee.organization_id == org_id(user), m.Employee.manager_id == employee.id)
    ).all()
    attendance = db.scalars(
        select(m.AttendanceRecord)
        .where(m.AttendanceRecord.employee_id == employee.id)
        .order_by(m.AttendanceRecord.work_date.desc())
        .limit(31)
    ).all()
    leaves = db.scalars(
        select(m.LeaveRequest)
        .where(m.LeaveRequest.employee_id == employee.id)
        .order_by(m.LeaveRequest.created_at.desc())
        .limit(20)
    ).all()
    unread = (
        db.scalar(
            select(func.count())
            .select_from(m.Notification)
            .where(m.Notification.user_id == user.id, m.Notification.read.is_(False))
        )
        or 0
    )
    joined = db.scalars(
        select(m.Employee)
        .where(m.Employee.organization_id == org_id(user), m.Employee.joined_at.is_not(None))
        .order_by(m.Employee.joined_at.desc())
        .limit(20)
    ).all()
    return {
        "employee": {
            "id": employee.id,
            "employee_number": employee.employee_number,
            "status": employee.status,
            "profile": employee.profile or {},
        },
        "unread_notifications": unread,
        "reportees": [
            {"id": row.id, "employee_number": row.employee_number, "status": row.status} for row in reportees
        ],
        "new_joinees": [
            {
                "id": row.id,
                "employee_number": row.employee_number,
                "joined_at": row.joined_at.isoformat(),
                "status": row.status,
            }
            for row in joined
        ],
        "attendance": [
            {"work_date": row.work_date.isoformat(), "status": row.status, "hours": row.hours} for row in attendance
        ],
        "leave_requests": [
            {
                "id": row.id,
                "status": row.status,
                "days": row.days,
                "start_date": row.start_date.isoformat(),
                "end_date": row.end_date.isoformat(),
            }
            for row in leaves
        ],
        "clocked_in": bool((employee.profile or {}).get("clocked_in")),
    }


@router.get("/self-service/credentials")
def self_service_credentials(user=Depends(current_user), db=Depends(get_db)):
    employee = db.scalar(
        select(m.Employee).where(m.Employee.user_id == user.id, m.Employee.organization_id == organization_id_for(user))
    )
    return {
        "user_id": user.id,
        "email": user.email,
        "name": user.name,
        "employee_id": employee.id if employee else None,
        "employee_number": employee.employee_number if employee else None,
        "local_only": True,
    }


@router.get("/self-service/menu")
def self_service_menu(user=Depends(current_user)):
    return {
        "items": [
            {"key": "dashboard", "label": "Dashboard", "path": "/people/self-service/dashboard"},
            {"key": "profile", "label": "My profile", "path": "/people/self-service/profile"},
            {"key": "leave", "label": "Leave", "path": "/people/self-service/leave"},
            {"key": "attendance", "label": "Attendance", "path": "/people/self-service/attendance"},
            {"key": "documents", "label": "Documents", "path": "/people/self-service/documents/catalog"},
        ],
        "user_id": user.id,
        "local_only": True,
    }


@router.get("/self-service/hr-policy")
def self_service_hr_policy(user=Depends(current_user), db=Depends(get_db)):
    organization = db.get(m.Organization, organization_id_for(user))
    return {
        "policy": (organization.org_metadata or {}).get("hr_policy", {}) if organization else {},
        "local_only": True,
    }


@router.put("/self-service/hr-policy")
def save_self_service_hr_policy(data: dict, user=Depends(require_permission("settings.update")), db=Depends(get_db)):
    organization = db.get(m.Organization, organization_id_for(user))
    if not organization:
        raise HTTPException(404, "Organization not found")
    organization.org_metadata = {**(organization.org_metadata or {}), "hr_policy": data}
    audit(db, user.id, "employee.self_service.hr_policy.updated", organization.id)
    db.commit()
    return {"policy": data, "local_only": True}


@router.get("/self-service/options")
def self_service_options(user=Depends(current_user), db=Depends(get_db)):
    employee = db.scalar(
        select(m.Employee).where(m.Employee.user_id == user.id, m.Employee.organization_id == organization_id_for(user))
    )
    return {
        "employee_linked": bool(employee),
        "options": {
            "leave": True,
            "attendance": True,
            "documents": True,
            "payslips": bool(employee),
            "performance": bool(employee),
            "exit": bool(employee),
        },
        "local_only": True,
    }


@router.get("/self-service/photo")
def self_service_photo(user=Depends(current_user), db=Depends(get_db)):
    employee = db.scalar(
        select(m.Employee).where(m.Employee.user_id == user.id, m.Employee.organization_id == org_id(user))
    )
    if not employee:
        raise HTTPException(404, "Employee profile not found")
    profile = employee.profile or {}
    return {
        "employee_id": employee.id,
        "employee_number": employee.employee_number,
        "photo": profile.get("photo") or profile.get("photo_url"),
    }


@router.get("/self-service/photo/{employee_number}")
def self_service_photo_by_employee_number(employee_number: str, user=Depends(current_user), db=Depends(get_db)):
    employee = db.scalar(
        select(m.Employee).where(
            m.Employee.employee_number == employee_number, m.Employee.organization_id == org_id(user)
        )
    )
    if not employee:
        raise HTTPException(404, "Employee not found")
    is_operator = any(
        user_has_role(db, user.id, role)
        for role in ("company_user", "company_admin", "hr_admin", "manager", "admin", "super_admin")
    )
    if employee.user_id != user.id and not is_operator:
        raise HTTPException(403, "You can view only your own employee photo")
    profile = employee.profile or {}
    return {
        "employee_id": employee.id,
        "employee_number": employee.employee_number,
        "photo": profile.get("photo") or profile.get("photo_url"),
    }


@router.get("/self-service/my-requests")
def self_service_my_requests(user=Depends(current_user), db=Depends(get_db)):
    employee = db.scalar(
        select(m.Employee).where(m.Employee.user_id == user.id, m.Employee.organization_id == org_id(user))
    )
    if not employee:
        raise HTTPException(404, "Employee profile not found")
    leaves = db.scalars(
        select(m.LeaveRequest)
        .where(m.LeaveRequest.employee_id == employee.id)
        .order_by(m.LeaveRequest.created_at.desc())
        .limit(50)
    ).all()
    approvals = db.scalars(
        select(m.ApprovalRequest)
        .where(m.ApprovalRequest.requester_id == user.id, m.ApprovalRequest.organization_id == org_id(user))
        .order_by(m.ApprovalRequest.created_at.desc())
        .limit(50)
    ).all()
    return {
        "leave": [
            {
                "id": row.id,
                "status": row.status,
                "days": row.days,
                "start_date": row.start_date.isoformat(),
                "end_date": row.end_date.isoformat(),
                "reason": row.reason,
            }
            for row in leaves
        ],
        "approvals": [
            {
                "id": row.id,
                "request_type": row.request_type,
                "target_type": row.target_type,
                "target_id": row.target_id,
                "status": row.status,
                "reason": row.reason,
                "decision_note": row.decision_note,
            }
            for row in approvals
        ],
        "time_tracker": (employee.profile or {}).get("time_tracker_entries", []),
    }


@router.get("/self-service/payslips/export")
def export_self_service_payslips(user=Depends(current_user), db=Depends(get_db)):
    employee = db.scalar(
        select(m.Employee).where(m.Employee.user_id == user.id, m.Employee.organization_id == org_id(user))
    )
    if not employee:
        raise HTTPException(404, "No employee profile is linked to this account")
    rows = db.execute(
        select(m.PayrollEntry, m.PayrollRun)
        .join(m.PayrollRun, m.PayrollRun.id == m.PayrollEntry.payroll_run_id)
        .where(m.PayrollEntry.employee_id == employee.id, m.PayrollRun.organization_id == org_id(user))
        .order_by(m.PayrollRun.period_end.desc())
    ).all()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["EMPLOYEE_NUMBER", "PERIOD_START", "PERIOD_END", "GROSS", "NET", "STATUS"])
    for entry, run in rows:
        writer.writerow(
            [
                employee.employee_number,
                run.period_start.isoformat(),
                run.period_end.isoformat(),
                entry.gross,
                entry.net,
                entry.status,
            ]
        )
    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="payslips-{employee.employee_number}.csv"'},
    )


@router.get("/self-service/payslips/financial-years")
def self_service_payslip_financial_years(user=Depends(current_user), db=Depends(get_db)):
    employee = db.scalar(
        select(m.Employee).where(m.Employee.user_id == user.id, m.Employee.organization_id == org_id(user))
    )
    if not employee:
        raise HTTPException(404, "No employee profile is linked to this account")
    years = db.scalars(
        select(func.strftime("%Y", m.PayrollRun.period_end))
        .join(m.PayrollEntry, m.PayrollEntry.payroll_run_id == m.PayrollRun.id)
        .where(m.PayrollEntry.employee_id == employee.id, m.PayrollRun.organization_id == org_id(user))
        .distinct()
        .order_by(func.strftime("%Y", m.PayrollRun.period_end).desc())
    ).all()
    return {"items": [int(year) for year in years if year]}


@router.get("/self-service/documents/catalog")
def self_service_document_catalog(user=Depends(current_user), db=Depends(get_db)):
    employee = db.scalar(
        select(m.Employee).where(m.Employee.user_id == user.id, m.Employee.organization_id == org_id(user))
    )
    if not employee:
        raise HTTPException(404, "No employee profile is linked to this account")
    documents = db.scalars(
        select(m.EmployeeDocument)
        .where(m.EmployeeDocument.employee_id == employee.id)
        .order_by(m.EmployeeDocument.created_at.desc())
    ).all()
    items = []
    for document in documents:
        metadata = document.metadata_json or {}
        items.append(
            {
                "id": document.id,
                "category": metadata.get("category") or document.document_type,
                "year": metadata.get("year"),
                "file_name": metadata.get("original_file_name") or document.storage_key,
                "status": document.status,
                "expires_at": document.expires_at.isoformat() if document.expires_at else None,
            }
        )
    return {
        "items": items,
        "categories": sorted({item["category"] for item in items}),
        "years": sorted({item["year"] for item in items if item["year"] is not None}, reverse=True),
    }


@router.get("/self-service/documents/{document_id}/download")
def self_service_document_download(document_id: str, user=Depends(current_user), db=Depends(get_db)):
    employee = db.scalar(
        select(m.Employee).where(m.Employee.user_id == user.id, m.Employee.organization_id == org_id(user))
    )
    doc = db.scalar(
        select(m.EmployeeDocument).where(
            m.EmployeeDocument.id == document_id,
            m.EmployeeDocument.employee_id == (employee.id if employee else ""),
            m.EmployeeDocument.organization_id == org_id(user),
        )
    )
    if not doc:
        raise HTTPException(404, "Document not found")
    try:
        content = storage.get(doc.storage_key)
    except (FileNotFoundError, ValueError):
        raise HTTPException(404, "Document content not found") from None
    file_name = (doc.metadata_json or {}).get("original_file_name", doc.storage_key)
    return Response(
        content=content,
        media_type="application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{file_name}"'},
    )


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
    grant_days = granted_leave_days(db, org_id(user), employee.id, policy.id, data.start_date.year)
    allowance = policy.annual_days
    if policy.prorate_enabled and employee.joined_at and employee.joined_at.year == data.start_date.year:
        remaining_months = 12 - employee.joined_at.month + 1
        allowance = round(policy.annual_days * remaining_months / 12, 2)
    allowance += grant_days
    leave_year_start = datetime(data.start_date.year, 1, 1)
    leave_year_end = datetime(data.start_date.year + 1, 1, 1)
    used_days = (
        db.scalar(
            select(func.coalesce(func.sum(m.LeaveRequest.days), 0)).where(
                m.LeaveRequest.employee_id == employee.id,
                m.LeaveRequest.policy_id == policy.id,
                m.LeaveRequest.status.in_(["PENDING", "APPROVED"]),
                m.LeaveRequest.start_date >= leave_year_start,
                m.LeaveRequest.start_date < leave_year_end,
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
    if policy.requires_approval:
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
    else:
        leave.status = "APPROVED"
        leave.decision_note = "Automatically approved by leave policy"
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


@router.post("/self-service/time-tracker", status_code=201)
def submit_time_tracker(data: s.TimeTrackerInput, user=Depends(current_user), db=Depends(get_db)):
    employee = db.scalar(
        select(m.Employee).where(m.Employee.user_id == user.id, m.Employee.organization_id == org_id(user))
    )
    if not employee:
        raise HTTPException(404, "Employee profile not found")
    if not (employee.profile or {}).get("time_tracker_enabled", True):
        raise HTTPException(403, "Time tracking is disabled for this employee")
    entries = list((employee.profile or {}).get("time_tracker_entries", []))
    entry = {
        "id": str(uuid4()),
        **data.model_dump(mode="json"),
        "status": "SUBMITTED",
        "submitted_at": m.utcnow().isoformat(),
    }
    entries.append(entry)
    employee.profile = {**(employee.profile or {}), "time_tracker_entries": entries}
    audit(db, user.id, "employee.time_tracker.submitted", employee.id, entry_id=entry["id"])
    db.commit()
    return entry


@router.get("/self-service/time-tracker")
def self_service_time_tracker(user=Depends(current_user), db=Depends(get_db)):
    employee = db.scalar(
        select(m.Employee).where(m.Employee.user_id == user.id, m.Employee.organization_id == org_id(user))
    )
    if not employee:
        raise HTTPException(404, "Employee profile not found")
    return {
        "enabled": (employee.profile or {}).get("time_tracker_enabled", True),
        "items": (employee.profile or {}).get("time_tracker_entries", []),
    }


@router.get("/attendance/time-tracker")
def time_tracker_queue(user=Depends(require_permission("leave.read")), db=Depends(get_db)):
    rows = db.scalars(
        select(m.Employee).where(m.Employee.organization_id == org_id(user), employee_scope_predicate(db, user))
    ).all()
    return {
        "items": [
            {"employee_id": row.id, "employee_number": row.employee_number, **entry}
            for row in rows
            for entry in (row.profile or {}).get("time_tracker_entries", [])
        ]
    }


@router.post("/attendance/time-tracker/{entry_id}/decision")
def decide_time_tracker(
    entry_id: str, data: s.StatusDecisionInput, user=Depends(require_permission("leave.manage")), db=Depends(get_db)
):
    if data.decision not in {"APPROVED", "REJECTED"}:
        raise HTTPException(422, "Invalid time tracker decision")
    rows = db.scalars(
        select(m.Employee).where(m.Employee.organization_id == org_id(user), employee_scope_predicate(db, user))
    ).all()
    for employee in rows:
        entries = list((employee.profile or {}).get("time_tracker_entries", []))
        for index, entry in enumerate(entries):
            if entry.get("id") == entry_id:
                if entry.get("status") != "SUBMITTED":
                    raise HTTPException(409, "Time tracker entry has already been reviewed")
                entries[index] = {
                    **entry,
                    "status": data.decision,
                    "review_note": data.note,
                    "reviewed_by": user.id,
                    "reviewed_at": m.utcnow().isoformat(),
                }
                employee.profile = {**(employee.profile or {}), "time_tracker_entries": entries}
                audit(
                    db,
                    user.id,
                    "employee.time_tracker.reviewed",
                    employee.id,
                    entry_id=entry_id,
                    decision=data.decision,
                )
                db.commit()
                return entries[index]
    raise HTTPException(404, "Time tracker entry not found")


@router.patch("/attendance/time-tracker/{employee_id}/settings")
def set_time_tracker_enabled(
    employee_id: str, enabled: bool, user=Depends(require_permission("leave.manage")), db=Depends(get_db)
):
    employee = db.scalar(
        select(m.Employee).where(m.Employee.id == employee_id, m.Employee.organization_id == org_id(user))
    )
    if not employee:
        raise HTTPException(404, "Employee not found")
    employee.profile = {**(employee.profile or {}), "time_tracker_enabled": enabled}
    audit(db, user.id, "employee.time_tracker.settings_changed", employee.id, enabled=enabled)
    db.commit()
    return {"employee_id": employee.id, "enabled": enabled}


@router.post("/self-service/attendance/clock")
def self_service_clock(user=Depends(current_user), db=Depends(get_db)):
    employee = db.scalar(
        select(m.Employee).where(m.Employee.user_id == user.id, m.Employee.organization_id == org_id(user))
    )
    if not employee:
        raise HTTPException(404, "Employee profile not found")
    profile = dict(employee.profile or {})
    clocked_in = not bool(profile.get("clocked_in"))
    profile["clocked_in"] = clocked_in
    profile["last_clock_event_at"] = m.utcnow().isoformat()
    employee.profile = profile
    audit(db, user.id, "employee.attendance.clocked", employee.id, clocked_in=clocked_in)
    db.commit()
    return {"employee_id": employee.id, "clocked_in": clocked_in, "at": profile["last_clock_event_at"]}


@router.get("/self-service/duty-overview")
def self_service_duty_overview(user=Depends(current_user), db=Depends(get_db)):
    employee = db.scalar(
        select(m.Employee).where(m.Employee.user_id == user.id, m.Employee.organization_id == org_id(user))
    )
    if not employee:
        raise HTTPException(404, "Employee profile not found")
    rows = db.scalars(
        select(m.AttendanceRecord)
        .where(m.AttendanceRecord.employee_id == employee.id)
        .order_by(m.AttendanceRecord.work_date.desc())
        .limit(31)
    ).all()
    return {
        "employee_id": employee.id,
        "clocked_in": bool((employee.profile or {}).get("clocked_in")),
        "records": [{"work_date": row.work_date.isoformat(), "status": row.status, "hours": row.hours} for row in rows],
        "total_hours": round(sum(row.hours for row in rows), 2),
    }


@router.get("/self-service/finance-overview")
def self_service_finance_overview(user=Depends(current_user), db=Depends(get_db)):
    employee = db.scalar(
        select(m.Employee).where(m.Employee.user_id == user.id, m.Employee.organization_id == org_id(user))
    )
    if not employee:
        raise HTTPException(404, "Employee profile not found")
    rows = db.execute(
        select(m.PayrollEntry, m.PayrollRun)
        .join(m.PayrollRun, m.PayrollRun.id == m.PayrollEntry.payroll_run_id)
        .where(m.PayrollEntry.employee_id == employee.id, m.PayrollRun.organization_id == org_id(user))
        .order_by(m.PayrollRun.period_end.desc())
        .limit(12)
    ).all()
    return {
        "employee_id": employee.id,
        "items": [
            {
                "id": entry.id,
                "period_start": run.period_start.isoformat(),
                "period_end": run.period_end.isoformat(),
                "gross": entry.gross,
                "net": entry.net,
                "status": entry.status,
                "run_status": run.status,
            }
            for entry, run in rows
        ],
        "gross_total": round(sum(entry.gross for entry, _ in rows), 2),
        "net_total": round(sum(entry.net for entry, _ in rows), 2),
    }


@router.get("/self-service/team-overview")
def self_service_team_overview(user=Depends(current_user), db=Depends(get_db)):
    manager = db.scalar(
        select(m.Employee).where(m.Employee.user_id == user.id, m.Employee.organization_id == org_id(user))
    )
    if not manager:
        raise HTTPException(404, "Employee profile not found")
    rows = db.scalars(
        select(m.Employee)
        .where(m.Employee.organization_id == org_id(user), m.Employee.manager_id == manager.id)
        .order_by(m.Employee.employee_number)
    ).all()
    return {
        "manager_id": manager.id,
        "items": [
            {
                "id": row.id,
                "employee_number": row.employee_number,
                "status": row.status,
                "employment_type": row.employment_type,
                "joined_at": row.joined_at.isoformat() if row.joined_at else None,
            }
            for row in rows
        ],
    }


@router.get("/release-workflow/employees")
def release_workflow_employees(user=Depends(require_permission("employees.read")), db=Depends(get_db)):
    """List local employees available for manager release/reassignment."""
    organization_id = org_id(user)
    rows = db.scalars(
        select(m.Employee)
        .where(m.Employee.organization_id == organization_id, m.Employee.status.in_(["ACTIVE", "ONBOARDING"]))
        .order_by(m.Employee.employee_number)
    ).all()
    return {
        "items": [
            {
                "id": row.id,
                "employee_number": row.employee_number,
                "name": row.profile.get("full_name", "") if row.profile else "",
                "manager_id": row.manager_id,
                "status": row.status,
                "profile": row.profile or {},
            }
            for row in rows
        ]
    }


@router.post("/release-workflow/release")
def release_workflow_release(data: dict, user=Depends(require_permission("employees.manage")), db=Depends(get_db)):
    """Release selected employees from their current reporting manager."""
    employee_ids = data.get("employee_ids") or ([data.get("employee_id")] if data.get("employee_id") else [])
    if not employee_ids:
        raise HTTPException(422, "employee_ids is required")
    organization_id = org_id(user)
    rows = db.scalars(
        select(m.Employee).where(
            m.Employee.organization_id == organization_id,
            employee_scope_predicate(db, user),
            m.Employee.id.in_(employee_ids),
        )
    ).all()
    if len(rows) != len(set(employee_ids)):
        raise HTTPException(404, "One or more employees were not found")
    for row in rows:
        previous_manager = row.manager_id
        row.manager_id = None
        audit(db, user.id, "employee.reporting_line.released", row.id, previous_manager_id=previous_manager)
    db.commit()
    return {"released": [row.id for row in rows], "count": len(rows), "local_only": True}


@router.post("/release-workflow/assign")
def release_workflow_assign(data: dict, user=Depends(require_permission("employees.manage")), db=Depends(get_db)):
    """Assign selected employees to an organization-scoped manager."""
    employee_ids = data.get("employee_ids") or ([data.get("employee_id")] if data.get("employee_id") else [])
    manager_id = data.get("manager_id")
    if not employee_ids or not manager_id:
        raise HTTPException(422, "employee_ids and manager_id are required")
    organization_id = org_id(user)
    manager = db.scalar(
        select(m.Employee).where(m.Employee.id == manager_id, m.Employee.organization_id == organization_id)
    )
    if not manager:
        raise HTTPException(404, "Manager was not found")
    rows = db.scalars(
        select(m.Employee).where(
            m.Employee.organization_id == organization_id,
            employee_scope_predicate(db, user),
            m.Employee.id.in_(employee_ids),
        )
    ).all()
    if len(rows) != len(set(employee_ids)):
        raise HTTPException(404, "One or more employees were not found")
    if manager.id in {row.id for row in rows}:
        raise HTTPException(422, "An employee cannot manage themself")
    for row in rows:
        validate_reporting_line(db, organization_id, row.id, manager.id)
    for row in rows:
        previous_manager = row.manager_id
        row.manager_id = manager.id
        audit(
            db,
            user.id,
            "employee.reporting_line.assigned",
            row.id,
            manager_id=manager.id,
            previous_manager_id=previous_manager,
        )
    db.commit()
    return {"assigned": [row.id for row in rows], "manager_id": manager.id, "count": len(rows), "local_only": True}


@router.get("/self-service/team-reportees")
def self_service_team_reportees(user=Depends(current_user), db=Depends(get_db)):
    manager = db.scalar(
        select(m.Employee).where(m.Employee.user_id == user.id, m.Employee.organization_id == org_id(user))
    )
    if not manager:
        raise HTTPException(404, "Employee profile not found")
    rows = db.scalars(
        select(m.Employee)
        .where(m.Employee.organization_id == org_id(user), m.Employee.manager_id == manager.id)
        .order_by(m.Employee.employee_number)
    ).all()
    return {
        "manager_id": manager.id,
        "items": [
            {"id": row.id, "employee_number": row.employee_number, "status": row.status, "profile": row.profile or {}}
            for row in rows
        ],
    }


@router.get("/self-service/new-joinees")
def self_service_new_joinees(user=Depends(current_user), db=Depends(get_db)):
    employee = db.scalar(
        select(m.Employee).where(m.Employee.user_id == user.id, m.Employee.organization_id == org_id(user))
    )
    if not employee:
        raise HTTPException(404, "Employee profile not found")
    rows = db.scalars(
        select(m.Employee)
        .where(m.Employee.organization_id == org_id(user), m.Employee.joined_at.is_not(None))
        .order_by(m.Employee.joined_at.desc())
        .limit(20)
    ).all()
    # New-joiner announcements are organization-wide, but employee profile
    # JSON can contain bank, family, identity, or emergency information.
    return {
        "items": [
            {
                "id": row.id,
                "employee_number": row.employee_number,
                "status": row.status,
                "joined_at": row.joined_at.isoformat(),
            }
            for row in rows
        ]
    }


@router.get("/self-service/team-attendance-review")
def self_service_team_attendance_review(user=Depends(current_user), db=Depends(get_db)):
    manager = db.scalar(
        select(m.Employee).where(m.Employee.user_id == user.id, m.Employee.organization_id == org_id(user))
    )
    if not manager:
        raise HTTPException(404, "Employee profile not found")
    reportees = db.scalars(
        select(m.Employee).where(m.Employee.organization_id == org_id(user), m.Employee.manager_id == manager.id)
    ).all()
    ids = [row.id for row in reportees]
    attendance = (
        db.scalars(
            select(m.AttendanceRecord)
            .where(m.AttendanceRecord.employee_id.in_(ids))
            .order_by(m.AttendanceRecord.work_date.desc())
            .limit(100)
        ).all()
        if ids
        else []
    )
    leave_rows = (
        db.scalars(
            select(m.LeaveRequest)
            .where(m.LeaveRequest.employee_id.in_(ids), m.LeaveRequest.status == "APPROVED")
            .order_by(m.LeaveRequest.start_date.desc())
            .limit(100)
        ).all()
        if ids
        else []
    )
    numbers = {row.id: row.employee_number for row in reportees}
    return {
        "attendance": [
            {
                "id": row.id,
                "employee_id": row.employee_id,
                "employee_number": numbers.get(row.employee_id),
                "work_date": row.work_date.isoformat(),
                "status": row.status,
                "hours": row.hours,
            }
            for row in attendance
        ],
        "approved_leave": [
            {
                "id": row.id,
                "employee_id": row.employee_id,
                "employee_number": numbers.get(row.employee_id),
                "start_date": row.start_date.isoformat(),
                "end_date": row.end_date.isoformat(),
                "days": row.days,
            }
            for row in leave_rows
        ],
    }


@router.get("/self-service/birthday-wishes")
def self_service_birthday_wishes(user=Depends(current_user), db=Depends(get_db)):
    employee = db.scalar(
        select(m.Employee).where(m.Employee.user_id == user.id, m.Employee.organization_id == org_id(user))
    )
    if not employee:
        raise HTTPException(404, "Employee profile not found")
    rows = db.scalars(
        select(m.Employee).where(m.Employee.organization_id == org_id(user), m.Employee.id != employee.id)
    ).all()
    items = []
    for row in rows:
        birthday = (row.profile or {}).get("birthday")
        if birthday:
            items.append(
                {
                    "employee_id": row.id,
                    "employee_number": row.employee_number,
                    "birthday": birthday,
                    "wishes": (row.profile or {}).get("birthday_wishes", []),
                }
            )
    return {"items": items}


@router.get("/leave/encashments")
def leave_encashments(
    employee_id: str | None = None, user=Depends(require_permission("leave.read")), db=Depends(get_db)
):
    query = (
        select(m.LeaveEncashment)
        .where(m.LeaveEncashment.organization_id == org_id(user))
        .order_by(m.LeaveEncashment.created_at.desc())
    )
    if employee_id:
        query = query.where(m.LeaveEncashment.employee_id == employee_id)
    rows = db.scalars(query).all()
    return {
        "items": [
            {
                "id": row.id,
                "employee_id": row.employee_id,
                "policy_id": row.policy_id,
                "leave_year": row.leave_year,
                "days": row.days,
                "daily_rate": row.daily_rate,
                "amount": row.amount,
                "status": row.status,
                "decision_note": row.decision_note,
            }
            for row in rows
        ]
    }


@router.post("/leave/encashments", status_code=201)
def request_leave_encashment(data: dict, user=Depends(require_permission("leave.manage")), db=Depends(get_db)):
    employee = employee_for(db, user, str(data.get("employee_id") or ""))
    policy = db.scalar(
        select(m.LeavePolicy).where(
            m.LeavePolicy.id == data.get("policy_id"), m.LeavePolicy.organization_id == org_id(user)
        )
    )
    if not policy:
        raise HTTPException(404, "Leave policy not found")
    try:
        days, daily_rate, leave_year = (
            float(data.get("days")),
            float(data.get("daily_rate", 0)),
            int(data.get("leave_year")),
        )
    except (TypeError, ValueError):
        raise HTTPException(422, "days, daily_rate, and leave_year are required") from None
    if days <= 0 or daily_rate < 0 or leave_year < 2000:
        raise HTTPException(422, "Invalid encashment values")
    row = m.LeaveEncashment(
        organization_id=org_id(user),
        employee_id=employee.id,
        policy_id=policy.id,
        leave_year=leave_year,
        days=days,
        daily_rate=daily_rate,
        amount=round(days * daily_rate, 2),
    )
    db.add(row)
    audit(db, user.id, "leave.encashment.requested", row.id, employee_id=employee.id, amount=row.amount)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "employee_id": row.employee_id, "days": row.days, "amount": row.amount, "status": row.status}


@router.post("/leave/encashments/{encashment_id}/decision")
def decide_leave_encashment(
    encashment_id: str,
    data: s.StatusDecisionInput,
    user=Depends(require_permission("leave.manage")),
    db=Depends(get_db),
):
    row = db.scalar(
        select(m.LeaveEncashment).where(
            m.LeaveEncashment.id == encashment_id, m.LeaveEncashment.organization_id == org_id(user)
        )
    )
    if not row:
        raise HTTPException(404, "Leave encashment not found")
    if row.status != "PENDING":
        raise HTTPException(409, "Leave encashment was already decided")
    row.status, row.decided_by, row.decision_note = data.decision, user.id, data.note
    audit(db, user.id, "leave.encashment.decided", row.id, decision=data.decision, employee_id=row.employee_id)
    db.commit()
    return {"id": row.id, "status": row.status, "amount": row.amount, "decision_note": row.decision_note}


@router.post("/self-service/birthday-wishes/{employee_id}", status_code=201)
def send_birthday_wish(employee_id: str, data: s.BirthdayWishInput, user=Depends(current_user), db=Depends(get_db)):
    sender = db.scalar(
        select(m.Employee).where(m.Employee.user_id == user.id, m.Employee.organization_id == org_id(user))
    )
    recipient = db.scalar(
        select(m.Employee).where(m.Employee.id == employee_id, m.Employee.organization_id == org_id(user))
    )
    if not sender or not recipient:
        raise HTTPException(404, "Employee profile not found")
    wishes = list((recipient.profile or {}).get("birthday_wishes", []))
    wish = {"from_employee_id": sender.id, "message": data.message, "sent_at": m.utcnow().isoformat()}
    wishes.append(wish)
    recipient.profile = {**(recipient.profile or {}), "birthday_wishes": wishes}
    audit(db, user.id, "employee.birthday_wish.sent", recipient.id, sender_employee_id=sender.id)
    db.commit()
    return {"employee_id": recipient.id, "wish": wish}


@router.get("/self-service/celebrations")
def self_service_celebrations(user=Depends(current_user), db=Depends(get_db)):
    employee = db.scalar(
        select(m.Employee).where(m.Employee.user_id == user.id, m.Employee.organization_id == org_id(user))
    )
    if not employee:
        raise HTTPException(404, "Employee profile not found")
    items = []
    for row in db.scalars(
        select(m.Employee).where(m.Employee.organization_id == org_id(user), m.Employee.id != employee.id)
    ).all():
        profile = row.profile or {}
        if profile.get("birthday"):
            items.append(
                {
                    "employee_id": row.id,
                    "employee_number": row.employee_number,
                    "event_type": "BIRTHDAY",
                    "event_date": profile["birthday"],
                    "wishes": profile.get("birthday_wishes", []),
                }
            )
        if row.joined_at:
            items.append(
                {
                    "employee_id": row.id,
                    "employee_number": row.employee_number,
                    "event_type": "WORK_ANNIVERSARY",
                    "event_date": row.joined_at.isoformat(),
                    "wishes": profile.get("anniversary_wishes", []),
                }
            )
    return {"items": items}


@router.post("/self-service/celebrations/{event_type}/{employee_id}/wish", status_code=201)
def send_celebration_wish(
    event_type: str, employee_id: str, data: s.BirthdayWishInput, user=Depends(current_user), db=Depends(get_db)
):
    if event_type not in {"BIRTHDAY", "WORK_ANNIVERSARY"}:
        raise HTTPException(422, "Invalid celebration type")
    sender = db.scalar(
        select(m.Employee).where(m.Employee.user_id == user.id, m.Employee.organization_id == org_id(user))
    )
    recipient = db.scalar(
        select(m.Employee).where(m.Employee.id == employee_id, m.Employee.organization_id == org_id(user))
    )
    if not sender or not recipient:
        raise HTTPException(404, "Employee profile not found")
    key = "birthday_wishes" if event_type == "BIRTHDAY" else "anniversary_wishes"
    wishes = list((recipient.profile or {}).get(key, []))
    wish = {"from_employee_id": sender.id, "message": data.message, "sent_at": m.utcnow().isoformat()}
    wishes.append(wish)
    recipient.profile = {**(recipient.profile or {}), key: wishes}
    audit(db, user.id, "employee.celebration_wish.sent", recipient.id, event_type=event_type)
    db.commit()
    return {"employee_id": recipient.id, "event_type": event_type, "wish": wish}


@router.post("/self-service/exit", status_code=201)
def self_service_exit(data: s.ExitCaseInput, user=Depends(current_user), db=Depends(get_db)):
    employee = db.scalar(
        select(m.Employee).where(m.Employee.user_id == user.id, m.Employee.organization_id == org_id(user))
    )
    if not employee:
        raise HTTPException(404, "No employee profile is linked to this account")
    if employee.status in {"EXITED", "EXIT_PENDING"}:
        raise HTTPException(409, "An exit request is already active for this employee")
    values = data.model_dump()
    values["checklist"] = {**values["checklist"], "previous_employee_status": employee.status}
    case = m.ExitCase(employee_id=employee.id, requested_at=m.utcnow(), **values)
    employee.status = "EXIT_PENDING"
    user.employee_status = "EXIT_PENDING"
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
    if db.scalar(
        select(m.PerformanceReview.id).where(
            m.PerformanceReview.employee_id == employee_id, m.PerformanceReview.cycle_id == cycle_id
        )
    ):
        raise HTTPException(409, "An employee review already exists for this cycle")
    if data.status == "ACKNOWLEDGED" and data.rating is None:
        raise HTTPException(422, "A rating is required before acknowledging a review")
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


@router.get("/employees/{employee_id}/performance/calendar")
def employee_performance_calendar(
    employee_id: str, user=Depends(require_permission("performance.manage")), db=Depends(get_db)
):
    employee_for(db, user, employee_id)
    rows = db.execute(
        select(m.PerformanceReview, m.PerformanceCycle)
        .join(m.PerformanceCycle, m.PerformanceCycle.id == m.PerformanceReview.cycle_id)
        .where(m.PerformanceReview.employee_id == employee_id)
        .order_by(m.PerformanceCycle.starts_at)
    ).all()
    return {
        "items": [
            {
                "review_id": review.id,
                "cycle_id": cycle.id,
                "cycle_name": cycle.name,
                "starts_at": cycle.starts_at.isoformat(),
                "ends_at": cycle.ends_at.isoformat(),
                "status": review.status,
            }
            for review, cycle in rows
        ]
    }


@router.get("/employees/{employee_id}/performance/kpi-kra")
def employee_performance_kpi_kra(
    employee_id: str,
    cycle_id: str | None = None,
    user=Depends(require_permission("performance.manage")),
    db=Depends(get_db),
):
    employee_for(db, user, employee_id)
    query = select(m.PerformanceReview).where(m.PerformanceReview.employee_id == employee_id)
    if cycle_id:
        query = query.where(m.PerformanceReview.cycle_id == cycle_id)
    rows = db.scalars(query.order_by(m.PerformanceReview.created_at.desc())).all()
    return {
        "items": [
            {
                "review_id": row.id,
                "cycle_id": row.cycle_id,
                "goals": row.goals or {},
                "rating": row.rating,
                "status": row.status,
            }
            for row in rows
        ]
    }


@router.get("/performance/reviewer-calendar")
def reviewer_performance_calendar(user=Depends(require_permission("performance.manage")), db=Depends(get_db)):
    rows = db.execute(
        select(m.PerformanceReview, m.PerformanceCycle, m.Employee)
        .join(m.PerformanceCycle, m.PerformanceCycle.id == m.PerformanceReview.cycle_id)
        .join(m.Employee, m.Employee.id == m.PerformanceReview.employee_id)
        .where(m.PerformanceReview.reviewer_id == user.id, m.Employee.organization_id == org_id(user))
        .order_by(m.PerformanceCycle.starts_at)
    ).all()
    return {
        "items": [
            {
                "review_id": review.id,
                "employee_id": employee.id,
                "employee_number": employee.employee_number,
                "cycle_id": cycle.id,
                "cycle_name": cycle.name,
                "starts_at": cycle.starts_at.isoformat(),
                "ends_at": cycle.ends_at.isoformat(),
                "status": review.status,
                "rating": review.rating,
            }
            for review, cycle, employee in rows
        ]
    }


@router.get("/performance/rating-list")
def performance_rating_list(user=Depends(require_permission("performance.manage"))):
    """Return the local, bounded rating scale used by PMS reviews."""
    return {
        "items": [
            {"value": value, "label": label}
            for value, label in (
                (1, "Needs improvement"),
                (2, "Developing"),
                (3, "Meets expectations"),
                (4, "Exceeds expectations"),
                (5, "Outstanding"),
            )
        ]
    }


@router.post("/self-service/performance/{review_id}/submit")
def submit_self_service_performance(
    review_id: str, data: s.PerformanceReviewInput, user=Depends(current_user), db=Depends(get_db)
):
    employee = db.scalar(
        select(m.Employee).where(m.Employee.user_id == user.id, m.Employee.organization_id == org_id(user))
    )
    if not employee:
        raise HTTPException(404, "Performance review not found")
    review = db.scalar(
        select(m.PerformanceReview).where(
            m.PerformanceReview.id == review_id, m.PerformanceReview.employee_id == employee.id
        )
    )
    if not employee or not review:
        raise HTTPException(404, "Performance review not found")
    if review.status not in {"DRAFT", "SUBMITTED"}:
        raise HTTPException(409, "Performance review is no longer editable")
    review.goals, review.rating, review.status = data.goals, data.rating, "SUBMITTED"
    audit(db, user.id, "employee.performance.self_submitted", review.id, employee_id=employee.id)
    db.commit()
    return {"id": review.id, "status": review.status, "rating": review.rating, "goals": review.goals}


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


@router.post("/performance/reviews/{review_id}/reviewer-submit")
def reviewer_submit_performance(
    review_id: str,
    data: s.PerformanceReviewInput,
    user=Depends(require_permission("performance.manage")),
    db=Depends(get_db),
):
    review = db.get(m.PerformanceReview, review_id)
    if not review or review.reviewer_id != user.id:
        raise HTTPException(404, "Assigned performance review not found")
    employee_for(db, user, review.employee_id)
    if review.status not in {"SUBMITTED", "DRAFT"}:
        raise HTTPException(409, "Performance review is no longer available for reviewer submission")
    if data.rating is None:
        raise HTTPException(422, "A reviewer rating is required")
    review.goals, review.rating, review.status = data.goals, data.rating, "ACKNOWLEDGED"
    audit(db, user.id, "performance.reviewer.submitted", review.id, employee_id=review.employee_id, rating=data.rating)
    db.commit()
    return {"id": review.id, "status": review.status, "rating": review.rating, "goals": review.goals}


@router.post("/employees/{employee_id}/exit", status_code=201)
def open_exit(
    employee_id: str, data: s.ExitCaseInput, user=Depends(require_permission("exit.manage")), db=Depends(get_db)
):
    employee = employee_for(db, user, employee_id)
    if employee.status in {"EXITED", "EXIT_PENDING"}:
        raise HTTPException(409, "Employee has exited or already has an active exit request")
    values = data.model_dump()
    values["checklist"] = {**values["checklist"], "previous_employee_status": employee.status}
    case = m.ExitCase(employee_id=employee_id, requested_at=m.utcnow(), **values)
    employee.status = "EXIT_PENDING"
    linked_user = db.get(m.User, employee.user_id)
    if linked_user:
        linked_user.employee_status = employee.status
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


@router.get("/exit-cases/report")
def exit_cases_report(user=Depends(require_permission("exit.manage")), db=Depends(get_db)):
    rows = db.execute(
        select(m.ExitCase, m.Employee.employee_number)
        .join(m.Employee, m.Employee.id == m.ExitCase.employee_id)
        .where(m.Employee.organization_id == org_id(user))
        .order_by(m.ExitCase.created_at.desc())
    ).all()
    items = []
    for case, employee_number in rows:
        checklist = case.checklist or {}
        items.append(
            {
                "id": case.id,
                "employee_id": case.employee_id,
                "employee_number": employee_number,
                "status": case.status,
                "requested_at": case.requested_at.isoformat(),
                "last_working_day": case.last_working_day.isoformat() if case.last_working_day else None,
                "checklist": checklist,
                "checklist_items": sum(len(value) for value in checklist.values() if isinstance(value, dict)),
                "settlement": case.settlement or {},
                "relieving_letter_released": bool(checklist.get("relieving_letter")),
            }
        )
    return {
        "items": items,
        "summary": {
            "total": len(items),
            "by_status": {
                status: sum(item["status"] == status for item in items) for status in {item["status"] for item in items}
            },
            "settled": sum(bool(item["settlement"]) for item in items),
            "relieving_letters": sum(item["relieving_letter_released"] for item in items),
        },
    }


@router.get("/separation/checklists")
def separation_checklists(user=Depends(require_permission("exit.manage")), db=Depends(get_db)):
    org = db.get(m.Organization, org_id(user))
    config = (org.org_metadata or {}).get("separation_checklists", {}) if org else {}
    return {
        "manager": config.get("manager", []),
        "department": config.get("department", []),
        "triggers": config.get("triggers", {}),
    }


@router.get("/separation/notice-period")
def separation_notice_period(employee_id: str, user=Depends(require_permission("exit.read")), db=Depends(get_db)):
    employee = employee_for(db, user, employee_id)
    profile = employee.profile or {}
    return {
        "employee_id": employee.id,
        "notice_period_days": int(profile.get("notice_period_days", 30)),
        "last_working_day": profile.get("last_working_day"),
        "local_only": True,
    }


@router.get("/separation/approvals")
def separation_approvals(user=Depends(require_permission("exit.manage")), db=Depends(get_db)):
    rows = db.scalars(
        select(m.ExitCase)
        .join(m.Employee, m.Employee.id == m.ExitCase.employee_id)
        .where(m.Employee.organization_id == org_id(user), m.ExitCase.status.in_(["PENDING", "APPROVED"]))
        .order_by(m.ExitCase.requested_at.desc())
    ).all()
    return {
        "items": [
            {
                "id": row.id,
                "employee_id": row.employee_id,
                "status": row.status,
                "requested_at": row.requested_at.isoformat(),
                "last_working_day": row.last_working_day.isoformat() if row.last_working_day else None,
                "checklist": row.checklist or {},
            }
            for row in rows
        ],
        "local_only": True,
    }


@router.put("/separation/checklists/{checklist_type}")
def save_separation_checklist(
    checklist_type: str, data: dict, user=Depends(require_permission("exit.manage")), db=Depends(get_db)
):
    if checklist_type not in {"manager", "department"}:
        raise HTTPException(422, "Checklist type must be manager or department")
    items = data.get("items")
    if not isinstance(items, list) or not all(
        isinstance(item, dict) and item.get("code") and item.get("label") for item in items
    ):
        raise HTTPException(422, "items must contain checklist objects with code and label")
    org = db.get(m.Organization, org_id(user))
    config = dict((org.org_metadata or {}).get("separation_checklists", {}))
    config[checklist_type] = items
    org.org_metadata = {**(org.org_metadata or {}), "separation_checklists": config}
    audit(db, user.id, "separation.checklist.saved", org.id, checklist_type=checklist_type, count=len(items))
    db.commit()
    return {"type": checklist_type, "items": items}


@router.put("/separation/checklist-triggers")
def save_separation_checklist_triggers(data: dict, user=Depends(require_permission("exit.manage")), db=Depends(get_db)):
    triggers = data.get("triggers")
    if not isinstance(triggers, dict):
        raise HTTPException(422, "triggers must be an object")
    org = db.get(m.Organization, org_id(user))
    config = dict((org.org_metadata or {}).get("separation_checklists", {}))
    config["triggers"] = triggers
    org.org_metadata = {**(org.org_metadata or {}), "separation_checklists": config}
    audit(db, user.id, "separation.checklist_triggers.saved", org.id)
    db.commit()
    return {"triggers": triggers}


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
    employee.status = (
        "ONBOARDING" if (case.checklist or {}).get("previous_employee_status") == "ONBOARDING" else "ACTIVE"
    )
    linked_user = db.get(m.User, employee.user_id)
    if linked_user:
        linked_user.employee_status = employee.status
    cancel_pending_approvals(db, "EXIT_CASE", case.id, user.id, "Exit withdrawn")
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
    if scan_error := scan_upload(content, data.file_name):
        raise HTTPException(422, f"Document rejected by the security scanner: {scan_error}")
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
    db.flush()
    storage_manifest.register(
        db,
        key,
        content,
        user_id=user.id,
        organization_id=org_id(user),
        owner_type="ORGANIZATION",
        owner_id=org_id(user),
        source_type="EMPLOYEE_DOCUMENT",
        source_id=doc.id,
        document_category=data.document_type,
        retention_category="employee_documents",
    )
    audit(db, user.id, "employee.onboarding.document_uploaded", doc.id, employee_id=employee_id)
    db.commit()
    db.refresh(doc)
    return {"id": doc.id, "status": doc.status, "document_type": doc.document_type, "storage_key": key}


@router.post("/employees/{employee_id}/documents/upload", status_code=201)
def upload_employee_document(
    employee_id: str,
    data: s.OnboardingDocumentUploadInput,
    user=Depends(require_permission("documents.manage")),
    db=Depends(get_db),
):
    """Upload an employee document into the encrypted local/private storage boundary."""
    return upload_onboarding_document(employee_id, data, user, db)


@router.post("/employees/{employee_id}/documents/bulk-upload", status_code=201)
def upload_employee_documents_bulk(
    employee_id: str,
    data: s.OnboardingDocumentUploadInput,
    user=Depends(require_permission("documents.manage")),
    db=Depends(get_db),
):
    """Extract a ZIP into local private storage and create pending document records."""
    employee_for(db, user, employee_id)
    try:
        archive = base64.b64decode(data.base64_data, validate=True)
        zip_file = zipfile.ZipFile(io.BytesIO(archive))
    except (ValueError, binascii.Error, zipfile.BadZipFile) as error:
        raise HTTPException(422, "base64_data must contain a valid ZIP archive") from error
    entries = [entry for entry in zip_file.infolist() if not entry.is_dir()]
    if not entries or len(entries) > 50:
        raise HTTPException(422, "ZIP must contain between 1 and 50 files")
    max_bytes = settings().max_upload_mb * 1024 * 1024
    extracted = []
    for entry in entries:
        file_name = entry.filename.replace("\\", "/").rsplit("/", 1)[-1]
        if not file_name or file_name in {".", ".."} or entry.file_size > max_bytes:
            raise HTTPException(422, "ZIP contains an invalid or oversized file")
        content = zip_file.read(entry)
        if scan_error := scan_upload(content, file_name):
            raise HTTPException(422, f"ZIP entry rejected by the security scanner: {scan_error}")
        extracted.append((file_name, content))
    created = []
    for file_name, content in extracted:
        key = f"employee-{employee_id}-bulk-{uuid4().hex}-{file_name}"
        storage.put(key, content)
        doc = m.EmployeeDocument(
            employee_id=employee_id,
            organization_id=org_id(user),
            document_type=data.document_type,
            storage_key=key,
            expires_at=data.expires_at,
            metadata_json={"original_file_name": file_name, "source": "BULK_UPLOAD"},
        )
        db.add(doc)
        db.flush()
        storage_manifest.register(
            db,
            key,
            content,
            user_id=user.id,
            organization_id=org_id(user),
            owner_type="ORGANIZATION",
            owner_id=org_id(user),
            source_type="EMPLOYEE_DOCUMENT",
            source_id=doc.id,
            document_category=data.document_type,
            retention_category="employee_documents",
        )
        created.append({"id": doc.id, "file_name": file_name, "status": doc.status})
    audit(db, user.id, "employee.documents.bulk_uploaded", employee_id, employee_id=employee_id, count=len(created))
    db.commit()
    return {"items": created, "count": len(created)}


@router.get("/employees/{employee_id}/documents/{document_id}/download")
def download_employee_document(
    employee_id: str, document_id: str, user=Depends(require_permission("documents.read")), db=Depends(get_db)
):
    employee_for(db, user, employee_id)
    doc = db.scalar(
        select(m.EmployeeDocument).where(
            m.EmployeeDocument.id == document_id,
            m.EmployeeDocument.employee_id == employee_id,
            m.EmployeeDocument.organization_id == org_id(user),
        )
    )
    if not doc:
        raise HTTPException(404, "Employee document not found")
    try:
        content = storage.get(doc.storage_key)
    except (FileNotFoundError, ValueError):
        raise HTTPException(404, "Document content not found") from None
    file_name = (doc.metadata_json or {}).get("original_file_name", doc.storage_key)
    return Response(
        content=content,
        media_type="application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{file_name}"'},
    )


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


@router.get("/document-center")
def document_center(user=Depends(require_permission("documents.read")), db=Depends(get_db)):
    """Document-center listing compatible with the HR document administration view."""
    return compliance(user, db)


@router.delete("/documents/{document_id}")
def delete_document(document_id: str, user=Depends(require_permission("documents.manage")), db=Depends(get_db)):
    document = db.get(m.EmployeeDocument, document_id)
    if not document or document.organization_id != org_id(user):
        raise HTTPException(404, "Employee document not found")
    cleanup = storage_cleanup.enqueue(db, document.storage_key, "employee_document_deleted")
    db.delete(document)
    audit(db, user.id, "employee.document.deleted", document_id, employee_id=document.employee_id)
    db.commit()
    # The database record is removed immediately, while the private object is
    # deleted durably by the local cleanup worker with retry/dead-letter state.
    return {"id": document_id, "status": "DELETED", "storage_cleanup_id": cleanup.id, "storage_cleanup": "QUEUED"}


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


@router.get("/compliance/todo")
def compliance_todo(user=Depends(require_permission("documents.read")), db=Depends(get_db)):
    """Build the local compliance ToDo list that replaces the legacy background activity job."""
    org = org_id(user)
    now = m.utcnow()
    documents = db.scalars(select(m.EmployeeDocument).where(m.EmployeeDocument.organization_id == org)).all()
    proofs = db.scalars(
        select(m.ItProofDocument).where(
            m.ItProofDocument.organization_id == org, m.ItProofDocument.status == "SUBMITTED"
        )
    ).all()
    approvals = db.scalars(
        select(m.ApprovalRequest).where(m.ApprovalRequest.organization_id == org, m.ApprovalRequest.status == "PENDING")
    ).all()
    items = []
    for row in documents:
        if row.status not in {"VERIFIED", "REJECTED"}:
            items.append(
                {"type": "DOCUMENT_REVIEW", "id": row.id, "employee_id": row.employee_id, "label": row.document_type}
            )
        elif row.expires_at and row.expires_at < now and row.status != "REJECTED":
            items.append(
                {"type": "DOCUMENT_EXPIRED", "id": row.id, "employee_id": row.employee_id, "label": row.document_type}
            )
    items.extend(
        {"type": "IT_PROOF_REVIEW", "id": row.id, "employee_id": row.employee_id, "label": row.component}
        for row in proofs
    )
    items.extend(
        {"type": "APPROVAL", "id": row.id, "employee_id": None, "label": row.request_type} for row in approvals
    )
    return {"items": items, "generated_at": now.isoformat()}


@router.post("/compliance/todo/jobs", status_code=202)
def start_compliance_todo_job(user=Depends(require_permission("documents.manage")), db=Depends(get_db)):
    """Queue a local worker scan equivalent to the legacy Compliance StartToDoJob endpoint."""
    task = m.Task(user_id=user.id, kind="compliance_todo", target_id=str(uuid4()), max_attempts=2)
    db.add(task)
    audit(db, user.id, "compliance.todo_job.started", task.id)
    db.commit()
    db.refresh(task)
    return {"job_id": task.id, "status": task.status}


@router.get("/compliance/todo/jobs/{job_id}")
def compliance_todo_job(job_id: str, user=Depends(require_permission("documents.read")), db=Depends(get_db)):
    task = db.scalar(
        select(m.Task).where(m.Task.id == job_id, m.Task.user_id == user.id, m.Task.kind == "compliance_todo")
    )
    if not task:
        raise HTTPException(404, "Compliance job not found")
    return {"job_id": task.id, "status": task.status, "error": task.error, "attempts": task.attempts}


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
    document.review_note = data.note
    document.metadata_json = {**(document.metadata_json or {}), "review_note": data.note}
    if document.onboarding_case_id:
        case = db.get(m.OnboardingCase, document.onboarding_case_id)
        item_key = {
            "IDENTITY": "IDENTITY_DOCUMENT",
            "EDUCATION": "EDUCATION_DOCUMENT",
            "EMPLOYMENT": "EMPLOYMENT_DOCUMENT",
            "BANK": "BANK_DETAILS",
            "TAX": "TAX_INFORMATION",
        }.get(document.document_type.upper())
        if case and item_key and item_key in (case.required_items or []):
            item_status = "ACCEPTED" if data.decision == "APPROVED" else "RESUBMISSION_REQUIRED"
            case.item_status = {**(case.item_status or {}), item_key: item_status}
            case.status = (
                "RESUBMISSION_REQUIRED"
                if item_status == "RESUBMISSION_REQUIRED"
                else "APPROVED"
                if onboarding_review_complete(case)
                else "UNDER_REVIEW"
            )
            case.reviewed_at = m.utcnow()
            case.reviewed_by = user.id
            db.add(
                m.CandidateOnboardingItemReview(
                    case_id=case.id,
                    item_key=item_key,
                    status=item_status,
                    note=data.note,
                    reviewer_user_id=user.id,
                )
            )
            notify(
                db,
                case.candidate_user_id,
                "Onboarding document reviewed",
                f"{item_key.replace('_', ' ').title()} was {item_status.replace('_', ' ').lower()}.",
                "/candidate/onboarding",
                "onboarding",
            )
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
def import_attendance(
    data: s.AttendanceBulkImportInput, user=Depends(require_permission("leave.manage")), db=Depends(get_db)
):
    organization_id = org_id(user)
    errors = []
    seen = set()
    normalized = []
    for index, raw in enumerate(data.rows, start=1):
        row = s.AttendanceInput.model_validate({key: value for key, value in raw.items() if key != "employee_id"})
        employee = db.scalar(
            select(m.Employee).where(m.Employee.id == raw["employee_id"], m.Employee.organization_id == organization_id)
        )
        day = row.work_date.replace(hour=0, minute=0, second=0, microsecond=0)
        key = (raw["employee_id"], day.date().isoformat())
        row_errors = []
        if not employee:
            row_errors.append("Employee does not belong to this organization")
        if key in seen:
            row_errors.append("Duplicate employee and work date in import")
        if db.scalar(
            select(m.AttendanceRecord.id).where(
                m.AttendanceRecord.employee_id == raw["employee_id"],
                m.AttendanceRecord.work_date >= day,
                m.AttendanceRecord.work_date < day + timedelta(days=1),
            )
        ):
            row_errors.append("Attendance already exists for this employee and work date")
        seen.add(key)
        if row_errors:
            errors.append({"row": index, "employee_id": raw["employee_id"], "errors": row_errors})
        normalized.append((raw["employee_id"], row))
    if errors or data.dry_run:
        return {
            "dry_run": data.dry_run,
            "total": len(data.rows),
            "valid": len(data.rows) - len(errors),
            "invalid": len(errors),
            "errors": errors,
        }
    items = []
    for employee_id, row in normalized:
        record = m.AttendanceRecord(employee_id=employee_id, **row.model_dump())
        db.add(record)
        db.flush()
        audit(db, user.id, "attendance.imported", record.id, employee_id=employee_id, status=record.status)
        items.append(
            {
                "id": record.id,
                "employee_id": employee_id,
                "work_date": record.work_date.isoformat(),
                "status": record.status,
            }
        )
    db.commit()
    return {"dry_run": False, "total": len(items), "valid": len(items), "invalid": 0, "items": items}


@router.get("/attendance/shifts")
def attendance_shifts(user=Depends(require_permission("leave.read")), db=Depends(get_db)):
    rows = db.scalars(
        select(m.WorkShift)
        .where(m.WorkShift.organization_id == org_id(user), m.WorkShift.active.is_(True))
        .order_by(m.WorkShift.name)
    ).all()
    return {
        "items": [
            {
                "id": row.id,
                "code": row.code,
                "name": row.name,
                "start_time": row.start_time,
                "end_time": row.end_time,
                "active": row.active,
            }
            for row in rows
        ]
    }


@router.post("/attendance/integrations/prohance")
def import_prohance_attendance(data: dict, user=Depends(require_permission("leave.manage")), db=Depends(get_db)):
    """Ingest a Prohance-style swipe payload into local attendance records."""
    rows = data.get("rows") if isinstance(data, dict) else None
    if not isinstance(rows, list) or not rows:
        raise HTTPException(422, "rows must be a non-empty list")
    return import_attendance(s.AttendanceBulkImportInput(rows=rows, dry_run=bool(data.get("dry_run", False))), user, db)


@router.get("/attendance/integrations/prohance/last-update")
def prohance_last_update(user=Depends(require_permission("leave.read")), db=Depends(get_db)):
    latest = db.scalar(
        select(func.max(m.AttendanceRecord.updated_at))
        .join(m.Employee, m.Employee.id == m.AttendanceRecord.employee_id)
        .where(m.Employee.organization_id == org_id(user))
    )
    return {"last_update": latest.isoformat() if latest else None}


@router.post("/attendance/shifts", status_code=201)
def create_attendance_shift(
    data: s.WorkShiftInput, user=Depends(require_permission("leave.manage")), db=Depends(get_db)
):
    if db.scalar(
        select(m.WorkShift.id).where(m.WorkShift.organization_id == org_id(user), m.WorkShift.code == data.code)
    ):
        raise HTTPException(409, "Shift code already exists")
    row = m.WorkShift(organization_id=org_id(user), **data.model_dump())
    db.add(row)
    audit(db, user.id, "attendance.shift.created", row.id, code=row.code)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "code": row.code, "name": row.name}


@router.delete("/attendance/shifts/{shift_id}")
def archive_attendance_shift(shift_id: str, user=Depends(require_permission("leave.manage")), db=Depends(get_db)):
    row = db.scalar(select(m.WorkShift).where(m.WorkShift.id == shift_id, m.WorkShift.organization_id == org_id(user)))
    if not row:
        raise HTTPException(404, "Shift not found")
    row.active = False
    audit(db, user.id, "attendance.shift.archived", row.id)
    db.commit()
    return {"id": row.id, "active": row.active}


@router.post("/attendance/shifts/assign", status_code=201)
def assign_attendance_shift(
    data: s.EmployeeShiftAssignmentInput, user=Depends(require_permission("leave.manage")), db=Depends(get_db)
):
    employee = employee_for(db, user, data.employee_id)
    shift = db.scalar(
        select(m.WorkShift).where(
            m.WorkShift.id == data.shift_id, m.WorkShift.organization_id == org_id(user), m.WorkShift.active.is_(True)
        )
    )
    if not shift:
        raise HTTPException(404, "Shift not found")
    row = m.EmployeeShiftAssignment(
        organization_id=org_id(user),
        employee_id=employee.id,
        shift_id=shift.id,
        effective_from=data.effective_from.astimezone().replace(tzinfo=None),
        effective_to=data.effective_to.astimezone().replace(tzinfo=None) if data.effective_to else None,
    )
    db.add(row)
    audit(db, user.id, "attendance.shift.assigned", row.id, employee_id=employee.id, shift_id=shift.id)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "employee_id": row.employee_id, "shift_id": row.shift_id, "active": row.active}


@router.get("/attendance/employees/{employee_id}/shifts")
def employee_shift_assignments(employee_id: str, user=Depends(require_permission("leave.read")), db=Depends(get_db)):
    employee_for(db, user, employee_id)
    rows = db.scalars(
        select(m.EmployeeShiftAssignment)
        .where(
            m.EmployeeShiftAssignment.employee_id == employee_id,
            m.EmployeeShiftAssignment.organization_id == org_id(user),
            m.EmployeeShiftAssignment.active.is_(True),
        )
        .order_by(m.EmployeeShiftAssignment.effective_from.desc())
    ).all()
    return {
        "employee_id": employee_id,
        "items": [
            {
                "id": row.id,
                "shift_id": row.shift_id,
                "effective_from": row.effective_from.isoformat(),
                "effective_to": row.effective_to.isoformat() if row.effective_to else None,
            }
            for row in rows
        ],
    }


@router.post("/attendance/shifts/copy", status_code=201)
def copy_employee_shifts(
    data: s.EmployeeShiftCopyInput, user=Depends(require_permission("leave.manage")), db=Depends(get_db)
):
    employee_for(db, user, data.source_employee_id)
    employee_for(db, user, data.target_employee_id)
    if data.source_employee_id == data.target_employee_id:
        raise HTTPException(422, "Source and target employees must differ")
    source = db.scalars(
        select(m.EmployeeShiftAssignment).where(
            m.EmployeeShiftAssignment.employee_id == data.source_employee_id,
            m.EmployeeShiftAssignment.organization_id == org_id(user),
            m.EmployeeShiftAssignment.active.is_(True),
        )
    ).all()
    if not source:
        raise HTTPException(404, "No active source shift assignments found")
    created = []
    for assignment in source:
        row = m.EmployeeShiftAssignment(
            organization_id=org_id(user),
            employee_id=data.target_employee_id,
            shift_id=assignment.shift_id,
            effective_from=data.effective_from.astimezone().replace(tzinfo=None),
            effective_to=assignment.effective_to,
        )
        db.add(row)
        db.flush()
        created.append(row.id)
    audit(
        db,
        user.id,
        "attendance.employee_shifts.copied",
        data.target_employee_id,
        source_employee_id=data.source_employee_id,
        count=len(created),
    )
    db.commit()
    return {"target_employee_id": data.target_employee_id, "created_ids": created}


@router.get("/attendance/shifts/{shift_id}/assignments")
def shift_assignments(shift_id: str, user=Depends(require_permission("leave.read")), db=Depends(get_db)):
    shift = db.scalar(
        select(m.WorkShift).where(m.WorkShift.id == shift_id, m.WorkShift.organization_id == org_id(user))
    )
    if not shift:
        raise HTTPException(404, "Shift not found")
    rows = db.scalars(
        select(m.EmployeeShiftAssignment).where(
            m.EmployeeShiftAssignment.shift_id == shift_id,
            m.EmployeeShiftAssignment.organization_id == org_id(user),
            m.EmployeeShiftAssignment.active.is_(True),
        )
    ).all()
    return {
        "shift_id": shift_id,
        "items": [
            {
                "id": row.id,
                "employee_id": row.employee_id,
                "effective_from": row.effective_from.isoformat(),
                "effective_to": row.effective_to.isoformat() if row.effective_to else None,
            }
            for row in rows
        ],
    }


@router.get("/attendance/production-plans")
def attendance_production_plans(user=Depends(require_permission("leave.read")), db=Depends(get_db)):
    """Expose local work shifts as production plans for ESS shift assignment compatibility."""
    rows = db.scalars(
        select(m.WorkShift)
        .where(m.WorkShift.organization_id == org_id(user), m.WorkShift.active.is_(True))
        .order_by(m.WorkShift.name)
    ).all()
    return {
        "items": [
            {
                "production_plan_id": row.id,
                "description": row.name,
                "code": row.code,
                "start_time": row.start_time,
                "end_time": row.end_time,
            }
            for row in rows
        ]
    }


@router.post("/attendance/production-plans", status_code=201)
def create_attendance_production_plan(
    data: s.WorkShiftInput, user=Depends(require_permission("leave.manage")), db=Depends(get_db)
):
    return create_attendance_shift(data, user, db)


@router.put("/attendance/production-plans/{plan_id}")
def update_attendance_production_plan(
    plan_id: str, data: s.WorkShiftInput, user=Depends(require_permission("leave.manage")), db=Depends(get_db)
):
    row = db.scalar(select(m.WorkShift).where(m.WorkShift.id == plan_id, m.WorkShift.organization_id == org_id(user)))
    if not row:
        raise HTTPException(404, "Production plan not found")
    duplicate = db.scalar(
        select(m.WorkShift.id).where(
            m.WorkShift.organization_id == org_id(user), m.WorkShift.code == data.code, m.WorkShift.id != row.id
        )
    )
    if duplicate:
        raise HTTPException(409, "Shift code already exists")
    row.code, row.name, row.start_time, row.end_time = data.code, data.name, data.start_time, data.end_time
    audit(db, user.id, "attendance.production_plan.updated", row.id)
    db.commit()
    return {"id": row.id, "code": row.code, "name": row.name, "start_time": row.start_time, "end_time": row.end_time}


@router.delete("/attendance/production-plans/{plan_id}")
def delete_attendance_production_plan(
    plan_id: str, user=Depends(require_permission("leave.manage")), db=Depends(get_db)
):
    return archive_attendance_shift(plan_id, user, db)


@router.get("/attendance/production-plans/{plan_id}/shifts")
def attendance_production_plan_shifts(plan_id: str, user=Depends(require_permission("leave.read")), db=Depends(get_db)):
    row = db.scalar(
        select(m.WorkShift).where(
            m.WorkShift.id == plan_id, m.WorkShift.organization_id == org_id(user), m.WorkShift.active.is_(True)
        )
    )
    if not row:
        raise HTTPException(404, "Production plan not found")
    return {
        "production_plan_id": row.id,
        "items": [{"shift_id": row.id, "shift_type": row.name, "start_time": row.start_time, "end_time": row.end_time}],
    }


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


@router.get("/employees/{employee_id}/attendance/calendar")
def employee_attendance_calendar(
    employee_id: str,
    from_date: datetime | None = None,
    to_date: datetime | None = None,
    user=Depends(require_permission("leave.read")),
    db=Depends(get_db),
):
    employee_for(db, user, employee_id)
    query = select(m.AttendanceRecord).where(m.AttendanceRecord.employee_id == employee_id)
    if from_date:
        query = query.where(m.AttendanceRecord.work_date >= from_date)
    if to_date:
        query = query.where(m.AttendanceRecord.work_date <= to_date)
    rows = db.scalars(query.order_by(m.AttendanceRecord.work_date)).all()
    return {
        "employee_id": employee_id,
        "from_date": from_date.isoformat() if from_date else None,
        "to_date": to_date.isoformat() if to_date else None,
        "items": [
            {
                "id": row.id,
                "work_date": row.work_date.isoformat(),
                "status": row.status,
                "hours": row.hours,
                "note": row.note,
            }
            for row in rows
        ],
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


@router.patch("/attendance/{attendance_id}")
def update_attendance(
    attendance_id: str,
    data: s.AttendanceUpdateInput,
    user=Depends(require_permission("leave.manage")),
    db=Depends(get_db),
):
    row = db.scalar(
        select(m.AttendanceRecord)
        .join(m.Employee, m.Employee.id == m.AttendanceRecord.employee_id)
        .where(m.AttendanceRecord.id == attendance_id, m.Employee.organization_id == org_id(user))
    )
    if not row:
        raise HTTPException(404, "Attendance record not found")
    before = {"status": row.status, "hours": row.hours, "note": row.note}
    row.status, row.hours, row.note = data.status, data.hours, data.note
    audit(
        db, user.id, "attendance.updated", row.id, employee_id=row.employee_id, before=before, after=data.model_dump()
    )
    db.commit()
    return {
        "id": row.id,
        "employee_id": row.employee_id,
        "work_date": row.work_date.isoformat(),
        "status": row.status,
        "hours": row.hours,
        "note": row.note,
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


@router.post("/attendance/geofence-errors", status_code=201)
def record_geofence_error(data: dict, user=Depends(current_user), db=Depends(get_db)):
    employee = db.scalar(
        select(m.Employee).where(m.Employee.user_id == user.id, m.Employee.organization_id == org_id(user))
    )
    if not employee:
        raise HTTPException(404, "Employee profile not found")
    detail = {
        "employee_id": employee.id,
        "latitude": data.get("latitude"),
        "longitude": data.get("longitude"),
        "message": data.get("message", "Outside permitted attendance area"),
        "at": data.get("at"),
    }
    row = m.Audit(user_id=user.id, action="attendance.geofence_error", target_id=employee.id, detail=detail)
    db.add(row)
    db.commit()
    return {"id": row.id, "status": "RECORDED", "detail": detail}


@router.get("/attendance/geofence-errors")
def geofence_errors(user=Depends(require_permission("leave.read")), db=Depends(get_db)):
    rows = db.scalars(
        select(m.Audit)
        .where(m.Audit.user_id == user.id, m.Audit.action == "attendance.geofence_error")
        .order_by(m.Audit.created_at.desc())
        .limit(100)
    ).all()
    return {
        "items": [
            {
                "id": row.id,
                "created_at": row.created_at.isoformat(),
                "employee_id": row.target_id,
                "detail": row.detail or {},
            }
            for row in rows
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
    run_id: str,
    data: s.StatusDecisionInput,
    user=Depends(require_organization_permission("payroll.manage")),
    db=Depends(get_db),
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
    pending_approval = db.scalar(
        select(m.ApprovalRequest).where(
            m.ApprovalRequest.target_type == "PAYROLL_RUN",
            m.ApprovalRequest.target_id == run.id,
            m.ApprovalRequest.organization_id == org_id(user),
            m.ApprovalRequest.status == "PENDING",
        )
    )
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
    if pending_approval and data.decision in {"APPROVED", "REJECTED"}:
        pending_approval.status = data.decision
        pending_approval.approver_id = user.id
        pending_approval.decision_note = data.note
        pending_approval.decided_at = m.utcnow()
    _record_payroll_state(run, data.decision, user.id, data.note)
    audit(db, user.id, "payroll.run.decided", run.id, decision=data.decision, note=data.note)
    db.commit()
    return {"id": run.id, "status": run.status, "totals": run.totals}


@router.post("/payroll/runs/{run_id}/reopen")
def reopen_payroll(
    run_id: str,
    data: dict,
    user=Depends(require_organization_permission("payroll.manage")),
    db=Depends(get_db),
):
    """Reopen an approved payroll only through an explicitly authorized HR/finance action."""
    run = db.scalar(
        select(m.PayrollRun)
        .where(m.PayrollRun.id == run_id, m.PayrollRun.organization_id == org_id(user))
        .with_for_update()
    )
    if not run:
        raise HTTPException(404, "Payroll run not found")
    if run.status not in {"APPROVED", "REJECTED"}:
        raise HTTPException(409, "Only approved or rejected payroll can be reopened")
    if run.status == "APPROVED" and not any(
        user_has_role(db, user.id, role) for role in {"company_admin", "hr_admin", "admin", "super_admin"}
    ):
        raise HTTPException(403, "Only HR or company administrators can reopen approved payroll")
    note = str(data.get("note") or "").strip()
    if len(note) < 5:
        raise HTTPException(422, "A reopen reason is required")
    _record_payroll_state(run, "REOPENED", user.id, note)
    run.status = "REOPENED"
    totals = dict(run.totals or {})
    totals["reopen_count"] = int(totals.get("reopen_count") or 0) + 1
    run.totals = totals
    audit(db, user.id, "payroll.run.reopened", run.id, note=note, reopen_count=totals["reopen_count"])
    db.commit()
    return {"id": run.id, "status": run.status, "totals": run.totals}


@router.post("/payroll/runs/{run_id}/property-action")
def payroll_property_action(
    run_id: str, data: dict, user=Depends(require_permission("payroll.manage")), db=Depends(get_db)
):
    """Apply a local payroll property lock/release marker."""
    run = db.scalar(
        select(m.PayrollRun)
        .where(m.PayrollRun.id == run_id, m.PayrollRun.organization_id == org_id(user))
        .with_for_update()
    )
    if not run:
        raise HTTPException(404, "Payroll run not found")
    action = str(data.get("action_type") or "").strip().upper()
    allowed = {
        "LOCK_PAYROLL",
        "RELEASE_INCOME_TAX",
        "RELEASE_PAYROLL",
        "LOCK_HR_INPUTS",
        "LOCK_CLAIM",
        "LOCK_REIMBURSEMENT_PAYROLL",
    }
    if action not in allowed:
        raise HTTPException(422, "Unsupported payroll property action")
    totals = dict(run.totals or {})
    properties = dict(totals.get("properties") or {})
    properties[action] = {
        "active": action.startswith("LOCK_"),
        "updated_by": user.id,
        "remarks": str(data.get("remarks") or ""),
        "updated_at": m.utcnow().isoformat(),
    }
    run.totals = {**totals, "properties": properties}
    audit(
        db, user.id, "payroll.run.property_action", run.id, action_type=action, remarks=str(data.get("remarks") or "")
    )
    db.commit()
    return {"id": run.id, "action_type": action, "property": properties[action], "local_only": True}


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
    if case.status in {"COMPLETED", "CANCELLED", "WITHDRAWN"}:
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
        employee.status = (
            "ONBOARDING" if (case.checklist or {}).get("previous_employee_status") == "ONBOARDING" else "ACTIVE"
        )
        cancel_pending_approvals(db, "EXIT_CASE", case.id, user.id, data.note)
    linked_user = db.get(m.User, employee.user_id)
    if linked_user:
        linked_user.employee_status = employee.status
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


@router.get("/exit-cases/{case_id}/final-settlement")
def get_final_settlement(case_id: str, user=Depends(require_permission("exit.manage")), db=Depends(get_db)):
    """Return the complete local F&F settlement record for an exit case."""
    case = db.get(m.ExitCase, case_id)
    if not case:
        raise HTTPException(404, "Exit case not found")
    employee = employee_for(db, user, case.employee_id)
    settlement = dict(case.settlement or {})
    return {
        "id": case.id,
        "employee_id": employee.id,
        "employee_number": employee.employee_number,
        "status": case.status,
        "settlement": settlement,
        "locked": bool(settlement.get("locked")),
    }


@router.put("/exit-cases/{case_id}/final-settlement")
def save_final_settlement(
    case_id: str, data: dict, user=Depends(require_permission("exit.manage")), db=Depends(get_db)
):
    """Persist detailed F&F components and recompute the auditable net amount locally."""
    case = db.get(m.ExitCase, case_id)
    if not case:
        raise HTTPException(404, "Exit case not found")
    employee_for(db, user, case.employee_id)
    settlement = dict(case.settlement or {})
    if settlement.get("locked"):
        raise HTTPException(409, "Final settlement is locked")
    numeric = {
        key: float(data.get(key) or 0)
        for key in ("final_salary", "leave_encashment", "reimbursements", "gratuity", "bonus", "notice_pay")
    }
    deductions = float(data.get("deductions") or 0)
    gross = sum(numeric.values())
    if deductions > gross:
        raise HTTPException(422, "Deductions cannot exceed the gross final settlement")
    settlement.update(
        numeric,
        deductions=deductions,
        gross=gross,
        net=gross - deductions,
        components=data.get("components") or {},
        notes=str(data.get("notes") or ""),
        updated_by=user.id,
        updated_at=m.utcnow().isoformat(),
    )
    case.settlement = settlement
    case.status = "SETTLEMENT_READY"
    audit(db, user.id, "employee.exit.final_settlement.saved", case.id, gross=gross, net=gross - deductions)
    db.commit()
    return {"id": case.id, "status": case.status, "settlement": settlement, "locked": False}


@router.post("/exit-cases/{case_id}/final-settlement/lock")
def lock_final_settlement(
    case_id: str, data: dict | None = None, user=Depends(require_permission("exit.manage")), db=Depends(get_db)
):
    """Lock or unlock detailed F&F data with an explicit local audit event."""
    case = db.get(m.ExitCase, case_id)
    if not case:
        raise HTTPException(404, "Exit case not found")
    employee_for(db, user, case.employee_id)
    settlement = dict(case.settlement or {})
    locked = bool((data or {}).get("locked", True))
    if locked and not settlement.get("net") and settlement.get("net") != 0:
        raise HTTPException(409, "Calculate final settlement before locking it")
    settlement.update(
        locked=locked,
        lock_note=str((data or {}).get("note") or ""),
        locked_by=user.id if locked else None,
        locked_at=m.utcnow().isoformat() if locked else None,
    )
    case.settlement = settlement
    audit(db, user.id, "employee.exit.final_settlement." + ("locked" if locked else "unlocked"), case.id)
    db.commit()
    return {"id": case.id, "status": case.status, "settlement": settlement, "locked": locked}


@router.get("/exit-cases/{case_id}/final-settlement/report")
def final_settlement_report(case_id: str, user=Depends(require_permission("exit.manage")), db=Depends(get_db)):
    """Return the local report payload used by the HR frontend/export layer."""
    result = get_final_settlement(case_id, user, db)
    result["report_type"] = "FINAL_AND_FULL_SETTLEMENT"
    result["local_only"] = True
    audit(db, user.id, "employee.exit.final_settlement.reported", case_id)
    db.commit()
    return result


@router.get("/employees/{employee_id}/career-transactions")
def employee_career_transactions(
    employee_id: str, user=Depends(require_permission("employees.read")), db=Depends(get_db)
):
    row = employee_for(db, user, employee_id)
    return {"employee_id": row.id, "items": (row.profile or {}).get("career_transactions", []), "local_only": True}


@router.post("/employees/{employee_id}/career-transactions", status_code=201)
def create_employee_career_transaction(
    employee_id: str, data: dict, user=Depends(require_permission("employees.manage")), db=Depends(get_db)
):
    row = employee_for(db, user, employee_id)
    profile = dict(row.profile or {})
    transaction = {
        "id": str(uuid4()),
        "type": str(data.get("type") or "CAREER"),
        "effective_at": data.get("effective_at"),
        "details": data.get("details") or {},
        "created_by": user.id,
        "created_at": datetime.utcnow().isoformat(),
    }
    profile["career_transactions"] = [*profile.get("career_transactions", []), transaction]
    row.profile = profile
    audit(db, user.id, "employee.career_transaction.created", transaction["id"], employee_id=employee_id)
    db.commit()
    return transaction


@router.put("/employees/{employee_id}/career-transactions/{transaction_id}")
def update_employee_career_transaction(
    employee_id: str,
    transaction_id: str,
    data: dict,
    user=Depends(require_permission("employees.manage")),
    db=Depends(get_db),
):
    row = employee_for(db, user, employee_id)
    profile = dict(row.profile or {})
    transactions = copy.deepcopy(profile.get("career_transactions", []))
    transaction = next((item for item in transactions if item.get("id") == transaction_id), None)
    if not transaction:
        raise HTTPException(404, "Career transaction not found")
    transaction.update(
        {
            "type": data.get("type", transaction.get("type")),
            "effective_at": data.get("effective_at", transaction.get("effective_at")),
            "details": data.get("details", transaction.get("details") or {}),
        }
    )
    profile["career_transactions"] = transactions
    row.profile = profile
    audit(db, user.id, "employee.career_transaction.updated", transaction_id, employee_id=employee_id)
    db.commit()
    return transaction


@router.delete("/employees/{employee_id}/career-transactions/{transaction_id}")
def delete_employee_career_transaction(
    employee_id: str, transaction_id: str, user=Depends(require_permission("employees.manage")), db=Depends(get_db)
):
    row = employee_for(db, user, employee_id)
    profile = dict(row.profile or {})
    original = profile.get("career_transactions", [])
    transactions = [item for item in original if item.get("id") != transaction_id]
    if len(transactions) == len(original):
        raise HTTPException(404, "Career transaction not found")
    profile["career_transactions"] = transactions
    row.profile = profile
    audit(db, user.id, "employee.career_transaction.deleted", transaction_id, employee_id=employee_id)
    db.commit()
    return {"id": transaction_id, "deleted": True, "local_only": True}


@router.get("/employees/{employee_id}/checklists/{checklist_type}")
def employee_checklist(
    employee_id: str, checklist_type: str, user=Depends(require_permission("employees.read")), db=Depends(get_db)
):
    row = employee_for(db, user, employee_id)
    return {
        "employee_id": employee_id,
        "checklist_type": checklist_type,
        "items": ((row.profile or {}).get("employee_checklists") or {}).get(checklist_type, []),
        "local_only": True,
    }


@router.put("/employees/{employee_id}/checklists/{checklist_type}")
def save_employee_checklist(
    employee_id: str,
    checklist_type: str,
    data: dict,
    user=Depends(require_permission("employees.manage")),
    db=Depends(get_db),
):
    row = employee_for(db, user, employee_id)
    profile = dict(row.profile or {})
    checklists = dict(profile.get("employee_checklists") or {})
    checklists[checklist_type] = data.get("items") if isinstance(data.get("items"), list) else data
    profile["employee_checklists"] = checklists
    row.profile = profile
    audit(db, user.id, "employee.checklist.saved", employee_id, checklist_type=checklist_type)
    db.commit()
    return {
        "employee_id": employee_id,
        "checklist_type": checklist_type,
        "items": checklists[checklist_type],
        "local_only": True,
    }


@router.put("/employees/{employee_id}/employee-number")
def change_employee_number(
    employee_id: str, data: dict, user=Depends(require_permission("employees.manage")), db=Depends(get_db)
):
    row = employee_for(db, user, employee_id)
    number = str(data.get("employee_number") or "").strip()
    if not number:
        raise HTTPException(422, "employee_number is required")
    duplicate = db.scalar(
        select(m.Employee).where(
            m.Employee.organization_id == organization_id_for(user),
            m.Employee.employee_number == number,
            m.Employee.id != employee_id,
        )
    )
    if duplicate:
        raise HTTPException(409, "Employee number already exists")
    previous = row.employee_number
    row.employee_number = number
    audit(db, user.id, "employee.number.changed", employee_id, previous=previous, current=number)
    db.commit()
    return {"id": employee_id, "previous_employee_number": previous, "employee_number": number, "local_only": True}


@router.post("/employees/{employee_id}/final-update")
def final_employee_update(
    employee_id: str, data: dict, user=Depends(require_permission("employees.manage")), db=Depends(get_db)
):
    """Commit the final local employee-detail update and optional lifecycle status."""
    row = employee_for(db, user, employee_id)
    profile_updates = (
        data.get("profile")
        if isinstance(data.get("profile"), dict)
        else {key: value for key, value in data.items() if key not in {"status", "profile"}}
    )
    if profile_updates:
        row.profile = {**(row.profile or {}), **profile_updates}
    status = data.get("status")
    if status is not None:
        status = str(status).upper()
        if status not in {"ONBOARDING", "ACTIVE", "EXIT_PENDING", "EXITED", "INACTIVE"}:
            raise HTTPException(422, "Unsupported employee status")
        row.status = status
    audit(db, user.id, "employee.final_update.saved", row.id, status=row.status, fields=sorted(profile_updates.keys()))
    db.commit()
    return {
        "id": row.id,
        "employee_number": row.employee_number,
        "status": row.status,
        "profile": row.profile or {},
        "local_only": True,
    }


@router.get("/employees/{employee_id}/transition-options")
def employee_transition_options(
    employee_id: str, user=Depends(require_permission("employees.read")), db=Depends(get_db)
):
    row = employee_for(db, user, employee_id)
    return {
        "employee_id": row.id,
        "current_status": row.status,
        "statuses": ["ONBOARDING", "ACTIVE", "EXIT_PENDING", "EXITED"],
        "local_only": True,
    }


@router.get("/employees/{employee_id}/joining-kit")
def employee_joining_kit(employee_id: str, user=Depends(require_permission("employees.read")), db=Depends(get_db)):
    row = employee_for(db, user, employee_id)
    return {"employee_id": row.id, "joining_kit": (row.profile or {}).get("joining_kit"), "local_only": True}


@router.post("/employees/{employee_id}/joining-kit")
def generate_employee_joining_kit(
    employee_id: str, data: dict | None = None, user=Depends(require_permission("employees.manage")), db=Depends(get_db)
):
    row = employee_for(db, user, employee_id)
    profile = dict(row.profile or {})
    kit = {
        "status": "RELEASED",
        "released_at": datetime.utcnow().isoformat(),
        "released_by": user.id,
        "documents": (data or {}).get("documents") or [],
    }
    profile["joining_kit"] = kit
    row.profile = profile
    audit(db, user.id, "employee.joining_kit.released", employee_id)
    db.commit()
    return {"employee_id": employee_id, "joining_kit": kit, "local_only": True}


@router.get("/employee-columns")
def employee_columns(user=Depends(require_permission("employees.read")), db=Depends(get_db)):
    org = db.get(m.Organization, organization_id_for(user))
    return {"columns": (org.org_metadata or {}).get("employee_columns", {}) if org else {}, "local_only": True}


@router.put("/employee-columns")
def save_employee_columns(data: dict, user=Depends(require_permission("employees.manage")), db=Depends(get_db)):
    org = db.get(m.Organization, organization_id_for(user))
    if not org:
        raise HTTPException(404, "Organization not found")
    org.org_metadata = {**(org.org_metadata or {}), "employee_columns": data}
    audit(db, user.id, "employee.columns.saved", org.id)
    db.commit()
    return {"columns": data, "local_only": True}


@router.get("/employees/{employee_id}/mandatory-activity-status")
def employee_mandatory_activity_status(
    employee_id: str, user=Depends(require_permission("employees.read")), db=Depends(get_db)
):
    """Expose the local mandatory-activity checklist used by employee-detail workflows."""
    employee = employee_for(db, user, employee_id)
    profile = employee.profile or {}
    configured = profile.get("mandatory_activities") or []
    if isinstance(configured, dict):
        configured = [
            {"code": key, **(value if isinstance(value, dict) else {"status": value})}
            for key, value in configured.items()
        ]
    items = [
        {
            "code": str(item.get("code") or item.get("name") or "ACTIVITY"),
            "name": str(item.get("name") or item.get("code") or "Activity"),
            "status": str(item.get("status") or "PENDING"),
            "completed_at": item.get("completed_at"),
            "note": str(item.get("note") or ""),
        }
        for item in configured
        if isinstance(item, dict)
    ]
    return {
        "employee_id": employee.id,
        "items": items,
        "complete": bool(items) and all(item["status"] in {"COMPLETED", "WAIVED"} for item in items),
        "local_only": True,
    }


@router.put("/employees/{employee_id}/mandatory-activity-status")
def save_employee_mandatory_activity_status(
    employee_id: str, data: dict, user=Depends(require_permission("employees.manage")), db=Depends(get_db)
):
    employee = employee_for(db, user, employee_id)
    items = data.get("items") if isinstance(data.get("items"), list) else []
    normalized = [
        {
            "code": str(item.get("code") or "ACTIVITY"),
            "name": str(item.get("name") or item.get("code") or "Activity"),
            "status": str(item.get("status") or "PENDING").upper(),
            "completed_at": item.get("completed_at"),
            "note": str(item.get("note") or ""),
        }
        for item in items
        if isinstance(item, dict)
    ]
    employee.profile = {**(employee.profile or {}), "mandatory_activities": normalized}
    audit(db, user.id, "employee.mandatory_activity_status.saved", employee.id, count=len(normalized))
    db.commit()
    return employee_mandatory_activity_status(employee_id, user, db)
