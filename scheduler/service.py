"""Database-configured daily schedules and durable outbox dispatch."""

import argparse
import logging
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs
from zoneinfo import ZoneInfo

from sqlalchemy import delete, func, or_, select, update

from backend import models as m
from backend.db import SessionLocal
from backend.security import audit
from backend.services import enqueue_run, notify

logger = logging.getLogger(__name__)


def next_occurrence(hour, minute, zone, now=None):
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    local = now.astimezone(ZoneInfo(zone))
    candidate = local.replace(hour=hour, minute=minute, second=0, microsecond=0, fold=0)
    if candidate <= local:
        candidate += timedelta(days=1)
    # Round-trip normalizes nonexistent DST times to the next real instant.
    return candidate.astimezone(timezone.utc).replace(tzinfo=None)


def heartbeat(db, service):
    row = db.scalar(select(m.Heartbeat).where(m.Heartbeat.service == service))
    if not row:
        row = m.Heartbeat(service=service)
        db.add(row)
    row.seen_at = m.utcnow()
    db.commit()


def tick(db):
    from backend.summary import publish_daily_summaries

    now = m.utcnow()
    schedules = db.scalars(
        select(m.Schedule)
        .where(m.Schedule.enabled.is_(True), m.Schedule.next_run <= now)
        .with_for_update(skip_locked=True)
    ).all()
    runs = []
    for schedule in schedules:
        role = db.get(m.Role, schedule.role_id)
        if role and role.enabled:
            run = enqueue_run(db, schedule.user_id, role.id)
            runs.append(run.id)
            schedule.last_run = now
        schedule.next_run = next_occurrence(schedule.hour, schedule.minute, schedule.timezone)
    db.commit()
    heartbeat(db, "scheduler")
    publish_daily_summaries(db)
    publish_saved_search_alerts(db)
    publish_interview_reminders(db)
    enforce_product_event_retention(db)
    handle_job_expiry(db, now)
    expire_agency_authorizations(db, now)
    expire_application_review_sla(db, now)
    expire_support_sla(db, now)
    return runs


def expire_support_sla(db, now=None):
    """Mark overdue open support tickets once and notify the requester/assignee."""
    now = now or m.utcnow()
    from backend.support.models import SupportTicket

    rows = db.scalars(
        select(SupportTicket).where(
            SupportTicket.sla_due_at.is_not(None),
            SupportTicket.sla_due_at <= now,
            SupportTicket.sla_breached_at.is_(None),
            SupportTicket.status.not_in(["RESOLVED", "CLOSED"]),
        )
    ).all()
    for ticket in rows:
        ticket.sla_breached_at = now
        notify(db, ticket.requester_id, "Support SLA breached", "Your support request is past its service target and has been escalated.", f"/support/{ticket.id}", "support")
        if ticket.assigned_to_id and ticket.assigned_to_id != ticket.requester_id:
            notify(db, ticket.assigned_to_id, "Support SLA breached", f"Ticket '{ticket.subject}' needs immediate attention.", f"/admin/support/{ticket.id}", "support")
        audit(db, ticket.requester_id, "support.sla_breached", ticket.id, organization_id=ticket.organization_id, agency_id=ticket.agency_id)
    if rows:
        db.commit()
    return len(rows)


def expire_application_review_sla(db, now=None):
    """Close mid-match applications that exceeded the transparent review SLA."""
    now = now or m.utcnow()
    rows = db.scalars(
        select(m.Application).where(
            m.Application.review_due_at.is_not(None),
            m.Application.review_due_at <= now,
            m.Application.status == "SHORTLISTED",
            m.Application.match_decision == "ELIGIBLE_FOR_REVIEW",
        )
    ).all()
    if not rows:
        return 0
    from backend.services import event, notify

    for application in rows:
        event(db, application, "REJECTED", "Recruiter review SLA expired without a decision.")
        notify(
            db,
            application.user_id,
            "Application review closed",
            "The recruiter review window expired before a decision was recorded.",
            f"/applications/{application.id}",
            "application",
        )
    db.commit()
    return len(rows)


def handle_job_expiry(db, now=None):
    """Handle automatic job expiry, notifications, and archival."""
    now = now or m.utcnow()

    # Find jobs that are about to expire (within 7 days) and haven't been notified
    expiring_soon = db.scalars(
        select(m.Job).where(
            m.Job.auto_expire_enabled.is_(True),
            (m.Job.expires_at.is_not(None) & (m.Job.expires_at <= now + timedelta(days=7)) & (m.Job.expires_at > now))
            | (
                m.Job.application_deadline.is_not(None)
                & (m.Job.application_deadline <= now + timedelta(days=7))
                & (m.Job.application_deadline > now)
            ),
            m.Job.expiry_notified.is_(False),
            m.Job.lifecycle_status.in_(["ACTIVE", "PUBLISHED", "APPROVED"]),
        )
    ).all()

    for job in expiring_soon:
        # Notify job owner
        notify(
            db,
            job.user_id,
            "Job posting expiring soon",
            f"Your job '{job.title}' is approaching its closing date. Consider extending or closing it.",
            f"/jobs/{job.id}",
            "action",
        )
        job.expiry_notified = True

    # Find jobs that have expired and need to be auto-closed/archived
    expired_jobs = db.scalars(
        select(m.Job).where(
            m.Job.auto_expire_enabled.is_(True),
            (
                (m.Job.expires_at.is_not(None) & (m.Job.expires_at <= now))
                | (m.Job.application_deadline.is_not(None) & (m.Job.application_deadline <= now))
            ),
            m.Job.lifecycle_status.in_(["ACTIVE", "PUBLISHED", "APPROVED"]),
        )
    ).all()

    for job in expired_jobs:
        job.lifecycle_status = "EXPIRED"
        job.approval_status = "EXPIRED"
        # Notify job owner
        notify(
            db,
            job.user_id,
            "Job posting expired",
            f"Your job '{job.title}' has expired and has been automatically archived.",
            f"/jobs/{job.id}",
            "info",
        )
        if job.organization_id:
            members = db.scalars(
                select(m.User).where(m.User.organization_id == job.organization_id, m.User.id != job.user_id)
            ).all()
            for member in members:
                notify(
                    db,
                    member.id,
                    "Job posting expired",
                    f"The company job '{job.title}' has reached its closing date.",
                    "/company",
                    "info",
                )
        audit(db, job.user_id, "job.auto_expired", job.id)

    if expiring_soon or expired_jobs:
        db.commit()

    return {"expiring_notified": len(expiring_soon), "expired_archived": len(expired_jobs)}


def expire_agency_authorizations(db, now=None):
    """Expire agency contracts and job shares without waiting for a browser.

    Agency access is time-bound at both the contract and assignment level.
    The scheduler owns the transition so expired access is revoked even when
    no company or recruiter opens the portal after the deadline.
    """
    now = now or m.utcnow()
    changed_shares = 0
    changed_contracts = 0

    expired_contracts = db.scalars(
        select(m.ClientContract).where(
            m.ClientContract.status == "ACTIVE",
            m.ClientContract.end_date.is_not(None),
            m.ClientContract.end_date <= now,
        )
    ).all()
    for contract in expired_contracts:
        contract.status = "EXPIRED"
        changed_contracts += 1
        agency = db.get(m.Agency, contract.agency_id)
        actor_id = agency.owner_user_id if agency else None
        if actor_id:
            audit(
                db,
                actor_id,
                "agency.client_contract.auto_expired",
                contract.id,
                organization_id=contract.client_organization_id,
                agency_id=contract.agency_id,
                reason="Contract end date reached",
            )
        shares = db.scalars(
            select(m.AgencyJobShare).where(
                m.AgencyJobShare.contract_id == contract.id,
                m.AgencyJobShare.status.in_(["PENDING", "ACTIVE"]),
            )
        ).all()
        for share in shares:
            share.status = "EXPIRED"
            share.revoked_at = now
            changed_shares += 1
            if share.shared_by_user_id:
                notify(
                    db,
                    share.shared_by_user_id,
                    "Agency assignment expired",
                    "An agency job assignment expired because its contract ended.",
                    "/company",
                    "agency",
                )
            members = db.scalars(
                select(m.AgencyMember.user_id).where(
                    m.AgencyMember.agency_id == share.agency_id,
                    m.AgencyMember.active.is_(True),
                )
            ).all()
            for member_id in members:
                notify(
                    db,
                    member_id,
                    "Agency job assignment expired",
                    "A company job assignment is no longer available because its contract ended.",
                    "/agency",
                    "agency",
                )

    deadline_shares = db.scalars(
        select(m.AgencyJobShare).where(
            m.AgencyJobShare.status.in_(["PENDING", "ACTIVE"]),
            m.AgencyJobShare.submission_deadline.is_not(None),
            m.AgencyJobShare.submission_deadline <= now,
        )
    ).all()
    for share in deadline_shares:
        share.status = "EXPIRED"
        share.revoked_at = now
        changed_shares += 1
        audit(
            db,
            share.shared_by_user_id,
            "company.agency_job_share.auto_expired",
            share.id,
            organization_id=share.organization_id,
            agency_id=share.agency_id,
            reason="Submission deadline reached",
        )
        notify(
            db,
            share.shared_by_user_id,
            "Agency assignment expired",
            "The agency submission deadline for a company job has passed.",
            "/company",
            "agency",
        )
        members = db.scalars(
            select(m.AgencyMember.user_id).where(
                m.AgencyMember.agency_id == share.agency_id,
                m.AgencyMember.active.is_(True),
            )
        ).all()
        for member_id in members:
            notify(
                db,
                member_id,
                "Agency job assignment expired",
                "A company job assignment reached its submission deadline.",
                "/agency",
                "agency",
            )

    if changed_contracts or changed_shares:
        db.commit()
    return {"contracts_expired": changed_contracts, "shares_expired": changed_shares}


def enforce_product_event_retention(db, now=None):
    """Delete only privacy-safe analytics events after each user's chosen period."""
    now = now or m.utcnow()
    settings = db.scalars(select(m.SystemSetting).where(m.SystemSetting.key == "privacy")).all()
    removed = 0
    for preference in settings:
        days = int((preference.value or {}).get("retention_days", 365))
        cutoff = now - timedelta(days=max(30, min(days, 3650)))
        result = db.execute(
            delete(m.Audit).where(
                m.Audit.user_id == preference.user_id,
                m.Audit.action.like("product.%"),
                m.Audit.created_at < cutoff,
            )
        )
        removed += result.rowcount or 0
    if removed:
        db.commit()
    return removed


def publish_interview_reminders(db, now=None):
    now = now or m.utcnow()
    horizon = now + timedelta(hours=24)
    sessions = db.scalars(
        select(m.InterviewSession)
        .where(
            m.InterviewSession.status == "SCHEDULED",
            m.InterviewSession.scheduled_for > now,
            m.InterviewSession.scheduled_for <= horizon,
        )
        .limit(500)
    ).all()
    for session in sessions:
        round_row = db.get(m.InterviewRound, session.round_id)
        title = round_row.name if round_row else "Interview"
        application = db.get(m.Application, session.application_id)
        if not application:
            continue
        evidence = session.evidence or {}
        hours = (session.scheduled_for - now).total_seconds() / 3600
        reminder_key = "reminder_1h_sent" if hours <= 1 else "reminder_24h_sent"
        if evidence.get(reminder_key):
            continue
        notify(
            db,
            application.user_id,
            "Interview coming up",
            f"{title} starts within the next {'hour' if hours <= 1 else '24 hours'}. Review your readiness and instructions.",
            f"/applications/{session.application_id}",
            "interview",
        )
        session.evidence = {**evidence, reminder_key: True}
    if sessions:
        db.commit()


def publish_saved_search_alerts(db, now=None):
    """Publish bounded in-app alerts for persisted candidate search views.

    Search definitions live in the existing tenant settings store for now. The
    server owns last-run state so a browser cannot manufacture repeated alerts.
    """
    now = now or m.utcnow()
    settings_rows = db.scalars(select(m.SystemSetting).where(m.SystemSetting.key == "saved_searches")).all()
    changed = False
    for setting in settings_rows:
        items = setting.value.get("items", []) if isinstance(setting.value, dict) else []
        for item in items[:10]:
            if not item.get("alert_enabled"):
                continue
            last = item.get("last_alert_at")
            if last:
                try:
                    last_at = datetime.fromisoformat(last)
                    if last_at.tzinfo:
                        last_at = last_at.replace(tzinfo=None)
                    interval = timedelta(days=7 if item.get("frequency") == "weekly" else 1)
                    if now - last_at < interval:
                        continue
                except ValueError:
                    pass
            params = parse_qs(item.get("query", ""), keep_blank_values=False)
            q = params.get("q", [""])[0][:200]
            work_mode = params.get("work_mode", [""])[0][:40]
            statement = (
                select(func.count())
                .select_from(m.Job)
                .where(
                    m.Job.ignored.is_(False),
                    or_(
                        m.Job.user_id == setting.user_id,
                        (
                            (m.Job.posting_type == "AGENCY")
                            & (m.Job.lifecycle_status == "PUBLISHED")
                            & (m.Job.approval_status == "APPROVED")
                        ),
                    ),
                )
            )
            if q:
                text = "%" + q.replace("%", "\\%").replace("_", "\\_") + "%"
                statement = statement.where(
                    m.Job.title.ilike(text, escape="\\")
                    | m.Job.company.ilike(text, escape="\\")
                    | m.Job.location.ilike(text, escape="\\")
                )
            if work_mode:
                statement = statement.where(m.Job.details["work_mode"].as_string() == work_mode)
            count = db.scalar(statement) or 0
            item["last_alert_at"] = now.isoformat()
            item["last_match_count"] = count
            changed = True
            if count:
                notify(
                    db,
                    setting.user_id,
                    f"{item.get('name', 'Saved search')} has matching jobs",
                    f"{count} matching job{'s' if count != 1 else ''} found.",
                    "/jobs?" + item.get("query", ""),
                    "saved_search",
                )
    if changed:
        db.commit()


def recover_leases(db):
    now = m.utcnow()
    expired = db.scalars(
        select(m.Task).where(m.Task.status.in_(["RUNNING", "DISPATCHED"]), m.Task.lease_until < now)
    ).all()
    for task in expired:
        if task.kind == "email":
            email = db.get(m.EmailMessage, task.target_id)
            if email and email.status == "SENDING":
                email.status, email.error = (
                    "ACTION_REQUIRED",
                    "Worker interrupted during send; verify delivery manually.",
                )
                task.status, task.error = "DEAD", email.error
                continue
        task.status = "RETRY" if task.attempts < task.max_attempts else "DEAD"
        task.error = "Worker lease expired"
        task.available_at = now + timedelta(seconds=30)
        if task.kind == "discovery":
            run = db.get(m.Run, task.target_id)
            if run:
                run.status = "FAILED" if task.status == "DEAD" else "RETRY"
    db.commit()


def dispatch(db):
    from workers.celery_app import execute

    now = m.utcnow()
    tasks = db.scalars(
        select(m.Task).where(m.Task.status.in_(["PENDING", "RETRY"]), m.Task.available_at <= now).limit(100)
    ).all()
    for task in tasks:
        changed = db.execute(
            update(m.Task)
            .where(m.Task.id == task.id, m.Task.status.in_(["PENDING", "RETRY"]))
            .values(status="DISPATCHED", lease_until=now + timedelta(minutes=5))
        )
        db.commit()
        if not changed.rowcount:
            continue
        try:
            execute.apply_async(args=[task.id], task_id=task.id, retry=False)
        except Exception:
            db.execute(
                update(m.Task)
                .where(m.Task.id == task.id, m.Task.status == "DISPATCHED")
                .values(status="RETRY", available_at=now + timedelta(seconds=30), error="Broker unavailable")
            )
            db.commit()
            logger.warning("outbox_dispatch_failed task_id=%s reason=broker_unavailable", task.id)
            break


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--local", action="store_true", help="Skip Redis dispatch; use workers.runner separately")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    while True:
        with SessionLocal() as db:
            try:
                tick(db)
                recover_leases(db)
                if not args.local:
                    dispatch(db)
            except Exception as exc:
                db.rollback()
                logger.error("scheduler_tick_failed type=%s", type(exc).__name__)
        if args.once:
            return
        time.sleep(10)


if __name__ == "__main__":
    main()
