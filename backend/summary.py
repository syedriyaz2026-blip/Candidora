from datetime import timedelta

from sqlalchemy import func, select

from backend import models as m


def daily_summary(db, user_id, today=None):
    today = (today or m.utcnow()).replace(hour=0, minute=0, second=0, microsecond=0)
    start, end = today - timedelta(days=1), today

    def count(model, *conditions):
        return db.scalar(select(func.count()).select_from(model).where(model.user_id == user_id, *conditions))

    return {
        "date": start.date().isoformat(),
        "jobs_found": count(m.Job, m.Job.created_at >= start, m.Job.created_at < end),
        "applications_sent": count(m.Application, m.Application.applied_at >= start, m.Application.applied_at < end),
        "emails_sent": count(m.EmailMessage, m.EmailMessage.sent_at >= start, m.EmailMessage.sent_at < end),
        "failures": count(m.Task, m.Task.status == "DEAD", m.Task.updated_at >= start, m.Task.updated_at < end),
        "manual_actions": count(
            m.Application, m.Application.status.in_(["ACTION_REQUIRED", "MANUAL_REVIEW", "APPROVAL_REQUIRED"])
        ),
        "interviews": count(m.Application, m.Application.status.in_(["INTERVIEW", "SELECTED", "OFFER"])),
    }


def publish_daily_summaries(db):
    today = m.utcnow().date().isoformat()
    for user in db.scalars(select(m.User).where(m.User.active.is_(True))).all():
        preferences = db.scalar(
            select(m.SystemSetting).where(m.SystemSetting.user_id == user.id, m.SystemSetting.key == "preferences")
        )
        if preferences and not preferences.value.get("daily_summary", True):
            continue
        # The user lock serializes summary publication across multiple scheduler processes.
        db.scalar(select(m.User).where(m.User.id == user.id).with_for_update())
        mark = db.scalar(
            select(m.SystemSetting).where(m.SystemSetting.user_id == user.id, m.SystemSetting.key == "daily_summary")
        )
        if mark and mark.value.get("published_date") == today:
            db.commit()
            continue
        data = daily_summary(db, user.id)
        db.add(
            m.Notification(
                user_id=user.id,
                title=f"Your daily summary · {data['date']}",
                body=f"{data['jobs_found']} jobs found, {data['applications_sent']} applications recorded, "
                f"{data['emails_sent']} emails accepted, {data['failures']} failures. "
                f"{data['manual_actions']} applications need review; {data['interviews']} at interview/offer stage.",
                href="/dashboard",
                category="summary",
            )
        )
        if not mark:
            mark = m.SystemSetting(user_id=user.id, key="daily_summary")
            db.add(mark)
        mark.value = {"published_date": today, **data}
        db.commit()
