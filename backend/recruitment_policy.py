"""Shared policy for the recruitment lifecycle.

Keep workflow decisions here so API routes, workers, and future UI actions do
not invent slightly different meanings for the same status or score.
"""

from datetime import datetime

from sqlalchemy import func, select

PUBLIC_JOB_STATES = {"ACTIVE", "PUBLISHED"}
APPROVED_ACCOUNT_STATES = {"APPROVED", "VERIFIED"}
JOB_TERMINAL_STATES = {"CLOSED", "EXPIRED", "ARCHIVED"}

ELIGIBILITY_THRESHOLD = 50.0
AUTO_SHORTLIST_THRESHOLD = 75.0


def job_is_public(job, now: datetime | None = None) -> bool:
    """Return whether a job may be shown or applied to publicly."""
    if job.ignored or job.approval_status != "APPROVED" or job.lifecycle_status not in PUBLIC_JOB_STATES:
        return False
    now = now or datetime.utcnow()
    return not (job.auto_expire_enabled and job.expires_at and job.expires_at <= now)


def expire_job_if_needed(job, now: datetime | None = None) -> bool:
    """Transition an expired active job once and report whether it changed."""
    now = now or datetime.utcnow()
    if (
        job.auto_expire_enabled
        and job.expires_at
        and job.expires_at <= now
        and job.lifecycle_status in PUBLIC_JOB_STATES
    ):
        job.lifecycle_status = "EXPIRED"
        job.approval_status = "EXPIRED"
        return True
    return False


def score_decision(score: float | None, *, has_evidence: bool, excluded: bool = False) -> str:
    """Return a candidate-safe, explainable decision for a match snapshot."""
    if excluded:
        return "NOT_ELIGIBLE"
    if score is None or not has_evidence:
        return "MANUAL_REVIEW"
    if score >= AUTO_SHORTLIST_THRESHOLD:
        return "AUTO_SHORTLIST_RECOMMENDATION"
    if score >= ELIGIBILITY_THRESHOLD:
        return "ELIGIBLE_FOR_REVIEW"
    return "NOT_ELIGIBLE"


def enforce_posting_limit(db, subscriber_type: str, subscriber_id: str) -> None:
    """Enforce the plan's maximum active/draft job count."""
    from fastapi import HTTPException

    from backend import models as m
    from backend.subscription_service import SubscriptionService

    try:
        subscription = SubscriptionService.get_or_create_subscription(db, subscriber_type, subscriber_id)
    except ValueError:
        # Billing is optional in local development; verified posting still works
        # when no plan catalog has been initialized yet.
        return
    limit = subscription.allotments.get("jobs", -1)
    if limit is None or limit < 0:
        return
    if subscriber_type == "agency":
        active = (
            select(func.count())
            .select_from(m.Job)
            .where(
                m.Job.agency_id == subscriber_id,
                m.Job.lifecycle_status.in_(
                    ["DRAFT", "PENDING_REVIEW", "REVIEW", "APPROVED", "PUBLISHED", "ACTIVE", "PAUSED"]
                ),
            )
        )
    else:
        active = (
            select(func.count())
            .select_from(m.Job)
            .where(
                m.Job.organization_id == subscriber_id,
                m.Job.lifecycle_status.in_(
                    ["DRAFT", "PENDING_REVIEW", "REVIEW", "APPROVED", "PUBLISHED", "ACTIVE", "PAUSED"]
                ),
            )
        )
    if (db.scalar(active) or 0) >= limit:
        raise HTTPException(429, f"Your plan allows up to {limit} active job postings")
