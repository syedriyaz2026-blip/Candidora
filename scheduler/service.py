"""Database-configured daily schedules and durable outbox dispatch."""

import argparse
import logging
import time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select, update

from backend import models as m
from backend.db import SessionLocal
from backend.services import enqueue_run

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
    return runs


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
