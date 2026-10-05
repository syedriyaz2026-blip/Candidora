"""Read-only retention eligibility calculations."""

from datetime import timedelta

from sqlalchemy import select

from backend import models as m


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
            accounts.append({"user_id": user.id, "eligible_after": cutoff.isoformat(), "retention_days": settings.get(user.id, 365)})
    resumes = []
    for resume in db.scalars(select(m.Resume)).all():
        days = settings.get(resume.user_id, 365)
        cutoff = now - timedelta(days=days)
        if resume.user_id not in held_users and resume.id not in held_resumes and resume.updated_at <= cutoff:
            resumes.append({"user_id": resume.user_id, "resume_id": resume.id, "storage_key": resume.storage_key, "eligible_after": cutoff.isoformat(), "retention_days": days})
    return {"accounts": accounts, "resumes": resumes}
