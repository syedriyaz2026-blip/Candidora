from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select

from backend import models as m
from backend import schemas as s
from backend.db import get_db
from backend.security import audit, current_user

router = APIRouter(prefix="/api/monitoring", tags=["Workforce monitoring"])


def employee_for(user, db):
    row = db.scalar(
        select(m.Employee).where(
            m.Employee.user_id == user.id,
            m.Employee.organization_id == user.organization_id,
            m.Employee.status == "ACTIVE",
        )
    )
    if not row:
        raise HTTPException(403, "An active employee profile is required")
    return row


def monitoring_policy_for(employee, db):
    policy = db.scalar(
        select(m.WorkforceMonitoringPolicy).where(
            m.WorkforceMonitoringPolicy.organization_id == employee.organization_id,
            m.WorkforceMonitoringPolicy.status == "ACTIVE",
        )
    )
    if not policy or policy.collection_mode != "WORK_SESSIONS" or "work_sessions" not in (policy.allowed_signals or []):
        raise HTTPException(403, "Work-session collection is not enabled by an active monitoring policy")
    return policy


def require_consent(user, db):
    consent = db.scalar(
        select(m.ConsentRecord)
        .where(m.ConsentRecord.user_id == user.id, m.ConsentRecord.purpose == "workforce_monitoring")
        .order_by(m.ConsentRecord.created_at.desc(), m.ConsentRecord.id.desc())
    )
    if not consent or consent.action != "GRANTED":
        raise HTTPException(403, "Workforce monitoring consent is required")


def authorize_collection(user, employee, db):
    policy = monitoring_policy_for(employee, db)
    if policy.consent_required:
        require_consent(user, db)
    return policy


@router.post("/devices", status_code=201)
def register_device(data: s.WorkforceDeviceInput, user=Depends(current_user), db=Depends(get_db)):
    employee = employee_for(user, db)
    authorize_collection(user, employee, db)
    device = db.scalar(
        select(m.WorkforceDevice).where(
            m.WorkforceDevice.organization_id == employee.organization_id,
            m.WorkforceDevice.device_key == data.device_key,
        )
    )
    if device and device.employee_id != employee.id:
        raise HTTPException(409, "Device is already registered to another employee")
    if not device:
        device = m.WorkforceDevice(
            organization_id=employee.organization_id, employee_id=employee.id, device_key=data.device_key
        )
        db.add(device)
    device.name, device.platform, device.agent_version, device.status, device.last_seen_at = (
        data.name,
        data.platform,
        data.agent_version,
        "ACTIVE",
        m.utcnow(),
    )
    audit(
        db,
        user.id,
        "monitoring.device.registered",
        device.id,
        platform=device.platform,
        agent_version=device.agent_version,
    )
    db.commit()
    return {"data": {"id": device.id, "device_key": device.device_key, "status": device.status}}


@router.post("/sessions", status_code=201)
def ingest_session(data: s.WorkforceSessionInput, user=Depends(current_user), db=Depends(get_db)):
    employee = employee_for(user, db)
    authorize_collection(user, employee, db)
    device = db.scalar(
        select(m.WorkforceDevice).where(
            m.WorkforceDevice.organization_id == employee.organization_id,
            m.WorkforceDevice.employee_id == employee.id,
            m.WorkforceDevice.device_key == data.device_key,
            m.WorkforceDevice.status == "ACTIVE",
        )
    )
    if not device:
        raise HTTPException(404, "Active registered device not found")
    existing = db.scalar(
        select(m.WorkforceWorkSession).where(
            m.WorkforceWorkSession.device_id == device.id,
            m.WorkforceWorkSession.client_event_id == data.client_event_id,
        )
    )
    if existing:
        return {"data": {"id": existing.id, "duplicate": True}}
    row = m.WorkforceWorkSession(
        organization_id=employee.organization_id,
        employee_id=employee.id,
        device_id=device.id,
        client_event_id=data.client_event_id,
        started_at=data.started_at,
        ended_at=data.ended_at,
        active_minutes=data.active_minutes,
    )
    device.last_seen_at = m.utcnow()
    db.add(row)
    audit(
        db,
        user.id,
        "monitoring.session.ingested",
        row.id,
        client_event_id=data.client_event_id,
        active_minutes=data.active_minutes,
    )
    db.commit()
    return {"data": {"id": row.id, "duplicate": False}}
