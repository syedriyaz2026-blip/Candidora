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
    interview_evidence = []
    for report_row in db.scalars(select(m.InterviewReport)).all():
        session = db.get(m.InterviewSession, report_row.session_id)
        application = db.get(m.Application, session.application_id) if session else None
        if not application or application.user_id in held_users:
            continue
        days = settings.get(application.user_id, 365)
        cutoff = now - timedelta(days=days)
        if report_row.created_at <= cutoff:
            interview_evidence.append(
                {
                    "report_id": report_row.id,
                    "session_id": report_row.session_id,
                    "user_id": application.user_id,
                    "eligible_after": cutoff.isoformat(),
                    "retention_days": days,
                }
            )
    return {"accounts": accounts, "resumes": resumes, "interview_evidence": interview_evidence}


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


def purge_expired_interview_evidence(db, now=None) -> list[str]:
    """Redact old interview evidence while retaining an auditable report shell."""
    result = report(db, now=now)
    redacted = []
    for item in result["interview_evidence"]:
        report_row = db.get(m.InterviewReport, item["report_id"])
        session = db.get(m.InterviewSession, item["session_id"])
        if not report_row:
            continue
        report_row.questions = []
        report_row.responses = {}
        report_row.assessment_results = {}
        report_row.evidence = {"retention_redacted": True}
        report_row.unanswered = []
        report_row.technical_errors = []
        report_row.ai_summary = ""
        if session:
            session.evidence = {"retention_redacted": True}
            session.result = {}
        redacted.append(report_row.id)
    if redacted:
        db.commit()
    return redacted
