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
    return runs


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
        select(m.InterviewSession).where(
            m.InterviewSession.status == "SCHEDULED",
            m.InterviewSession.scheduled_for > now,
            m.InterviewSession.scheduled_for <= horizon,
        ).limit(500)
    ).all()
    for session in sessions:
        round_row = db.get(m.InterviewRound, session.round_id)
        title = round_row.name if round_row else "Interview"
        notify(
            db,
            session.user_id,
            "Interview coming up",
            f"{title} starts within the next 24 hours. Review your readiness and instructions.",
            f"/applications/{session.application_id}",
            "interview",
        )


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
            statement = select(func.count()).select_from(m.Job).where(
                m.Job.ignored.is_(False),
                or_(m.Job.user_id == setting.user_id, (
                    (m.Job.posting_type == "AGENCY")
                    & (m.Job.lifecycle_status == "PUBLISHED")
                    & (m.Job.approval_status == "APPROVED")
                )),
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
