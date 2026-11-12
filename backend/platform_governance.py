"""Shared governance services for administration, security, and metering.

The API layer owns authentication and HTTP policy; this module owns the
stateful rules that must also be safe when called by workers or scripts.
"""

import hashlib
import json

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend import models as m

SECURITY_SEVERITIES = {"INFO", "LOW", "MEDIUM", "HIGH", "CRITICAL"}
SECURITY_STATUSES = {"OPEN", "INVESTIGATING", "CONTAINED", "RESOLVED", "DISMISSED"}


def record_security_event(
    db: Session,
    *,
    event_type: str,
    severity: str = "INFO",
    actor_user_id: str | None = None,
    target_type: str | None = None,
    target_id: str | None = None,
    organization_id: str | None = None,
    agency_id: str | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
    request_id: str | None = None,
    action_taken: str = "",
    resolution_status: str = "OPEN",
    investigation_notes: str = "",
) -> m.SecurityEvent:
    severity = severity.upper()
    resolution_status = resolution_status.upper()
    if severity not in SECURITY_SEVERITIES:
        raise ValueError("Unsupported security event severity")
    if resolution_status not in SECURITY_STATUSES:
        raise ValueError("Unsupported security event status")
    previous = db.scalar(
        select(m.SecurityEvent)
        .where(m.SecurityEvent.event_hash.is_not(None))
        .order_by(m.SecurityEvent.created_at.desc(), m.SecurityEvent.id.desc())
    )
    previous_hash = previous.event_hash if previous else None
    created_at = m.utcnow()
    payload = {
        "created_at": created_at.isoformat(),
        "event_type": event_type,
        "severity": severity,
        "actor_user_id": actor_user_id,
        "target_type": target_type,
        "target_id": target_id,
        "organization_id": organization_id,
        "agency_id": agency_id,
        "ip_address": ip_address,
        "user_agent": user_agent,
        "request_id": request_id,
        "action_taken": action_taken,
        "resolution_status": resolution_status,
        "investigation_notes": investigation_notes,
        "previous_hash": previous_hash,
    }
    event_hash = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode()
    ).hexdigest()
    row = m.SecurityEvent(
        event_type=event_type,
        severity=severity,
        actor_user_id=actor_user_id,
        target_type=target_type,
        target_id=target_id,
        organization_id=organization_id,
        agency_id=agency_id,
        ip_address=ip_address,
        user_agent=user_agent,
        request_id=request_id,
        action_taken=action_taken,
        resolution_status=resolution_status,
        investigation_notes=investigation_notes,
        previous_hash=previous_hash,
        event_hash=event_hash,
        created_at=created_at,
    )
    db.add(row)
    return row


def verify_security_event_chain(db: Session) -> dict:
    rows = db.scalars(
        select(m.SecurityEvent)
        .where(m.SecurityEvent.event_hash.is_not(None))
        .order_by(m.SecurityEvent.created_at, m.SecurityEvent.id)
    ).all()
    previous_hash = None
    failures = []
    for row in rows:
        payload = {
            "created_at": row.created_at.isoformat(),
            "event_type": row.event_type,
            "severity": row.severity,
            "actor_user_id": row.actor_user_id,
            "target_type": row.target_type,
            "target_id": row.target_id,
            "organization_id": row.organization_id,
            "agency_id": row.agency_id,
            "ip_address": row.ip_address,
            "user_agent": row.user_agent,
            "request_id": row.request_id,
            "action_taken": row.action_taken,
            "resolution_status": row.resolution_status,
            "investigation_notes": row.investigation_notes,
            "previous_hash": previous_hash,
        }
        expected = hashlib.sha256(
            json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode()
        ).hexdigest()
        if row.previous_hash != previous_hash or row.event_hash != expected:
            failures.append(row.id)
        previous_hash = row.event_hash
    return {"valid": not failures, "checked": len(rows), "failures": failures}


def record_usage_event(
    db: Session,
    *,
    subscriber_type: str,
    subscriber_id: str,
    feature: str,
    quantity: int,
    idempotency_key: str,
    source_action: str = "",
) -> tuple[m.UsageEvent, bool]:
    """Record one metering fact and return ``(event, was_duplicate)``.

    The uniqueness constraint is the final concurrency guard. A caller can
    safely retry the same key after a timeout without charging usage twice.
    """
    if quantity < 1:
        raise ValueError("quantity must be at least 1")
    if not idempotency_key or len(idempotency_key) > 180:
        raise ValueError("idempotency_key is required and must be at most 180 characters")
    existing = db.scalar(
        select(m.UsageEvent).where(
            m.UsageEvent.subscriber_type == subscriber_type,
            m.UsageEvent.subscriber_id == subscriber_id,
            m.UsageEvent.idempotency_key == idempotency_key,
        )
    )
    if existing:
        return existing, True
    period = m.utcnow().strftime("%Y-%m")
    event = m.UsageEvent(
        subscriber_type=subscriber_type,
        subscriber_id=subscriber_id,
        feature=feature,
        quantity=quantity,
        period=period,
        source_action=source_action,
        idempotency_key=idempotency_key,
    )
    db.add(event)
    try:
        with db.begin_nested():
            db.flush()
    except IntegrityError:
        existing = db.scalar(
            select(m.UsageEvent).where(
                m.UsageEvent.subscriber_type == subscriber_type,
                m.UsageEvent.subscriber_id == subscriber_id,
                m.UsageEvent.idempotency_key == idempotency_key,
            )
        )
        if existing:
            return existing, True
        raise
    return event, False
