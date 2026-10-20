"""Webhook/Event system for third-party integrations."""

import hashlib
import hmac
import json
import logging
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import urljoin

import httpx
from sqlalchemy import select

from backend import models as m
from backend.db import SessionLocal
from backend.events import event_bus, DomainEvent

logger = logging.getLogger(__name__)


class WebhookEventType(str, Enum):
    """Supported webhook event types."""
    JOB_CREATED = "job.created"
    JOB_UPDATED = "job.updated"
    JOB_PUBLISHED = "job.published"
    JOB_CLOSED = "job.closed"
    APPLICATION_CREATED = "application.created"
    APPLICATION_SUBMITTED = "application.submitted"
    APPLICATION_STATUS_CHANGED = "application.status_changed"
    APPLICATION_WITHDRAWN = "application.withdrawn"
    CANDIDATE_HIRED = "candidate.hired"
    CANDIDATE_REJECTED = "candidate.rejected"
    INTERVIEW_SCHEDULED = "interview.scheduled"
    INTERVIEW_COMPLETED = "interview.completed"
    INTERVIEW_FEEDBACK_RECEIVED = "interview.feedback_received"
    OFFER_EXTENDED = "offer.extended"
    OFFER_ACCEPTED = "offer.accepted"
    OFFER_DECLINED = "offer.declined"
    AGENCY_VERIFIED = "agency.verified"
    AGENCY_SUSPENDED = "agency.suspended"
    USER_REGISTERED = "user.registered"
    USER_DEACTIVATED = "user.deactivated"


class WebhookDeliveryStatus(str, Enum):
    """Webhook delivery status."""
    PENDING = "pending"
    DELIVERED = "delivered"
    FAILED = "failed"
    RETRYING = "retrying"
    ABANDONED = "abandoned"


@dataclass
class WebhookConfig:
    """Webhook configuration."""
    id: str
    url: str
    events: List[WebhookEventType]
    secret: str
    is_active: bool = True
    timeout_seconds: int = 30
    max_retries: int = 5
    retry_delay_seconds: int = 60
    headers: Optional[Dict[str, str]] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


@dataclass
class WebhookDelivery:
    """Webhook delivery record."""
    id: str
    webhook_id: str
    event_type: WebhookEventType
    payload: Dict[str, Any]
    status: WebhookDeliveryStatus
    created_at: datetime
    attempt: int = 0
    last_attempt_at: Optional[datetime] = None
    next_retry_at: Optional[datetime] = None
    response_status: Optional[int] = None
    response_body: Optional[str] = None
    error_message: Optional[str] = None
    completed_at: Optional[datetime] = None


class WebhookManager:
    """Manages webhook subscriptions and deliveries."""
    
    def __init__(self):
        self._http_client = httpx.AsyncClient(timeout=30.0)
    
    async def register_webhook(
        self,
        url: str,
        events: List[WebhookEventType],
        secret: Optional[str] = None,
        timeout_seconds: int = 30,
        max_retries: int = 5,
        headers: Optional[Dict[str, str]] = None,
    ) -> WebhookConfig:
        """Register a new webhook."""
        with SessionLocal() as db:
            secret = secret or self._generate_secret()
            config = m.WebhookConfig(
                url=url,
                events=[e.value for e in events],
                secret=secret,
                is_active=True,
                timeout_seconds=timeout_seconds,
                max_retries=max_retries,
                headers=headers or {},
            )
            db.add(config)
            db.commit()
            db.refresh(config)
            return self._to_config(config)
    
    def _generate_secret(self) -> str:
        import secrets
        return secrets.token_urlsafe(32)
    
    def _to_config(self, model) -> WebhookConfig:
        return WebhookConfig(
            id=model.id,
            url=model.url,
            events=[WebhookEventType(e) for e in model.events],
            secret=model.secret,
            is_active=model.is_active,
            timeout_seconds=model.timeout_seconds,
            max_retries=model.max_retries,
            retry_delay_seconds=model.retry_delay_seconds,
            headers=model.headers,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )
    
    async def unregister_webhook(self, webhook_id: str) -> bool:
        """Unregister a webhook."""
        with SessionLocal() as db:
            webhook = db.get(m.WebhookConfig, webhook_id)
            if not webhook:
                return False
            webhook.is_active = False
            db.commit()
            return True
    
    async def list_webhooks(self, is_active: Optional[bool] = None) -> List[WebhookConfig]:
        """List all webhooks."""
        with SessionLocal() as db:
            query = select(m.WebhookConfig)
            if is_active is not None:
                query = query.where(m.WebhookConfig.is_active == is_active)
            webhooks = db.scalars(query).all()
            return [self._to_config(w) for w in webhooks]
    
    async def trigger_event(
        self,
        event_type: WebhookEventType,
        payload: Dict[str, Any],
        source_id: Optional[str] = None,
    ) -> List[str]:
        """Trigger webhook event for all matching subscriptions."""
        with SessionLocal() as db:
            webhooks = db.scalars(
                select(m.WebhookConfig).where(
                    m.WebhookConfig.is_active == True,
                    m.WebhookConfig.events.contains([event_type.value])
                )
            ).all()
            
            delivery_ids = []
            for webhook in webhooks:
                delivery = m.WebhookDelivery(
                    webhook_id=webhook.id,
                    event_type=event_type.value,
                    payload=payload,
                    status=WebhookDeliveryStatus.PENDING,
                    attempt=0,
                )
                db.add(delivery)
                db.flush()
                delivery_ids.append(delivery.id)
            db.commit()
            
            # Trigger async delivery
            import asyncio
            asyncio.create_task(self._deliver_webhooks(delivery_ids))
            
            return delivery_ids
    
    async def _deliver_webhooks(self, delivery_ids: List[str]):
        """Deliver webhooks asynchronously."""
        async with self._http_client:
            for delivery_id in delivery_ids:
                await self._deliver_single(delivery_id)
    
    async def _deliver_single(self, delivery_id: str):
        """Deliver a single webhook."""
        with SessionLocal() as db:
            delivery = db.get(m.WebhookDelivery, delivery_id)
            if not delivery:
                return
            
            webhook = db.get(m.WebhookConfig, delivery.webhook_id)
            if not webhook or not webhook.is_active:
                return
            
            delivery.attempt += 1
            delivery.last_attempt_at = datetime.utcnow()
            db.commit()
            
            try:
                signature = self._generate_signature(webhook.secret, delivery.payload)
                headers = {
                    "Content-Type": "application/json",
                    "X-Webhook-Signature": signature,
                    "X-Webhook-Event": delivery.event_type,
                    "X-Webhook-Delivery": delivery.id,
                    **webhook.headers,
                }
                
                async with httpx.AsyncClient(timeout=webhook.timeout_seconds) as client:
                    response = await client.post(
                        webhook.url,
                        json=delivery.payload,
                        headers=headers,
                    )
                
                delivery.response_status = response.status_code
                delivery.response_body = response.text[:1000] if response.text else None
                
                if 200 <= response.status_code < 300:
                    delivery.status = WebhookDeliveryStatus.DELIVERED
                    delivery.completed_at = datetime.utcnow()
                else:
                    await self._schedule_retry(db, delivery, webhook)
                    
            except Exception as e:
                delivery.error_message = str(e)
                await self._schedule_retry(db, delivery, webhook)
            
            db.commit()
    
    def _generate_signature(self, secret: str, payload: Dict) -> str:
        payload_bytes = json.dumps(payload, sort_keys=True, separators=(',', ':')).encode()
        return hmac.new(secret.encode(), payload_bytes, hashlib.sha256).hexdigest()
    
    async def _schedule_retry(self, db, delivery, webhook):
        if delivery.attempt >= webhook.max_retries:
            delivery.status = WebhookDeliveryStatus.ABANDONED
            return
        
        delivery.status = WebhookDeliveryStatus.RETRYING
        delay = webhook.retry_delay_seconds * (2 ** (delivery.attempt - 1))
        delivery.next_retry_at = datetime.utcnow() + timedelta(seconds=delay)
    
    async def retry_failed_deliveries(self, limit: int = 100):
        """Retry failed webhook deliveries."""
        with SessionLocal() as db:
            deliveries = db.scalars(
                select(m.WebhookDelivery).where(
                    m.WebhookDelivery.status.in_([
                        WebhookDeliveryStatus.FAILED,
                        WebhookDeliveryStatus.RETRYING,
                    ]),
                    m.WebhookDelivery.next_retry_at <= datetime.utcnow(),
                ).limit(limit)
            ).all()
            
            delivery_ids = [d.id for d in deliveries]
            import asyncio
            asyncio.create_task(self._deliver_webhooks(delivery_ids))
    
    async def get_delivery_status(self, delivery_id: str) -> Optional[WebhookDelivery]:
        """Get delivery status."""
        with SessionLocal() as db:
            delivery = db.get(m.WebhookDelivery, delivery_id)
            if not delivery:
                return None
            return WebhookDelivery(
                id=delivery.id,
                webhook_id=delivery.webhook_id,
                event_type=WebhookEventType(delivery.event_type),
                payload=delivery.payload,
                status=WebhookDeliveryStatus(delivery.status),
                attempt=delivery.attempt,
                last_attempt_at=delivery.last_attempt_at,
                next_retry_at=delivery.next_retry_at,
                response_status=delivery.response_status,
                response_body=delivery.response_body,
                error_message=delivery.error_message,
                created_at=delivery.created_at,
                completed_at=delivery.completed_at,
            )


# Event publishing integration
class EventPublisher:
    """Publishes domain events to webhooks and internal event bus."""
    
    def __init__(self, webhook_manager: WebhookManager):
        self.webhook_manager = webhook_manager
    
    async def publish(self, event: DomainEvent):
        """Publish event to event bus and webhooks."""
        # Publish to internal event bus
        await event_bus.publish(event)
        
        # Publish to webhooks
        event_type = self._map_event_type(event.event_type)
        if event_type:
            await self.webhook_manager.trigger_event(
                event_type,
                event.payload,
                event.aggregate_id,
            )
    
    def _map_event_type(self, event_type: str) -> Optional[WebhookEventType]:
        """Map internal event type to webhook event type."""
        mapping = {
            "job.created": WebhookEventType.JOB_CREATED,
            "job.updated": WebhookEventType.JOB_UPDATED,
            "job.published": WebhookEventType.JOB_PUBLISHED,
            "job.closed": WebhookEventType.JOB_CLOSED,
            "application.created": WebhookEventType.APPLICATION_CREATED,
            "application.submitted": WebhookEventType.APPLICATION_SUBMITTED,
            "application.status_changed": WebhookEventType.APPLICATION_STATUS_CHANGED,
            "application.withdrawn": WebhookEventType.APPLICATION_WITHDRAWN,
            "interview.scheduled": WebhookEventType.INTERVIEW_SCHEDULED,
            "interview.completed": WebhookEventType.INTERVIEW_COMPLETED,
            "interview.feedback_received": WebhookEventType.INTERVIEW_FEEDBACK_RECEIVED,
            "offer.extended": WebhookEventType.OFFER_EXTENDED,
            "offer.accepted": WebhookEventType.OFFER_ACCEPTED,
            "offer.declined": WebhookEventType.OFFER_DECLINED,
            "candidate.hired": WebhookEventType.CANDIDATE_HIRED,
            "candidate.rejected": WebhookEventType.CANDIDATE_REJECTED,
            "agency.verified": WebhookEventType.AGENCY_VERIFIED,
            "agency.suspended": WebhookEventType.AGENCY_SUSPENDED,
            "user.registered": WebhookEventType.USER_REGISTERED,
            "user.deactivated": WebhookEventType.USER_DEACTIVATED,
        }
        return mapping.get(event_type)