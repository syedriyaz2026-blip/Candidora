"""Read-only retention eligibility calculations."""

from datetime import timedelta

from sqlalchemy import select

from backend import models as m
from backend import storage_cleanup


def report(db, now=None) -> dict[str, list[dict]]:
    now = now or m.utcnow()
    settings = {
        row.user_id: int(row.value.get("retention_days", 365))
        for row in db.scalars(select(m.SystemSetting).where(m.SystemSetting.key == "privacy")).all()
    }
    holds = db.scalars(select(m.LegalHold).where(m.LegalHold.active.is_(True))).all()
    held_users = {hold.subject_id for hold in holds if hold.subject_type == "USER"}
    held_resumes = {hold.subject_id for hold in holds if hold.subject_type == "RESUME"}
    users = db.scalars(select(m.User)).all()
    accounts = []
    for user in users:
        cutoff = now - timedelta(days=settings.get(user.id, 365))
        if user.id not in held_users and user.updated_at <= cutoff:
            accounts.append(
                {"user_id": user.id, "eligible_after": cutoff.isoformat(), "retention_days": settings.get(user.id, 365)}
            )
    resumes = []
    for resume in db.scalars(select(m.Resume)).all():
        days = settings.get(resume.user_id, 365)
        cutoff = now - timedelta(days=days)
        deleted_at = resume.deleted_at
        if deleted_at and resume.user_id not in held_users and resume.id not in held_resumes and deleted_at <= cutoff:
            resumes.append(
                {
                    "user_id": resume.user_id,
                    "resume_id": resume.id,
                    "storage_key": resume.storage_key,
                    "eligible_after": cutoff.isoformat(),
                    "retention_days": days,
                }
            )
    return {"accounts": accounts, "resumes": resumes}


def purge_expired_resumes(db, now=None) -> list[str]:
    """Delete eligible resume rows while preserving durable storage cleanup intent."""
    result = report(db, now=now)
    rows = [db.get(m.Resume, item["resume_id"]) for item in result["resumes"]]
    rows = [row for row in rows if row]
    cleanups = [storage_cleanup.enqueue(db, row.storage_key, "retention_expired") for row in rows]
    for row in rows:
        db.delete(row)
    db.commit()
    for cleanup in cleanups:
        storage_cleanup.process(db, cleanup.id)
    return [row.id for row in rows]
