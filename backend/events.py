"""Event-driven architecture foundation for future-proof microservices."""

import asyncio
import uuid
from abc import ABC, abstractmethod
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Set

from sqlalchemy.orm import Session

from backend import models as m
from backend.db import SessionLocal


class EventPriority(Enum):
    LOW = 0
    NORMAL = 1
    HIGH = 2
    CRITICAL = 3


@dataclass
class DomainEvent:
    """Base domain event with metadata for event sourcing."""

    event_type: str
    aggregate_id: str
    aggregate_type: str
    payload: Dict[str, Any]
    event_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: datetime = field(default_factory=datetime.utcnow)
    correlation_id: Optional[str] = None
    causation_id: Optional[str] = None
    version: int = 1
    metadata: Dict[str, Any] = field(default_factory=dict)
    priority: EventPriority = EventPriority.NORMAL

    def to_dict(self) -> Dict[str, Any]:
        return {
            "event_id": self.event_id,
            "event_type": self.event_type,
            "aggregate_id": self.aggregate_id,
            "aggregate_type": self.aggregate_type,
            "payload": self.payload,
            "timestamp": self.timestamp.isoformat(),
            "correlation_id": self.correlation_id,
            "causation_id": self.causation_id,
            "version": self.version,
            "metadata": self.metadata,
            "priority": self.priority.name,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "DomainEvent":
        return cls(
            event_id=data["event_id"],
            event_type=data["event_type"],
            aggregate_id=data["aggregate_id"],
            aggregate_type=data["aggregate_type"],
            payload=data["payload"],
            timestamp=datetime.fromisoformat(data["timestamp"]),
            correlation_id=data.get("correlation_id"),
            causation_id=data.get("causation_id"),
            version=data.get("version", 1),
            metadata=data.get("metadata", {}),
            priority=EventPriority[data.get("priority", "NORMAL")],
        )


class EventHandler(ABC):
    """Abstract event handler."""

    @property
    @abstractmethod
    def handled_events(self) -> Set[str]:
        """Event types this handler processes."""
        pass

    @abstractmethod
    async def handle(self, event: DomainEvent) -> None:
        """Process the event."""
        pass


class EventBus:
    """In-memory event bus with persistence and replay capabilities."""

    def __init__(self):
        self._handlers: Dict[str, List[EventHandler]] = defaultdict(list)
        self._subscriptions: Dict[str, List[Callable]] = defaultdict(list)
        self._event_store: List[DomainEvent] = []
        self._running = False
        self._queue: asyncio.Queue = asyncio.Queue()

    def register_handler(self, handler: EventHandler) -> None:
        for event_type in handler.handled_events:
            self._handlers[event_type].append(handler)

    def subscribe(self, event_type: str, callback: Callable) -> None:
        # Lifespans and reconnecting consumers may register the same callback
        # again. One logical subscription must produce one delivery.
        if callback not in self._subscriptions[event_type]:
            self._subscriptions[event_type].append(callback)

    def unsubscribe(self, event_type: str, callback: Callable) -> None:
        subscribers = self._subscriptions.get(event_type)
        if subscribers and callback in subscribers:
            subscribers.remove(callback)
            if not subscribers:
                del self._subscriptions[event_type]

    async def publish(self, event: DomainEvent) -> None:
        """Publish event to handlers and store."""
        self._event_store.append(event)

        # Persist to database
        await self._persist_event(event)

        # Dispatch to handlers
        handlers = self._handlers.get(event.event_type, [])
        for handler in handlers:
            try:
                await handler.handle(event)
            except Exception as e:
                # Log but don't fail other handlers
                print(f"Handler error for {event.event_type}: {e}")

        # Dispatch to subscriptions
        for callback in tuple(self._subscriptions.get(event.event_type, [])):
            try:
                await callback(event)
            except Exception:
                pass

        # Also dispatch to wildcard subscribers
        for callback in tuple(self._subscriptions.get("*", [])):
            try:
                await callback(event)
            except Exception:
                pass

    async def _persist_event(self, event: DomainEvent) -> None:
        """Persist event to database for audit/replay."""

        def _save():
            with SessionLocal() as db:
                db.add(
                    m.Audit(
                        user_id=event.metadata.get("user_id", "system"),
                        action=f"event.{event.event_type}",
                        target_id=event.aggregate_id,
                        detail={
                            "event_id": event.event_id,
                            "event_type": event.event_type,
                            "aggregate_type": event.aggregate_type,
                            "payload": event.payload,
                            "correlation_id": event.correlation_id,
                            "causation_id": event.causation_id,
                            "version": event.version,
                        },
                    )
                )
                db.commit()

        # Run in thread pool to avoid blocking
        await asyncio.get_event_loop().run_in_executor(None, _save)

    async def replay(self, aggregate_id: str, aggregate_type: str, from_version: int = 0) -> List[DomainEvent]:
        """Replay events for an aggregate (event sourcing)."""
        events = [
            e
            for e in self._event_store
            if e.aggregate_id == aggregate_id and e.aggregate_type == aggregate_type and e.version >= from_version
        ]
        return sorted(events, key=lambda e: e.version)

    async def get_events_for_aggregate(self, aggregate_id: str, aggregate_type: str) -> List[DomainEvent]:
        """Get all events for an aggregate."""
        return [e for e in self._event_store if e.aggregate_id == aggregate_id and e.aggregate_type == aggregate_type]


# Global event bus instance
event_bus = EventBus()


# ============================================
# Domain Events - Core Business Events
# ============================================


class UserEvents:
    REGISTERED = "user.registered"
    PROFILE_UPDATED = "user.profile_updated"
    ROLE_ASSIGNED = "user.role_assigned"
    ROLE_REMOVED = "user.role_removed"
    PASSWORD_CHANGED = "user.password_changed"
    MFA_ENABLED = "user.mfa_enabled"
    DEACTIVATED = "user.deactivated"


class JobEvents:
    CREATED = "job.created"
    UPDATED = "job.updated"
    SUBMITTED_FOR_REVIEW = "job.submitted_for_review"
    APPROVED = "job.approved"
    REJECTED = "job.rejected"
    PUBLISHED = "job.published"
    CLOSED = "job.closed"
    REOPENED = "job.reopened"
    EXPIRED = "job.expired"
    DUPLICATE_DETECTED = "job.duplicate_detected"


class ApplicationEvents:
    CREATED = "application.created"
    SUBMITTED = "application.submitted"
    STATUS_CHANGED = "application.status_changed"
    WITHDRAWN = "application.withdrawn"
    INTERVIEW_SCHEDULED = "application.interview_scheduled"
    OFFER_EXTENDED = "application.offer_extended"
    OFFER_ACCEPTED = "application.offer_accepted"
    OFFER_DECLINED = "application.offer_declined"
    HIRED = "application.hired"
    REJECTED = "application.rejected"


class OrganizationEvents:
    CREATED = "organization.created"
    UPDATED = "organization.updated"
    DELETED = "organization.deleted"
    SUBSCRIPTION_CHANGED = "organization.subscription_changed"
    BRANDING_UPDATED = "organization.branding_updated"


class AgencyEvents:
    CREATED = "agency.created"
    VERIFIED = "agency.verified"
    SUSPENDED = "agency.suspended"
    MEMBER_ADDED = "agency.member_added"
    MEMBER_REMOVED = "agency.member_removed"


class MatchingEvents:
    CALCULATED = "matching.calculated"
    THRESHOLD_EXCEEDED = "matching.threshold_exceeded"
    RECOMMENDATION_GENERATED = "matching.recommendation_generated"


class NotificationEvents:
    CREATED = "notification.created"
    DELIVERED = "notification.delivered"
    FAILED = "notification.failed"
    READ = "notification.read"


class BillingEvents:
    SUBSCRIPTION_CREATED = "billing.subscription_created"
    SUBSCRIPTION_UPDATED = "billing.subscription_updated"
    SUBSCRIPTION_CANCELLED = "billing.subscription_cancelled"
    INVOICE_GENERATED = "billing.invoice_generated"
    PAYMENT_RECEIVED = "billing.payment_received"
    PAYMENT_FAILED = "billing.payment_failed"
    USAGE_LIMIT_EXCEEDED = "billing.usage_limit_exceeded"


class SystemEvents:
    HEALTH_CHECK_FAILED = "system.health_check_failed"
    ALERT_FIRED = "system.alert_fired"
    ALERT_RESOLVED = "system.alert_resolved"
    METRIC_THRESHOLD_EXCEEDED = "system.metric_threshold_exceeded"


# ============================================
# Event Factory Helpers
# ============================================


def create_event(
    event_type: str,
    aggregate_id: str,
    aggregate_type: str,
    payload: Dict[str, Any],
    user_id: Optional[str] = None,
    correlation_id: Optional[str] = None,
    causation_id: Optional[str] = None,
    priority: EventPriority = EventPriority.NORMAL,
) -> DomainEvent:
    """Factory for creating domain events with common metadata."""
    metadata = {}
    if user_id:
        metadata["user_id"] = user_id
    return DomainEvent(
        event_type=event_type,
        aggregate_id=aggregate_id,
        aggregate_type=aggregate_type,
        payload=payload,
        correlation_id=correlation_id,
        causation_id=causation_id,
        metadata=metadata,
        priority=priority,
    )


# ============================================
# Saga Pattern for Distributed Transactions
# ============================================


class SagaStep:
    """Single step in a saga."""

    def __init__(
        self,
        name: str,
        execute: Callable,
        compensate: Callable,
    ):
        self.name = name
        self.execute = execute
        self.compensate = compensate


class Saga:
    """Saga orchestrator for long-running distributed transactions."""

    def __init__(self, name: str):
        self.name = name
        self.steps: List[SagaStep] = []
        self.executed_steps: List[SagaStep] = []

    def add_step(self, name: str, execute: Callable, compensate: Callable) -> "Saga":
        self.steps.append(SagaStep(name, execute, compensate))
        return self

    async def execute(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """Execute saga steps, compensating on failure."""
        for step in self.steps:
            try:
                result = await step.execute(context)
                context[step.name] = result
                self.executed_steps.append(step)
            except Exception as e:
                # Compensate in reverse order
                await self._compensate(context)
                raise SagaExecutionError(f"Saga {self.name} failed at step {step.name}: {e}") from e
        return context

    async def _compensate(self, context: Dict[str, Any]) -> None:
        for step in reversed(self.executed_steps):
            try:
                await step.compensate(context)
            except Exception as e:
                print(f"Compensation failed for {step.name}: {e}")


class SagaExecutionError(Exception):
    pass


# ============================================
# Outbox Pattern for Reliable Event Publishing
# ============================================


class OutboxEvent:
    """Event stored in outbox for reliable publishing."""

    def __init__(
        self,
        event_type: str,
        aggregate_id: str,
        aggregate_type: str,
        payload: Dict[str, Any],
        correlation_id: Optional[str] = None,
    ):
        self.id = str(uuid.uuid4())
        self.event_type = event_type
        self.aggregate_id = aggregate_id
        self.aggregate_type = aggregate_type
        self.payload = payload
        self.correlation_id = correlation_id
        self.created_at = datetime.utcnow()
        self.published_at: Optional[datetime] = None
        self.retry_count = 0
        self.error: Optional[str] = None


class OutboxRepository:
    """Database-backed outbox for reliable event publishing."""

    def __init__(self, db: Session):
        self.db = db

    def add(self, event: OutboxEvent) -> None:
        outbox = m.Audit(
            user_id="system",
            action=f"outbox.{event.event_type}",
            target_id=event.aggregate_id,
            detail={
                "outbox_id": event.id,
                "event_type": event.event_type,
                "aggregate_type": event.aggregate_type,
                "payload": event.payload,
                "correlation_id": event.correlation_id,
                "created_at": event.created_at.isoformat(),
            },
        )
        self.db.add(outbox)
        self.db.flush()

    def get_unpublished(self, limit: int = 100) -> List[OutboxEvent]:
        # In real implementation, query outbox table
        # For now, return empty as we use direct publishing
        return []

    def mark_published(self, outbox_id: str) -> None:
        pass  # Update outbox record

    def mark_failed(self, outbox_id: str, error: str) -> None:
        pass  # Update outbox record with error


# ============================================
# CQRS Read Model Projections
# ============================================


class ReadModelProjector:
    """Project events into read models for CQRS queries."""

    def __init__(self, db: Session):
        self.db = db

    def project(self, event: DomainEvent) -> None:
        """Update read models based on event."""
        projector_method = getattr(self, f"_project_{event.event_type.replace('.', '_')}", None)
        if projector_method:
            projector_method(event)

    def _project_user_registered(self, event: DomainEvent) -> None:
        pass  # Update user read model

    def _project_job_published(self, event: DomainEvent) -> None:
        pass  # Update job search index

    def _project_application_status_changed(self, event: DomainEvent) -> None:
        pass  # Update application dashboard

    def _project_subscription_created(self, event: DomainEvent) -> None:
        pass  # Update billing dashboard
