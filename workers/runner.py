import argparse
import logging
import time
from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import select, update

from backend import models as m
from backend import storage_cleanup
from backend.adapters import NotSupported, SourceUnavailable, adapter_for
from backend.config import settings
from backend.db import SessionLocal
from backend.emailer import deliver
from backend.notification_channels import deliver_push, deliver_sms
from backend.outreach_drafts import draft_for_match
from backend.retention import (
    purge_expired_documents,
    purge_expired_interview_evidence,
    purge_expired_messages,
    purge_expired_notifications,
    purge_expired_resumes,
)
from backend.schemas import JobInput
from backend.services import (
    create_application,
    import_job,
    match_job,
    notify,
    passes_filters,
    prepare_application,
    quota,
    relevant,
)
from scheduler.service import heartbeat, recover_leases

logger = logging.getLogger(__name__)
_last_retention_run = None


def run_retention_if_due(now=None):
    """Run the opt-in daily resume retention sweep from the worker process."""
    global _last_retention_run
    if not settings().retention_enforcement_enabled:
        return []
    now = now or m.utcnow()
    if _last_retention_run and (now - _last_retention_run).total_seconds() < 86400:
        return []
    with SessionLocal() as db:
        deleted = purge_expired_resumes(db, now=now)
        redacted = purge_expired_interview_evidence(db, now=now) if hasattr(db, "scalars") else []
        messages = purge_expired_messages(db, now=now) if hasattr(db, "scalars") else []
        documents = purge_expired_documents(db, now=now) if hasattr(db, "scalars") else []
        notifications = purge_expired_notifications(db, now=now) if hasattr(db, "scalars") else []
    _last_retention_run = now
    logger.info(
        "retention sweep completed deleted_resumes=%s redacted_interviews=%s redacted_messages=%s deleted_documents=%s deleted_notifications=%s",
        len(deleted),
        len(redacted),
        len(messages),
        len(documents),
        len(notifications),
    )
    return deleted + redacted + messages + documents + notifications


def discovery(db, run):
    db.refresh(run)
    if run.status == "CANCELLED":
        return
    role = db.get(m.Role, run.role_id)
    if not role or not role.enabled:
        run.status, run.ended_at = "CANCELLED", m.utcnow()
        db.commit()
        return
    started_at = run.started_at or m.utcnow()
    # Guard the transition in the database as well as in the ORM snapshot. A
    # cancel request can arrive after the task is claimed but before discovery
    # starts; a stale snapshot must never resurrect that run.
    claimed = db.execute(
        update(m.Run)
        .where(m.Run.id == run.id, m.Run.status.in_(["QUEUED", "RETRY", "RUNNING"]))
        .values(status="RUNNING", started_at=started_at)
    )
    if not claimed.rowcount:
        db.refresh(run)
        return
    db.refresh(run)
    logs = list(run.logs or [])
    counters = {"found": 0, "new": 0, "matched": 0, "applications": 0, "emails": 0, "email_drafts": 0, "errors": 0}
    db.commit()
    source_ids = role.config.get("source_ids", [])
    sources = db.scalars(
        select(m.Source).where(
            m.Source.user_id == role.user_id, m.Source.id.in_(source_ids), m.Source.enabled.is_(True)
        )
    ).all()
    failures = []
    if not sources:
        logs.append(
            {"time": m.utcnow().isoformat(), "message": "No enabled sources selected. Configure the role's sources."}
        )
    for source in sources:
        db.refresh(run)
        if run.status == "CANCELLED":
            return
        if not source.config.get("search_enabled", True):
            continue
        try:
            if source.adapter == "manual":
                jobs = db.scalars(
                    select(m.Job)
                    .join(m.JobSource, m.Job.id == m.JobSource.job_id)
                    .where(m.JobSource.source_id == source.id)
                ).all()
            else:
                if source.adapter not in {"greenhouse", "lever"}:
                    raise NotSupported("NOT_SUPPORTED: source requires manual search and import")
                quota(db, role.user_id, "source:" + source.id, source.config.get("requests_per_hour", 5), hourly=True)
                quota(db, role.user_id, "source-day:" + source.id, source.config.get("daily_limit", 20))
                db.commit()
                items = adapter_for(source).search_jobs()
                jobs = []
                for item in items[: role.config.get("daily_search_limit", 100)]:
                    job, new = import_job(db, role.user_id, JobInput(source_id=source.id, **item))
                    counters["new"] += int(new)
                    jobs.append(job)
                source.last_success, source.last_error, source.status = m.utcnow(), None, "CONNECTED"
            for job in jobs:
                if not relevant(job, role):
                    continue
                quota(db, role.user_id, "search:" + role.id, role.config.get("daily_search_limit", 100))
                counters["found"] += 1
                match = match_job(db, role.user_id, job, role)
                if passes_filters(job, role, match):
                    counters["matched"] += 1
                    existing = db.scalar(
                        select(m.Application).where(
                            m.Application.user_id == role.user_id, m.Application.job_id == job.id
                        )
                    )
                    if not existing:
                        application = create_application(db, role.user_id, job.id, role.id)
                        if role.config.get("application_mode") in {"semi", "automatic"}:
                            prepare_application(db, application)
                    counters["email_drafts"] += draft_for_match(db, role, job)
            logs.append(
                {
                    "time": m.utcnow().isoformat(),
                    "source": source.name,
                    "message": f"Processed {len(jobs)} jobs; outreach drafts require review. No applications or emails sent.",
                }
            )
            db.commit()
        except NotSupported as exc:
            logs.append({"time": m.utcnow().isoformat(), "source": source.name, "message": str(exc)})
            source.status = "MANUAL"
            db.commit()
        except (SourceUnavailable, HTTPException) as exc:
            reason = exc.detail if isinstance(exc, HTTPException) else str(exc)
            source.last_error = str(reason)[:400]
            counters["errors"] += 1
            failures.append(source.name)
            logs.append({"time": m.utcnow().isoformat(), "source": source.name, "message": str(reason)})
            db.commit()
    db.refresh(run)
    if run.status == "CANCELLED":
        return
    run.counters, run.logs = counters, logs
    if failures:
        db.commit()
        raise SourceUnavailable("Discovery incomplete for: " + ", ".join(failures))
    manual_only = not sources or all(source.adapter not in {"greenhouse", "lever", "manual"} for source in sources)
    run.status, run.ended_at = ("ACTION_REQUIRED" if manual_only else "COMPLETED"), m.utcnow()
    notify(
        db,
        role.user_id,
        f"{role.name}: discovery {'needs setup' if manual_only else 'complete'}",
        f"{counters['found']} jobs processed, {counters['matched']} matching estimates above your threshold.",
        "/automation",
        "action" if manual_only else "info",
    )
    db.commit()


def execute_task(task_id):
    with SessionLocal() as db:
        task = db.get(m.Task, task_id)
        if not task or task.status not in {"PENDING", "RETRY", "DISPATCHED"} or task.available_at > m.utcnow():
            return
        changed = db.execute(
            update(m.Task)
            .where(m.Task.id == task.id, m.Task.status.in_(["PENDING", "RETRY", "DISPATCHED"]))
            .values(
                status="RUNNING",
                attempts=m.Task.attempts + 1,
                lease_until=m.utcnow() + timedelta(minutes=30),
                started_at=m.utcnow(),
                last_heartbeat_at=m.utcnow(),
            )
        )
        db.commit()
        if not changed.rowcount:
            return
        heartbeat(db, "worker")
        db.refresh(task)
        if task.status == "CANCELLED":
            return
        try:
            if task.kind == "discovery":
                run = db.get(m.Run, task.target_id)
                if run and run.status != "CANCELLED" and task.status == "RUNNING":
                    discovery(db, run)
            elif task.kind == "email":
                email = db.get(m.EmailMessage, task.target_id)
                if email and email.status in {"QUEUED", "SCHEDULED"}:
                    quota(db, task.user_id, "emails", settings().email_daily_limit)
                    db.commit()
                    deliver(db, email)
            elif task.kind == "notification_email":
                from backend.notification_email import deliver as deliver_notification

                notification = db.get(m.Notification, task.target_id)
                delivery = db.scalar(
                    select(m.NotificationDelivery).where(
                        m.NotificationDelivery.notification_id == task.target_id,
                        m.NotificationDelivery.channel == "EMAIL",
                    )
                )
                user = db.get(m.User, task.user_id)
                if not notification or not delivery or delivery.status != "PENDING" or not user:
                    raise ValueError("Notification delivery record is unavailable")
                preferences = db.scalar(
                    select(m.SystemSetting).where(
                        m.SystemSetting.user_id == user.id, m.SystemSetting.key == "preferences"
                    )
                )
                if not user.active or (
                    notification.category not in {"account", "security"}
                    and not (preferences and preferences.value.get("email_notifications"))
                ):
                    delivery.status = "SUPPRESSED"
                    delivery.attempts += 1
                    delivery.error = "Account is inactive or email notifications were disabled before delivery"
                else:
                    deliver_notification(user.email, notification.title, notification.body)
                    delivery.status, delivery.attempts = "DELIVERED", delivery.attempts + 1
                    delivery.delivered_at = m.utcnow()
            elif task.kind in {"notification_sms", "notification_push"}:
                notification = db.get(m.Notification, task.target_id)
                channel = "SMS" if task.kind == "notification_sms" else "PUSH"
                delivery = db.scalar(
                    select(m.NotificationDelivery).where(
                        m.NotificationDelivery.notification_id == task.target_id,
                        m.NotificationDelivery.channel == channel,
                    )
                )
                endpoint = db.scalar(
                    select(m.NotificationEndpoint).where(
                        m.NotificationEndpoint.user_id == task.user_id,
                        m.NotificationEndpoint.channel == channel,
                        m.NotificationEndpoint.active.is_(True),
                    )
                )
                if not notification or not delivery or delivery.status != "PENDING" or not endpoint:
                    raise ValueError("Notification channel endpoint is unavailable")
                delivery.attempts += 1
                receipt = (
                    deliver_sms(endpoint.address, notification.body)
                    if channel == "SMS"
                    else deliver_push(
                        endpoint.address, notification.title, notification.body, {"href": notification.href}
                    )
                )
                delivery.status = "DELIVERED"
                delivery.provider_id = receipt.provider_id
                delivery.response_code = receipt.response_code
                delivery.delivery_metadata = receipt.metadata
                delivery.delivered_at = m.utcnow()
            elif task.kind == "compliance_todo":
                # The authoritative ToDo rows are generated from the worker's
                # tenant-scoped database session when the status is requested.
                # Keep the task durable so callers can observe queued/running/
                # completed states even when no external broker is available.
                task.error = None
            elif task.kind == "workflow":
                from backend.workflow_engine import execute_workflow

                execution = execute_workflow(db, task.target_id)
                if execution and execution.status == "RETRY":
                    raise ValueError(execution.error or "Workflow retry requested")
                if execution and execution.status == "FAILED":
                    raise ValueError(execution.error or "Workflow failed permanently")
            elif task.kind == "assessment_generation":
                from backend.assessment_generation import process_generation_job

                process_generation_job(db, task.target_id)
            else:
                raise ValueError("Unsupported worker task kind")
            db.refresh(task)
            db.execute(
                update(m.Task)
                .where(m.Task.id == task.id, m.Task.status == "RUNNING")
                .values(status="COMPLETED", error=None, completed_at=m.utcnow(), last_heartbeat_at=m.utcnow())
            )
            db.commit()
        except Exception as exc:
            db.rollback()
            task = db.get(m.Task, task_id)
            if not task or task.status == "CANCELLED":
                return
            reason = str(exc)[:400] if isinstance(exc, (SourceUnavailable, ValueError)) else type(exc).__name__
            task.error = reason
            task.status = "RETRY" if task.attempts < task.max_attempts else "DEAD"
            task.available_at = m.utcnow() + timedelta(seconds=min(3600, 30 * 2**task.attempts))
            task.last_heartbeat_at = m.utcnow()
            if task.status == "DEAD":
                task.completed_at = m.utcnow()
            if task.kind == "discovery":
                run = db.get(m.Run, task.target_id)
                if run and run.status != "CANCELLED":
                    run.status = "RETRY" if task.status == "RETRY" else "FAILED"
                    run.logs = [*run.logs, {"time": m.utcnow().isoformat(), "message": reason}]
                    if task.status == "DEAD":
                        run.ended_at = m.utcnow()
            if task.kind == "email" and task.status == "DEAD":
                email = db.get(m.EmailMessage, task.target_id)
                if email and email.status not in {"SENT", "ACTION_REQUIRED"}:
                    email.status, email.error = "FAILED", reason
            if task.kind in {"notification_email", "notification_sms", "notification_push"} and task.status == "DEAD":
                channel = {
                    "notification_email": "EMAIL",
                    "notification_sms": "SMS",
                    "notification_push": "PUSH",
                }[task.kind]
                delivery = db.scalar(
                    select(m.NotificationDelivery).where(
                        m.NotificationDelivery.notification_id == task.target_id,
                        m.NotificationDelivery.channel == channel,
                    )
                )
                if delivery:
                    delivery.status, delivery.error, delivery.attempts = "FAILED", reason, task.attempts
            if task.status == "DEAD":
                notify(db, task.user_id, "Automation needs attention", reason, "/automation", "error")
            db.commit()
            logger.warning("task_failed task_id=%s attempt=%s type=%s", task.id, task.attempts, type(exc).__name__)


def execute_storage_cleanup(cleanup_id):
    with SessionLocal() as db:
        return storage_cleanup.process(db, cleanup_id)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    while True:
        with SessionLocal() as db:
            recover_leases(db)
            heartbeat(db, "worker")
            ids = db.scalars(
                select(m.Task.id)
                .where(m.Task.status.in_(["PENDING", "RETRY"]), m.Task.available_at <= m.utcnow())
                .limit(20)
            ).all()
            cleanup_ids = db.scalars(
                select(m.StorageCleanup.id)
                .where(m.StorageCleanup.status.in_(["PENDING", "RETRY"]), m.StorageCleanup.available_at <= m.utcnow())
                .limit(20)
            ).all()
        for task_id in ids:
            execute_task(task_id)
        for cleanup_id in cleanup_ids:
            execute_storage_cleanup(cleanup_id)
        run_retention_if_due()
        if args.once:
            return
        time.sleep(5)


if __name__ == "__main__":
    main()
