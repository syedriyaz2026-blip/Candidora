"""Tenant-scoped workforce deployment and bench allocation workflows."""

from datetime import timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select

from backend import models as m
from backend import schemas as s
from backend.db import get_db
from backend.hr_access import organization_id_for
from backend.lifecycle_relationships import record_workforce_deployment_relationship
from backend.security import audit, public, require_organization_permission

router = APIRouter(prefix="/api/workforce", tags=["Workforce deployment"])
ALLOWED_TRANSITIONS = {
    "PLANNED": {"ACTIVE", "CANCELLED"},
    "ACTIVE": {"PAUSED", "BENCH", "COMPLETED", "CANCELLED"},
    "PAUSED": {"ACTIVE", "BENCH", "COMPLETED", "CANCELLED"},
    "BENCH": {"CANCELLED"},
}


def _date(value):
    return value.astimezone(timezone.utc).replace(tzinfo=None) if value else None


def _row(db, deployment_id, organization_id):
    return db.scalar(
        select(m.WorkforceDeployment).where(
            m.WorkforceDeployment.id == deployment_id,
            m.WorkforceDeployment.organization_id == organization_id,
        )
    )


def _validate_refs(db, data, organization_id, current_id=None):
    employee = db.scalar(
        select(m.Employee).where(
            m.Employee.id == data.employee_id,
            m.Employee.organization_id == organization_id,
        )
    )
    if not employee:
        raise HTTPException(404, "Employee not found in your organization")
    client = db.get(m.Organization, data.client_organization_id) if data.client_organization_id else None
    if data.client_organization_id and not client:
        raise HTTPException(404, "Client organization not found")
    job = db.get(m.Job, data.job_id) if data.job_id else None
    if data.job_id and (not job or (client and job.organization_id != client.id)):
        raise HTTPException(422, "Job does not belong to the selected client")
    if data.status == "BENCH" and (data.client_organization_id or data.job_id):
        raise HTTPException(422, "Bench allocations cannot target a client or job")
    if data.status in {"ACTIVE", "PAUSED"}:
        statement = select(m.WorkforceDeployment).where(
            m.WorkforceDeployment.organization_id == organization_id,
            m.WorkforceDeployment.employee_id == data.employee_id,
            m.WorkforceDeployment.status.in_(["ACTIVE", "PAUSED"]),
        )
        if current_id:
            statement = statement.where(m.WorkforceDeployment.id != current_id)
        committed = sum(row.utilization_percent for row in db.scalars(statement).all())
        if committed + data.utilization_percent > 100:
            raise HTTPException(409, "Employee allocation cannot exceed 100% utilization")
    return employee, client, job


@router.get("")
def list_deployments(
    status: str | None = Query(default=None, max_length=30),
    user=Depends(require_organization_permission("employees.read")),
    db=Depends(get_db),
):
    organization_id = organization_id_for(user)
    statement = select(m.WorkforceDeployment).where(m.WorkforceDeployment.organization_id == organization_id)
    if status:
        statement = statement.where(m.WorkforceDeployment.status == status.upper())
    rows = db.scalars(statement.order_by(m.WorkforceDeployment.updated_at.desc()).limit(500)).all()
    return {"items": [public(row) for row in rows], "total": len(rows), "bounded": True}


@router.get("/summary")
def workforce_summary(
    user=Depends(require_organization_permission("employees.read")),
    db=Depends(get_db),
):
    """Return tenant-bounded deployment, utilization and bench indicators."""
    organization_id = organization_id_for(user)
    deployments = db.scalars(
        select(m.WorkforceDeployment).where(m.WorkforceDeployment.organization_id == organization_id)
    ).all()
    employees = db.scalars(
        select(m.Employee).where(m.Employee.organization_id == organization_id, m.Employee.status == "ACTIVE")
    ).all()
    active = [row for row in deployments if row.status == "ACTIVE"]
    deployed_employee_ids = {row.employee_id for row in active}
    bench = [row for row in employees if row.id not in deployed_employee_ids]
    return {
        "total_deployments": len(deployments),
        "active_deployments": len(active),
        "bench_employees": len(bench),
        "paused_deployments": sum(row.status == "PAUSED" for row in deployments),
        "completed_deployments": sum(row.status == "COMPLETED" for row in deployments),
        "average_active_utilization": round(
            sum(row.utilization_percent for row in active) / len(active), 1
        )
        if active
        else 0,
        "bounded": True,
    }


@router.get("/forecast")
def workforce_forecast(
    horizon_days: int = Query(default=90, ge=1, le=365),
    user=Depends(require_organization_permission("employees.read")),
    db=Depends(get_db),
):
    """List bounded allocation expirations that may create redeployment capacity."""
    organization_id = organization_id_for(user)
    now = m.utcnow()
    cutoff = now + timedelta(days=horizon_days)
    rows = db.scalars(
        select(m.WorkforceDeployment).where(
            m.WorkforceDeployment.organization_id == organization_id,
            m.WorkforceDeployment.status.in_(["ACTIVE", "PAUSED"]),
            m.WorkforceDeployment.end_date.is_not(None),
            m.WorkforceDeployment.end_date >= now,
            m.WorkforceDeployment.end_date <= cutoff,
        ).order_by(m.WorkforceDeployment.end_date, m.WorkforceDeployment.id)
    ).all()
    return {
        "horizon_days": horizon_days,
        "items": [
            {
                "deployment_id": row.id,
                "employee_id": row.employee_id,
                "client_organization_id": row.client_organization_id,
                "job_id": row.job_id,
                "status": row.status,
                "end_date": row.end_date,
                "utilization_percent": row.utilization_percent,
            }
            for row in rows
        ],
        "total": len(rows),
        "bounded": True,
    }


@router.post("", status_code=201)
def create_deployment(
    data: s.WorkforceDeploymentInput,
    user=Depends(require_organization_permission("employees.manage")),
    db=Depends(get_db),
):
    organization_id = organization_id_for(user)
    _validate_refs(db, data, organization_id)
    row = m.WorkforceDeployment(
        organization_id=organization_id,
        employee_id=data.employee_id,
        client_organization_id=data.client_organization_id,
        job_id=data.job_id,
        title=data.title,
        status=data.status,
        utilization_percent=data.utilization_percent,
        start_date=_date(data.start_date),
        end_date=_date(data.end_date),
        notes=data.notes,
    )
    db.add(row)
    db.flush()
    record_workforce_deployment_relationship(db, row, user)
    audit(db, user.id, "workforce.deployment.created", row.id, employee_id=row.employee_id, status=row.status)
    db.commit()
    db.refresh(row)
    return public(row)


@router.put("/{deployment_id}")
def update_deployment(
    deployment_id: str,
    data: s.WorkforceDeploymentInput,
    user=Depends(require_organization_permission("employees.manage")),
    db=Depends(get_db),
):
    organization_id = organization_id_for(user)
    row = _row(db, deployment_id, organization_id)
    if not row:
        raise HTTPException(404, "Deployment not found")
    _validate_refs(db, data, organization_id, current_id=row.id)
    for key, value in {
        "employee_id": data.employee_id,
        "client_organization_id": data.client_organization_id,
        "job_id": data.job_id,
        "title": data.title,
        "status": data.status,
        "utilization_percent": data.utilization_percent,
        "start_date": _date(data.start_date),
        "end_date": _date(data.end_date),
        "notes": data.notes,
    }.items():
        setattr(row, key, value)
    db.flush()
    record_workforce_deployment_relationship(db, row, user)
    audit(db, user.id, "workforce.deployment.updated", row.id, status=row.status)
    db.commit()
    db.refresh(row)
    return public(row)


@router.post("/{deployment_id}/transition")
def transition_deployment(
    deployment_id: str,
    data: s.WorkforceDeploymentTransitionInput,
    user=Depends(require_organization_permission("employees.manage")),
    db=Depends(get_db),
):
    organization_id = organization_id_for(user)
    row = _row(db, deployment_id, organization_id)
    if not row:
        raise HTTPException(404, "Deployment not found")
    from_status = row.status
    if data.status not in ALLOWED_TRANSITIONS.get(from_status, set()):
        raise HTTPException(409, f"Cannot transition deployment from {from_status} to {data.status}")
    row.status = data.status
    if data.status == "BENCH":
        row.client_organization_id = None
        row.job_id = None
        row.utilization_percent = 0
    if data.status in {"COMPLETED", "CANCELLED"} and not row.end_date:
        row.end_date = m.utcnow()
    row.notes = f"{row.notes}\n{data.note.strip()}".strip()
    db.flush()
    audit(db, user.id, "workforce.deployment.transitioned", row.id, from_status=from_status, to_status=data.status)
    db.commit()
    db.refresh(row)
    return public(row)


@router.post("/{deployment_id}/redeploy", status_code=201)
def redeploy(
    deployment_id: str,
    data: s.WorkforceRedeploymentInput,
    user=Depends(require_organization_permission("employees.manage")),
    db=Depends(get_db),
):
    """Close the current allocation and create an auditable planned successor."""
    organization_id = organization_id_for(user)
    previous = _row(db, deployment_id, organization_id)
    if not previous:
        raise HTTPException(404, "Deployment not found")
    if previous.status not in {"ACTIVE", "PAUSED"}:
        raise HTTPException(409, "Only active or paused deployments can be redeployed")
    replacement = s.WorkforceDeploymentInput(
        employee_id=previous.employee_id,
        client_organization_id=data.client_organization_id,
        job_id=data.job_id,
        title=data.title,
        status="PLANNED",
        utilization_percent=data.utilization_percent,
        start_date=data.start_date,
        end_date=data.end_date,
        notes=data.notes,
    )
    _validate_refs(db, replacement, organization_id)
    previous.status = "COMPLETED"
    previous.end_date = previous.end_date or m.utcnow()
    previous.notes = f"{previous.notes}\nRedeployed: {data.notes}".strip()
    row = m.WorkforceDeployment(
        organization_id=organization_id,
        employee_id=previous.employee_id,
        client_organization_id=data.client_organization_id,
        job_id=data.job_id,
        title=data.title,
        status="PLANNED",
        utilization_percent=data.utilization_percent,
        start_date=_date(data.start_date),
        end_date=_date(data.end_date),
        notes=data.notes,
    )
    db.add(row)
    db.flush()
    audit(db, user.id, "workforce.deployment.redeployed", row.id, previous_id=previous.id)
    db.commit()
    db.refresh(row)
    return {"previous": public(previous), "replacement": public(row)}
