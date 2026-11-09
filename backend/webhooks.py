"""Webhook/Event system for third-party integrations."""

import hashlib
import hmac
import ipaddress
import json
import logging
import socket
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Dict, List, Optional
from urllib.parse import urlsplit

import httpcore
import httpx
from httpcore._backends.auto import AutoBackend
from sqlalchemy import select

from backend import models as m
from backend.db import SessionLocal
from backend.events import DomainEvent, event_bus
from backend.security import decrypt, encrypt

logger = logging.getLogger(__name__)

PROTECTED_WEBHOOK_HEADERS = {
    "content-type",
    "content-length",
    "host",
    "x-webhook-signature",
    "x-webhook-event",
    "x-webhook-delivery",
}


def resolve_public_webhook_url(url: str) -> tuple[str, str, str, int]:
    """Resolve a webhook once and return a public address that can be pinned."""
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("Webhook URL must be an HTTPS URL without embedded credentials")
    hostname = parsed.hostname.rstrip(".").casefold()
    if hostname == "localhost" or hostname.endswith((".localhost", ".local", ".internal")):
        raise ValueError("Webhook URL must use a public destination")
    try:
        addresses = {item[4][0].split("%", 1)[0] for item in socket.getaddrinfo(hostname, parsed.port or 443)}
    except socket.gaierror:
        raise ValueError("Webhook destination could not be resolved") from None
    if not addresses or any(not ipaddress.ip_address(address).is_global for address in addresses):
        raise ValueError("Webhook URL must resolve only to public IP addresses")
    return url, hostname, sorted(addresses)[0], parsed.port or 443


def validate_webhook_url(url: str) -> str:
    """Reject webhook destinations that can reach local or reserved network resources."""
    return resolve_public_webhook_url(url)[0]


class PinnedNetworkBackend(httpcore.AsyncNetworkBackend):
    """Connect only to the address approved by webhook URL validation."""

    def __init__(self, expected_host: str, pinned_ip: str):
        self.expected_host = expected_host.casefold()
        self.pinned_ip = pinned_ip
        self._backend = AutoBackend()

    async def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        local_address: str | None = None,
        socket_options=None,
    ):
        normalized_host = host.decode() if isinstance(host, bytes) else host
        if normalized_host.rstrip(".").casefold() != self.expected_host:
            raise OSError("Webhook transport attempted an unvalidated host")
        return await self._backend.connect_tcp(
            self.pinned_ip,
            port,
            timeout=timeout,
            local_address=local_address,
            socket_options=socket_options,
        )

    async def connect_unix_socket(self, path, timeout=None, socket_options=None):
        raise OSError("Webhook transport does not support Unix sockets")

    async def sleep(self, seconds: float):
        await self._backend.sleep(seconds)


class PinnedAsyncHTTPTransport(httpx.AsyncHTTPTransport):
    """HTTPX transport preserving the URL hostname for Host, SNI and TLS validation."""

    def __init__(self, expected_host: str, pinned_ip: str):
        self._pool = httpcore.AsyncConnectionPool(
            ssl_context=httpx.create_ssl_context(verify=True, trust_env=False),
            max_connections=1,
            max_keepalive_connections=0,
            http1=True,
            http2=False,
            retries=0,
            network_backend=PinnedNetworkBackend(expected_host, pinned_ip),
        )


def _sanitize_webhook_headers(headers: Dict[str, str]) -> Dict[str, str]:
    if len(headers) > 20:
        raise ValueError("At most 20 custom webhook headers are allowed")
    sanitized = {}
    for name, value in headers.items():
        normalized_name = str(name).strip()
        normalized_value = str(value).strip()
        if (
            not normalized_name
            or normalized_name.casefold() in PROTECTED_WEBHOOK_HEADERS
            or any(character in normalized_name + normalized_value for character in "\r\n")
            or len(normalized_name) > 100
            or len(normalized_value) > 1000
        ):
            raise ValueError("Webhook headers contain a protected or invalid value")
        sanitized[normalized_name] = normalized_value
    return sanitized


def encode_webhook_headers(headers: Dict[str, str]) -> dict:
    sanitized = _sanitize_webhook_headers(headers)
    return {"encrypted": encrypt(sanitized)} if sanitized else {}


def decode_webhook_headers(headers: dict | None) -> Dict[str, str]:
    if not headers:
        return {}
    if set(headers) == {"encrypted"}:
        try:
            return _sanitize_webhook_headers(json.loads(decrypt(headers["encrypted"])))
        except Exception:
            raise ValueError("Stored webhook headers could not be decrypted") from None
    # Read legacy plaintext records safely; the next update rewrites them encrypted.
    return _sanitize_webhook_headers(headers)


def encode_webhook_secret(secret: str) -> str:
    return "encrypted:v1:" + encrypt(secret.encode())


def decode_webhook_secret(secret: str) -> str:
    if secret.startswith("encrypted:v1:"):
        return decrypt(secret.removeprefix("encrypted:v1:")).decode()
    return secret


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
    organization_id: Optional[str] = None
    agency_id: Optional[str] = None
    created_by_user_id: Optional[str] = None
    event_version: str = "1"
    version: int = 1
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
    organization_id: Optional[str] = None
    agency_id: Optional[str] = None
    event_version: str = "1"


class WebhookManager:
    """Manages webhook subscriptions and deliveries."""

    def __init__(self):
        pass

    async def register_webhook(
        self,
        url: str,
        events: List[WebhookEventType],
        secret: Optional[str] = None,
        timeout_seconds: int = 30,
        max_retries: int = 5,
        headers: Optional[Dict[str, str]] = None,
        organization_id: Optional[str] = None,
        agency_id: Optional[str] = None,
        created_by_user_id: Optional[str] = None,
        event_version: str = "1",
    ) -> WebhookConfig:
        """Register a new webhook."""
        with SessionLocal() as db:
            validated_url = validate_webhook_url(url)
            if organization_id and agency_id:
                raise ValueError("A webhook may belong to an organization or an agency, not both")
            if not event_version.strip() or len(event_version) > 20:
                raise ValueError("Webhook event version must be between 1 and 20 characters")
            secret = secret or self._generate_secret()
            if len(secret) < 32 or len(secret) > 200:
                raise ValueError("Webhook secret must contain between 32 and 200 characters")
            config = m.WebhookConfig(
                url=validated_url,
                events=[e.value for e in events],
                secret=encode_webhook_secret(secret),
                is_active=True,
                timeout_seconds=timeout_seconds,
                max_retries=max_retries,
                headers=encode_webhook_headers(headers or {}),
                organization_id=organization_id,
                agency_id=agency_id,
                created_by_user_id=created_by_user_id,
                event_version=event_version.strip(),
                version=1,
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
            secret="",
            is_active=model.is_active,
            timeout_seconds=model.timeout_seconds,
            max_retries=model.max_retries,
            retry_delay_seconds=model.retry_delay_seconds,
            headers={},
            organization_id=model.organization_id,
            agency_id=model.agency_id,
            created_by_user_id=model.created_by_user_id,
            event_version=model.event_version,
            version=model.version,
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
        organization_id: Optional[str] = None,
        agency_id: Optional[str] = None,
        event_version: Optional[str] = None,
    ) -> List[str]:
        """Trigger webhook event for all matching subscriptions."""
        organization_id = organization_id or payload.get("organization_id") or payload.get("organizationId")
        agency_id = agency_id or payload.get("agency_id") or payload.get("agencyId")
        with SessionLocal() as db:
            # Never persist arbitrary payload strings into tenant foreign keys.
            # Unknown context cannot match a tenant-owned subscription and is
            # therefore treated as a platform/unscoped event.
            if organization_id and not db.get(m.Organization, organization_id):
                organization_id = None
            if agency_id and not db.get(m.Agency, agency_id):
                agency_id = None
            candidates = db.scalars(
                select(m.WebhookConfig).where(
                    m.WebhookConfig.is_active, m.WebhookConfig.events.contains([event_type.value])
                )
            ).all()
            webhooks = [
                webhook
                for webhook in candidates
                if (webhook.organization_id is None and webhook.agency_id is None)
                or (webhook.organization_id is not None and webhook.organization_id == organization_id)
                or (webhook.agency_id is not None and webhook.agency_id == agency_id)
            ]

            delivery_ids = []
            for webhook in webhooks:
                delivery = m.WebhookDelivery(
                    webhook_id=webhook.id,
                    event_type=event_type.value,
                    payload=payload,
                    status=WebhookDeliveryStatus.PENDING,
                    attempt=0,
                    organization_id=organization_id,
                    agency_id=agency_id,
                    event_version=event_version or webhook.event_version,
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
                validated_url, validated_host, validated_ip, _validated_port = resolve_public_webhook_url(webhook.url)
                signature = self._generate_signature(decode_webhook_secret(webhook.secret), delivery.payload)
                headers = {
                    **decode_webhook_headers(webhook.headers),
                    "Content-Type": "application/json",
                    "X-Webhook-Signature": signature,
                    "X-Webhook-Event": delivery.event_type,
                    "X-Webhook-Delivery": delivery.id,
                    "X-Webhook-Version": delivery.event_version,
                }

                async with httpx.AsyncClient(
                    timeout=webhook.timeout_seconds,
                    follow_redirects=False,
                    trust_env=False,
                    transport=PinnedAsyncHTTPTransport(validated_host, validated_ip),
                ) as client:
                    response = await client.post(
                        validated_url,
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
        payload_bytes = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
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
                select(m.WebhookDelivery)
                .where(
                    m.WebhookDelivery.status.in_(
                        [
                            WebhookDeliveryStatus.FAILED,
                            WebhookDeliveryStatus.RETRYING,
                        ]
                    ),
                    m.WebhookDelivery.next_retry_at <= datetime.utcnow(),
                )
                .limit(limit)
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
                organization_id=delivery.organization_id,
                agency_id=delivery.agency_id,
                event_version=delivery.event_version,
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
