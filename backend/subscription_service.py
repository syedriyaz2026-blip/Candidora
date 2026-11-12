"""Unified subscription service for organizations, agencies, and users."""

from datetime import datetime, timedelta
from typing import Any, Dict, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend import models as m
from backend.events import BillingEvents, create_event
from backend.platform_governance import record_usage_event


class PaymentProviderUnavailable(ValueError):
    """Raised when a paid entitlement change cannot be provider-verified."""


class SubscriptionService:
    """Unified subscription management for organizations, agencies, and users."""

    VALID_SUBSCRIBER_TYPES = {"organization", "agency", "user"}

    @staticmethod
    def get_subscriber_entity(db: Session, subscriber_type: str, subscriber_id: str):
        """Get the subscriber entity (organization, agency, or user)."""
        if subscriber_type == "organization":
            return db.get(m.Organization, subscriber_id)
        elif subscriber_type == "agency":
            return db.get(m.Agency, subscriber_id)
        elif subscriber_type == "user":
            return db.get(m.User, subscriber_id)
        return None

    @staticmethod
    def validate_subscriber(db: Session, subscriber_type: str, subscriber_id: str) -> bool:
        """Validate that a subscriber exists and is valid."""
        entity = SubscriptionService.get_subscriber_entity(db, subscriber_type, subscriber_id)
        if not entity:
            return False
        if subscriber_type == "agency" and entity.status not in {"VERIFIED", "APPROVED"}:
            return False
        if subscriber_type == "organization" and entity.status not in {"ACTIVE", "APPROVED", "VERIFIED"}:
            return False
        if subscriber_type == "user" and not entity.active:
            return False
        return True

    @staticmethod
    def get_default_plan(db: Session, subscriber_type: str) -> Optional[m.SubscriptionPlan]:
        """Get the default free plan for a subscriber type."""
        return db.scalar(
            select(m.SubscriptionPlan).where(
                m.SubscriptionPlan.target_entity_type == subscriber_type,
                m.SubscriptionPlan.is_default_for_entity.is_(True),
                m.SubscriptionPlan.is_active.is_(True),
            )
        )

    @staticmethod
    def get_or_create_subscription(
        db: Session,
        subscriber_type: str,
        subscriber_id: str,
        plan_id: Optional[str] = None,
        actor_user_id: Optional[str] = None,
    ) -> m.Subscription:
        """Get existing subscription or create a new one with default plan."""
        # Check for existing subscription
        existing = db.scalar(
            select(m.Subscription).where(
                m.Subscription.subscriber_type == subscriber_type,
                m.Subscription.subscriber_id == subscriber_id,
            )
        )
        if existing:
            return existing

        # Validate subscriber
        if not SubscriptionService.validate_subscriber(db, subscriber_type, subscriber_id):
            raise ValueError(f"Invalid {subscriber_type} subscriber")

        # Get plan
        if plan_id:
            plan = db.get(m.SubscriptionPlan, plan_id)
            if not plan or not plan.is_active:
                raise ValueError("Plan not found or inactive")
            if plan.target_entity_type != subscriber_type:
                raise ValueError("Plan not compatible with subscriber type")
        else:
            plan = SubscriptionService.get_default_plan(db, subscriber_type)
            if not plan:
                raise ValueError(f"No default plan found for {subscriber_type}")

        if plan.price_monthly > 0:
            raise PaymentProviderUnavailable(
                "Paid subscriptions are unavailable until a verified payment provider is configured"
            )

        # Create subscription
        now = datetime.utcnow()
        period_end = now + timedelta(days=30)

        subscription = m.Subscription(
            subscriber_type=subscriber_type,
            subscriber_id=subscriber_id,
            plan_id=plan.id,
            status="ACTIVE",
            billing_cycle="monthly",
            current_period_start=now,
            current_period_end=period_end,
            trial_end=None,
            allotments=plan.limits.copy() if plan.limits else {},
        )
        db.add(subscription)
        db.flush()

        # Initialize usage records
        for metric, limit in (plan.limits or {}).items():
            period = now.strftime("%Y-%m")
            db.add(
                m.UsageRecord(
                    subscription_id=subscription.id,
                    subscriber_type=subscriber_type,
                    subscriber_id=subscriber_id,
                    metric=metric,
                    period=period,
                    used=0,
                    limit=limit,
                )
            )

        # Publish event
        event = create_event(
            BillingEvents.SUBSCRIPTION_CREATED,
            subscription.id,
            "Subscription",
            {
                "subscriber_type": subscriber_type,
                "subscriber_id": subscriber_id,
                "plan_id": plan.id,
                "plan_name": plan.name,
            },
        )
        event_user_id = SubscriptionService._event_user_id(db, subscriber_type, subscriber_id, actor_user_id)
        if event_user_id:
            db.add(
                m.Task(
                    user_id=event_user_id,
                    kind="publish_event",
                    target_id=event.event_id,
                    max_attempts=3,
                )
            )

        return subscription

    @staticmethod
    def change_plan(
        db: Session,
        subscription_id: str,
        new_plan_id: str,
        prorate: bool = True,
        actor_user_id: Optional[str] = None,
    ) -> m.Subscription:
        """Change subscription plan."""
        subscription = db.get(m.Subscription, subscription_id)
        if not subscription:
            raise ValueError("Subscription not found")

        new_plan = db.get(m.SubscriptionPlan, new_plan_id)
        if not new_plan or not new_plan.is_active:
            raise ValueError("New plan not found or inactive")
        if new_plan.target_entity_type != subscription.subscriber_type:
            raise ValueError("Plan not compatible with subscriber type")
        if new_plan.price_monthly > 0:
            raise PaymentProviderUnavailable(
                "Paid plan changes are unavailable until a verified payment provider is configured"
            )

        old_plan = db.get(m.SubscriptionPlan, subscription.plan_id)
        new_limits = new_plan.limits if new_plan else {}

        # Update allotments
        subscription.allotments = new_limits.copy()
        subscription.plan_id = new_plan.id

        # Update usage records for current period
        period = datetime.utcnow().strftime("%Y-%m")
        for metric, limit in new_limits.items():
            usage = db.scalar(
                select(m.UsageRecord).where(
                    m.UsageRecord.subscription_id == subscription.id,
                    m.UsageRecord.metric == metric,
                    m.UsageRecord.period == period,
                )
            )
            if usage:
                usage.limit = limit
            else:
                db.add(
                    m.UsageRecord(
                        subscription_id=subscription.id,
                        subscriber_type=subscription.subscriber_type,
                        subscriber_id=subscription.subscriber_id,
                        metric=metric,
                        period=period,
                        used=0,
                        limit=limit,
                    )
                )

        # Publish event
        event = create_event(
            BillingEvents.SUBSCRIPTION_UPDATED,
            subscription.id,
            "Subscription",
            {
                "old_plan_id": old_plan.id if old_plan else None,
                "new_plan_id": new_plan.id,
                "prorate": prorate,
            },
        )
        event_user_id = SubscriptionService._event_user_id(
            db, subscription.subscriber_type, subscription.subscriber_id, actor_user_id
        )
        if event_user_id:
            db.add(m.Task(user_id=event_user_id, kind="publish_event", target_id=event.event_id))

        return subscription

    @staticmethod
    def cancel_subscription(
        db: Session,
        subscription_id: str,
        immediate: bool = False,
        actor_user_id: Optional[str] = None,
    ) -> m.Subscription:
        """Cancel subscription."""
        subscription = db.get(m.Subscription, subscription_id)
        if not subscription:
            raise ValueError("Subscription not found")

        if immediate:
            subscription.status = "CANCELLED"
            subscription.cancelled_at = datetime.utcnow()
        else:
            subscription.cancel_at_period_end = True
            subscription.cancelled_at = datetime.utcnow()

        event = create_event(
            BillingEvents.SUBSCRIPTION_CANCELLED, subscription.id, "Subscription", {"immediate": immediate}
        )
        event_user_id = SubscriptionService._event_user_id(
            db, subscription.subscriber_type, subscription.subscriber_id, actor_user_id
        )
        if event_user_id:
            db.add(m.Task(user_id=event_user_id, kind="publish_event", target_id=event.event_id))

        return subscription

    @staticmethod
    def _event_user_id(
        db: Session,
        subscriber_type: str,
        subscriber_id: str,
        actor_user_id: Optional[str] = None,
    ) -> Optional[str]:
        """Choose a real user owner for the user-scoped worker queue."""
        if actor_user_id and db.get(m.User, actor_user_id):
            return actor_user_id
        if subscriber_type == "user" and db.get(m.User, subscriber_id):
            return subscriber_id
        if subscriber_type == "agency":
            agency = db.get(m.Agency, subscriber_id)
            if agency and agency.owner_user_id and db.get(m.User, agency.owner_user_id):
                return agency.owner_user_id
        if subscriber_type == "organization":
            return db.scalar(
                select(m.User.id).where(
                    m.User.organization_id == subscriber_id,
                    m.User.active.is_(True),
                )
            )
        return None

    @staticmethod
    def check_allotment(
        db: Session,
        subscriber_type: str,
        subscriber_id: str,
        metric: str,
        amount: int = 1,
    ) -> bool:
        """Check if subscriber has enough allotment for a metric."""
        subscription = db.scalar(
            select(m.Subscription).where(
                m.Subscription.subscriber_type == subscriber_type,
                m.Subscription.subscriber_id == subscriber_id,
                m.Subscription.status.in_(["ACTIVE", "TRIAL"]),
            )
        )
        if not subscription:
            return False

        # Check allotment
        allotment = subscription.allotments.get(metric, 0)
        if allotment == 0:
            return False  # Zero means the feature is not included.

        # Check current usage
        period = datetime.utcnow().strftime("%Y-%m")
        usage = db.scalar(
            select(m.UsageRecord).where(
                m.UsageRecord.subscription_id == subscription.id,
                m.UsageRecord.metric == metric,
                m.UsageRecord.period == period,
            )
        )
        current_used = usage.used if usage else 0

        return allotment < 0 or (current_used + amount) <= allotment

    @staticmethod
    def consume_allotment_idempotent(
        db: Session,
        subscriber_type: str,
        subscriber_id: str,
        metric: str,
        amount: int,
        idempotency_key: str,
        source_action: str = "",
    ) -> dict:
        """Consume a metered entitlement exactly once for an idempotency key."""
        event, duplicate = record_usage_event(
            db,
            subscriber_type=subscriber_type,
            subscriber_id=subscriber_id,
            feature=metric,
            quantity=amount,
            idempotency_key=idempotency_key,
            source_action=source_action,
        )
        if duplicate:
            return {"ok": True, "duplicate": True, "event_id": event.id, "consumed": 0}
        subscription = db.scalar(
            select(m.Subscription).where(
                m.Subscription.subscriber_type == subscriber_type,
                m.Subscription.subscriber_id == subscriber_id,
                m.Subscription.status.in_(["ACTIVE", "TRIAL"]),
            )
        )
        if not subscription or not SubscriptionService.check_allotment(
            db, subscriber_type, subscriber_id, metric, amount
        ):
            db.delete(event)
            db.commit()
            return {"ok": False, "duplicate": False, "event_id": None, "consumed": 0}
        event.subscription_id = subscription.id
        period = datetime.utcnow().strftime("%Y-%m")
        usage = db.scalar(
            select(m.UsageRecord).where(
                m.UsageRecord.subscription_id == subscription.id,
                m.UsageRecord.metric == metric,
                m.UsageRecord.period == period,
            )
        )
        if usage:
            usage.used += amount
        else:
            plan = db.get(m.SubscriptionPlan, subscription.plan_id)
            limit = plan.limits.get(metric, 0) if plan else 0
            db.add(
                m.UsageRecord(
                    subscription_id=subscription.id,
                    subscriber_type=subscriber_type,
                    subscriber_id=subscriber_id,
                    metric=metric,
                    period=period,
                    used=amount,
                    limit=limit,
                )
            )
        db.commit()
        return {"ok": True, "duplicate": False, "event_id": event.id, "consumed": amount}

    @staticmethod
    def consume_allotment(
        db: Session,
        subscriber_type: str,
        subscriber_id: str,
        metric: str,
        amount: int = 1,
    ) -> bool:
        """Consume allotment for a metric."""
        if not SubscriptionService.check_allotment(db, subscriber_type, subscriber_id, metric, amount):
            return False

        subscription = db.scalar(
            select(m.Subscription).where(
                m.Subscription.subscriber_type == subscriber_type,
                m.Subscription.subscriber_id == subscriber_id,
                m.Subscription.status.in_(["ACTIVE", "TRIAL"]),
            )
        )
        if not subscription:
            return False

        period = datetime.utcnow().strftime("%Y-%m")
        usage = db.scalar(
            select(m.UsageRecord).where(
                m.UsageRecord.subscription_id == subscription.id,
                m.UsageRecord.metric == metric,
                m.UsageRecord.period == period,
            )
        )
        if usage:
            usage.used += amount
        else:
            # Get limit from plan
            plan = db.get(m.SubscriptionPlan, subscription.plan_id)
            limit = plan.limits.get(metric, 0) if plan else 0
            db.add(
                m.UsageRecord(
                    subscription_id=subscription.id,
                    subscriber_type=subscriber_type,
                    subscriber_id=subscriber_id,
                    metric=metric,
                    period=period,
                    used=amount,
                    limit=limit,
                )
            )

        db.commit()
        return True

    @staticmethod
    def get_subscription_status(db: Session, subscriber_type: str, subscriber_id: str) -> Dict[str, Any]:
        """Get comprehensive subscription status for a subscriber."""
        subscription = db.scalar(
            select(m.Subscription).where(
                m.Subscription.subscriber_type == subscriber_type,
                m.Subscription.subscriber_id == subscriber_id,
            )
        )

        if not subscription:
            return {
                "has_subscription": False,
                "subscriber_type": subscriber_type,
                "plan": None,
                "status": "NONE",
                "allotments": {},
                "usage": {},
            }

        plan = db.get(m.SubscriptionPlan, subscription.plan_id) if subscription.plan_id else None

        # Get usage for current period
        period = datetime.utcnow().strftime("%Y-%m")
        usage_records = db.scalars(
            select(m.UsageRecord).where(
                m.UsageRecord.subscription_id == subscription.id,
                m.UsageRecord.period == period,
            )
        ).all()

        usage = {u.metric: {"used": u.used, "limit": u.limit} for u in usage_records}

        return {
            "has_subscription": True,
            "subscriber_type": subscriber_type,
            "subscription_id": subscription.id,
            "plan": {
                "id": plan.id,
                "name": plan.name,
                "display_name": plan.display_name,
                "price_monthly": plan.price_monthly,
                "price_yearly": plan.price_yearly,
                "currency": plan.currency,
            }
            if plan
            else None,
            "status": subscription.status,
            "billing_cycle": subscription.billing_cycle,
            "current_period_start": subscription.current_period_start.isoformat(),
            "current_period_end": subscription.current_period_end.isoformat(),
            "cancel_at_period_end": subscription.cancel_at_period_end,
            "trial_end": subscription.trial_end.isoformat() if subscription.trial_end else None,
            "allotments": subscription.allotments,
            "usage": usage,
        }

    @staticmethod
    def initialize_default_plans(db: Session) -> None:
        """Initialize default subscription plans for all entity types."""
        plans = [
            # Organization plans
            {
                "name": "org_free",
                "display_name": "Free",
                "description": "Free tier for individual companies",
                "target_entity_type": "organization",
                "price_monthly": 0,
                "price_yearly": 0,
                "currency": "INR",
                "features": {"resume_upload": True, "job_search": True, "basic_matching": True},
                "limits": {"resumes": 3, "jobs": 50, "applications": 10, "ai_credits": 5, "team_members": 1},
                "is_active": True,
                "sort_order": 0,
                "is_default_for_entity": True,
            },
            {
                "name": "org_professional",
                "display_name": "Professional",
                "description": "For growing companies",
                "target_entity_type": "organization",
                "price_monthly": 2999,
                "price_yearly": 29990,
                "currency": "INR",
                "features": {
                    "resume_upload": True,
                    "job_search": True,
                    "advanced_matching": True,
                    "ai_analysis": True,
                    "workflow_automation": True,
                },
                "limits": {"resumes": 10, "jobs": 500, "applications": 100, "ai_credits": 50, "team_members": 5},
                "is_active": True,
                "sort_order": 1,
                "is_default_for_entity": False,
            },
            {
                "name": "org_enterprise",
                "display_name": "Enterprise",
                "description": "For large organizations",
                "target_entity_type": "organization",
                "price_monthly": 9999,
                "price_yearly": 99990,
                "currency": "INR",
                "features": {
                    "unlimited_everything": True,
                    "white_label": True,
                    "sso": True,
                    "dedicated_support": True,
                    "custom_integrations": True,
                },
                "limits": {"resumes": -1, "jobs": -1, "applications": -1, "ai_credits": -1, "team_members": 50},
                "is_active": True,
                "sort_order": 2,
                "is_default_for_entity": False,
            },
            # Agency plans
            {
                "name": "agency_free",
                "display_name": "Agency Free",
                "description": "Free tier for agencies",
                "target_entity_type": "agency",
                "price_monthly": 0,
                "price_yearly": 0,
                "currency": "INR",
                "features": {"job_posting": True, "candidate_management": True, "basic_analytics": True},
                "limits": {"jobs": 5, "recruiters": 2, "placements": 10, "ai_credits": 10},
                "is_active": True,
                "sort_order": 10,
                "is_default_for_entity": True,
            },
            {
                "name": "agency_starter",
                "display_name": "Agency Starter",
                "description": "For small agencies",
                "target_entity_type": "agency",
                "price_monthly": 4999,
                "price_yearly": 49990,
                "currency": "INR",
                "features": {
                    "job_posting": True,
                    "candidate_management": True,
                    "advanced_analytics": True,
                    "branded_portal": True,
                },
                "limits": {"jobs": 25, "recruiters": 5, "placements": 50, "ai_credits": 100},
                "is_active": True,
                "sort_order": 11,
                "is_default_for_entity": False,
            },
            {
                "name": "agency_pro",
                "display_name": "Agency Pro",
                "description": "For growing agencies",
                "target_entity_type": "agency",
                "price_monthly": 14999,
                "price_yearly": 149990,
                "currency": "INR",
                "features": {
                    "unlimited_jobs": True,
                    "team_collaboration": True,
                    "advanced_reporting": True,
                    "api_access": True,
                    "white_label": True,
                },
                "limits": {"jobs": -1, "recruiters": 20, "placements": -1, "ai_credits": 500},
                "is_active": True,
                "sort_order": 12,
                "is_default_for_entity": False,
            },
            # User plans
            {
                "name": "user_free",
                "display_name": "Free",
                "description": "Free tier for individual job seekers",
                "target_entity_type": "user",
                "price_monthly": 0,
                "price_yearly": 0,
                "currency": "INR",
                "features": {
                    "resume_upload": True,
                    "job_search": True,
                    "basic_matching": True,
                    "application_tracking": True,
                },
                "limits": {"resumes": 2, "saved_jobs": 20, "applications": 10, "ai_credits": 5},
                "is_active": True,
                "sort_order": 20,
                "is_default_for_entity": True,
            },
            {
                "name": "user_premium",
                "display_name": "Premium",
                "description": "For serious job seekers",
                "target_entity_type": "user",
                "price_monthly": 499,
                "price_yearly": 4990,
                "currency": "INR",
                "features": {
                    "unlimited_resumes": True,
                    "advanced_matching": True,
                    "ai_resume_analysis": True,
                    "interview_prep": True,
                    "salary_insights": True,
                },
                "limits": {"resumes": 10, "saved_jobs": -1, "applications": -1, "ai_credits": 50},
                "is_active": True,
                "sort_order": 21,
                "is_default_for_entity": False,
            },
        ]

        for plan_data in plans:
            existing = db.scalar(select(m.SubscriptionPlan).where(m.SubscriptionPlan.name == plan_data["name"]))
            if not existing:
                plan = m.SubscriptionPlan(**plan_data)
                db.add(plan)
        db.commit()
