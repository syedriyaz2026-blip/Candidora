"""Webhook management API endpoints."""

from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, HttpUrl

from backend import models as m
from backend.db import get_db
from backend.rbac import can_access_agency, can_access_organization, user_has_role
from backend.security import current_user, require_permission
from backend.webhooks import WebhookEventType, WebhookManager, encode_webhook_headers, validate_webhook_url

router = APIRouter(prefix="/api/webhooks", tags=["Webhooks"])

webhook_manager = WebhookManager()


def _is_super(db, user) -> bool:
    return user_has_role(db, user.id, "super_admin")


def _require_scope(db, user, organization_id: str | None, agency_id: str | None) -> None:
    if organization_id and agency_id:
        raise HTTPException(422, "A webhook may belong to an organization or an agency, not both")
    if organization_id:
        if not can_access_organization(db, user.id, organization_id) or not any(
            user_has_role(db, user.id, role) for role in {"company_admin", "admin", "super_admin"}
        ):
            raise HTTPException(403, "Organization webhook access is not allowed")
        return
    if agency_id:
        if not can_access_agency(db, user.id, agency_id) or not any(
            user_has_role(db, user.id, role) for role in {"agency_admin", "admin", "super_admin"}
        ):
            raise HTTPException(403, "Agency webhook access is not allowed")
        return
    if not _is_super(db, user):
        raise HTTPException(403, "Platform webhook access requires super administrator access")


def _webhook_visible(db, user, webhook) -> bool:
    if webhook.organization_id:
        return can_access_organization(db, user.id, webhook.organization_id)
    if webhook.agency_id:
        return can_access_agency(db, user.id, webhook.agency_id)
    return _is_super(db, user)


class WebhookCreate(BaseModel):
    url: HttpUrl
    events: List[str]
    secret: str = Field(min_length=32, max_length=200)
    timeout_seconds: int = Field(default=30, ge=1, le=60)
    max_retries: int = Field(default=5, ge=1, le=10)
    headers: dict[str, str] = Field(default_factory=dict)
    organization_id: Optional[str] = None
    agency_id: Optional[str] = None
    event_version: str = Field(default="1", min_length=1, max_length=20)


class WebhookUpdate(BaseModel):
    url: Optional[HttpUrl] = None
    events: Optional[List[str]] = None
    is_active: Optional[bool] = None
    timeout_seconds: Optional[int] = Field(default=None, ge=1, le=60)
    max_retries: Optional[int] = Field(default=None, ge=1, le=10)
    headers: Optional[dict[str, str]] = None
    event_version: Optional[str] = Field(default=None, min_length=1, max_length=20)


class WebhookDeliveryResponse(BaseModel):
    id: str
    webhook_id: str
    event_type: str
    status: str
    attempt: int
    last_attempt_at: Optional[datetime]
    next_retry_at: Optional[datetime]
    response_status: Optional[int]
    response_body: Optional[str]
    error_message: Optional[str]
    created_at: datetime
    completed_at: Optional[datetime]


@router.post("", status_code=201)
async def create_webhook(
    data: WebhookCreate,
    user=Depends(require_permission("webhooks.manage")),
    db=Depends(get_db),
):
    """Register a new webhook."""
    _require_scope(db, user, data.organization_id, data.agency_id)
    try:
        webhook = await webhook_manager.register_webhook(
            url=str(data.url),
            events=[WebhookEventType(e) for e in data.events],
            secret=data.secret,
            timeout_seconds=data.timeout_seconds,
            max_retries=data.max_retries,
            headers=data.headers,
            organization_id=data.organization_id,
            agency_id=data.agency_id,
            created_by_user_id=user.id,
            event_version=data.event_version,
        )
        return {
            "id": webhook.id,
            "url": webhook.url,
            "events": webhook.events,
            "organization_id": webhook.organization_id,
            "agency_id": webhook.agency_id,
            "event_version": webhook.event_version,
            "version": webhook.version,
            "status": "created",
        }
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("")
async def list_webhooks(
    is_active: Optional[bool] = None,
    user=Depends(require_permission("webhooks.manage")),
    db=Depends(get_db),
):
    """List webhooks."""
    webhooks = await webhook_manager.list_webhooks(is_active)
    return [
        {
            "id": w.id,
            "url": w.url,
            "events": w.events,
            "is_active": w.is_active,
            "timeout_seconds": w.timeout_seconds,
            "max_retries": w.max_retries,
            "created_at": w.created_at,
            "organization_id": w.organization_id,
            "agency_id": w.agency_id,
            "event_version": w.event_version,
            "version": w.version,
        }
        for w in webhooks
        if _webhook_visible(db, user, w)
    ]


@router.get("/{webhook_id}")
async def get_webhook(
    webhook_id: str,
    user=Depends(require_permission("webhooks.manage")),
    db=Depends(get_db),
):
    """Get webhook details."""
    webhook = db.get(m.WebhookConfig, webhook_id)
    if not webhook or not _webhook_visible(db, user, webhook):
        raise HTTPException(404, "Webhook not found")

    # Get delivery stats
    from sqlalchemy import func

    deliveries = (
        db.query(m.WebhookDelivery.status, func.count(m.WebhookDelivery.id).label("count"))
        .filter(m.WebhookDelivery.webhook_id == webhook_id)
        .group_by(m.WebhookDelivery.status)
        .all()
    )

    delivery_stats = {status: count for status, count in deliveries}

    return {
        "id": webhook.id,
        "url": webhook.url,
        "events": webhook.events,
        "is_active": webhook.is_active,
        "timeout_seconds": webhook.timeout_seconds,
        "max_retries": webhook.max_retries,
        "retry_delay_seconds": webhook.retry_delay_seconds,
        "headers_configured": bool(webhook.headers),
        "created_at": webhook.created_at,
        "updated_at": webhook.updated_at,
        "organization_id": webhook.organization_id,
        "agency_id": webhook.agency_id,
        "event_version": webhook.event_version,
        "version": webhook.version,
        "delivery_stats": delivery_stats,
    }


@router.put("/{webhook_id}")
async def update_webhook(
    webhook_id: str,
    data: WebhookUpdate,
    user=Depends(require_permission("webhooks.manage")),
    db=Depends(get_db),
):
    """Update webhook configuration."""
    webhook = db.get(m.WebhookConfig, webhook_id)
    if not webhook or not _webhook_visible(db, user, webhook):
        raise HTTPException(404, "Webhook not found")

    if data.url is not None:
        webhook.url = validate_webhook_url(str(data.url))
    if data.events is not None:
        webhook.events = data.events
    if data.is_active is not None:
        webhook.is_active = data.is_active
    if data.timeout_seconds is not None:
        webhook.timeout_seconds = data.timeout_seconds
    if data.max_retries is not None:
        webhook.max_retries = data.max_retries
    if data.headers is not None:
        webhook.headers = encode_webhook_headers(data.headers)
    if data.event_version is not None:
        webhook.event_version = data.event_version
    webhook.version += 1

    db.commit()
    return {"id": webhook.id, "status": "updated"}


@router.delete("/{webhook_id}")
async def delete_webhook(
    webhook_id: str,
    user=Depends(require_permission("webhooks.manage")),
    db=Depends(get_db),
):
    """Delete (deactivate) a webhook."""
    webhook = db.get(m.WebhookConfig, webhook_id)
    if not webhook or not _webhook_visible(db, user, webhook):
        raise HTTPException(404, "Webhook not found")
    success = await WebhookManager().unregister_webhook(webhook_id)
    if not success:
        raise HTTPException(404, "Webhook not found")
    return {"status": "deactivated"}


@router.post("/{webhook_id}/test")
async def test_webhook(
    webhook_id: str,
    user=Depends(require_permission("webhooks.manage")),
    db=Depends(get_db),
):
    """Send a test event to the webhook."""
    webhook = db.get(m.WebhookConfig, webhook_id)
    if not webhook or not _webhook_visible(db, user, webhook):
        raise HTTPException(404, "Webhook not found")

    from backend.webhooks import WebhookEventType, WebhookManager

    webhook_manager = WebhookManager()

    test_payload = {
        "event": "webhook.test",
        "timestamp": datetime.utcnow().isoformat(),
        "data": {"message": "This is a test webhook event"},
    }

    delivery_ids = await webhook_manager.trigger_event(WebhookEventType.USER_REGISTERED, test_payload, webhook_id)

    return {"status": "test_sent", "delivery_ids": delivery_ids}


@router.get("/{webhook_id}/deliveries")
async def list_deliveries(
    webhook_id: str,
    status: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user=Depends(require_permission("webhooks.manage")),
    db=Depends(get_db),
):
    """List webhook deliveries."""
    webhook = db.get(m.WebhookConfig, webhook_id)
    if not webhook or not _webhook_visible(db, user, webhook):
        raise HTTPException(404, "Webhook not found")

    from sqlalchemy import func

    query = db.query(m.WebhookDelivery).filter(m.WebhookDelivery.webhook_id == webhook_id)
    if status:
        query = query.filter(m.WebhookDelivery.status == status)

    total = db.query(func.count(m.WebhookDelivery.id)).filter(m.WebhookDelivery.webhook_id == webhook_id).scalar()

    deliveries = db.scalars(
        query.order_by(m.WebhookDelivery.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()

    return {
        "items": [
            {
                "id": d.id,
                "event_type": d.event_type,
                "status": d.status,
                "attempt": d.attempt,
                "last_attempt_at": d.last_attempt_at,
                "next_retry_at": d.next_retry_at,
                "response_status": d.response_status,
                "error_message": d.error_message,
                "created_at": d.created_at,
                "completed_at": d.completed_at,
            }
            for d in deliveries
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.post("/retry-failed")
async def retry_failed_deliveries(
    limit: int = Query(100, ge=1, le=100),
    user=Depends(require_permission("webhooks.manage")),
    db=Depends(get_db),
):
    """Retry failed webhook deliveries."""
    if not _is_super(db, user):
        raise HTTPException(403, "Global webhook retry requires super administrator access")
    webhook_manager = WebhookManager()
    await webhook_manager.retry_failed_deliveries(limit)
    return {"status": "retry_initiated", "limit": limit}


@router.get("/events/types")
async def list_event_types(user=Depends(current_user)):
    """List all available webhook event types."""
    return [e.value for e in WebhookEventType]
