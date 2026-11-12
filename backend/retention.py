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
    policy_cache: dict[tuple[str | None, str], int | None] = {}

    def days_for(user_id: str, category: str) -> int | None:
        user = db.get(m.User, user_id)
        organization_id = user.organization_id if user else None
        cache_key = (organization_id, category)
        if cache_key not in policy_cache:
            policy = None
            if organization_id:
                policy = db.scalar(
                    select(m.RetentionPolicy).where(
                        m.RetentionPolicy.organization_id == organization_id,
                        m.RetentionPolicy.data_category == category,
                    )
                )
            policy_cache[cache_key] = int(policy.retention_days) if policy and policy.auto_delete else None
        configured = policy_cache[cache_key]
        if cache_key in policy_cache and organization_id:
            policy = db.scalar(
                select(m.RetentionPolicy).where(
                    m.RetentionPolicy.organization_id == organization_id, m.RetentionPolicy.data_category == category
                )
            )
            if policy and not policy.auto_delete:
                return None
        return configured if configured is not None else settings.get(user_id, 365)

    holds = db.scalars(select(m.LegalHold).where(m.LegalHold.active.is_(True))).all()
    held_users = {hold.subject_id for hold in holds if hold.subject_type == "USER"}
    held_resumes = {hold.subject_id for hold in holds if hold.subject_type == "RESUME"}
    users = db.scalars(select(m.User)).all()
    accounts = []
    for user in users:
        days = days_for(user.id, "accounts")
        if days is None:
            continue
        cutoff = now - timedelta(days=days)
        if user.id not in held_users and user.updated_at <= cutoff:
            accounts.append({"user_id": user.id, "eligible_after": cutoff.isoformat(), "retention_days": days})
    resumes = []
    for resume in db.scalars(select(m.Resume)).all():
        days = days_for(resume.user_id, "resumes")
        if days is None:
            continue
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
        days = days_for(application.user_id, "interview_evidence")
        if days is None:
            continue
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
    employee_documents = []
    for document in db.scalars(select(m.EmployeeDocument)).all():
        employee = db.get(m.Employee, document.employee_id)
        user_id = employee.user_id if employee else None
        if not user_id or user_id in held_users:
            continue
        days = days_for(user_id, "employee_documents")
        if days is None:
            continue
        cutoff = now - timedelta(days=days)
        if document.created_at <= cutoff:
            employee_documents.append(
                {
                    "document_id": document.id,
                    "user_id": user_id,
                    "organization_id": document.organization_id,
                    "storage_key": document.storage_key,
                    "eligible_after": cutoff.isoformat(),
                    "retention_days": days,
                }
            )
    candidate_documents = []
    for document in db.scalars(select(m.CandidateDocument)).all():
        if document.candidate_user_id in held_users:
            continue
        days = days_for(document.candidate_user_id, "candidate_documents")
        if days is None:
            continue
        cutoff = now - timedelta(days=days)
        if document.created_at <= cutoff:
            candidate_documents.append(
                {
                    "document_id": document.id,
                    "user_id": document.candidate_user_id,
                    "storage_key": document.storage_key,
                    "eligible_after": cutoff.isoformat(),
                    "retention_days": days,
                }
            )
    notifications = []
    for notification in db.scalars(select(m.Notification)).all():
        if notification.user_id in held_users:
            continue
        days = days_for(notification.user_id, "notifications")
        if days is None:
            continue
        cutoff = now - timedelta(days=days)
        if notification.created_at <= cutoff and notification.category not in {"account", "security"}:
            notifications.append(
                {
                    "notification_id": notification.id,
                    "user_id": notification.user_id,
                    "eligible_after": cutoff.isoformat(),
                    "retention_days": days,
                }
            )
    messages = [
        {
            "message_id": row.id,
            "sender_id": row.sender_id,
            "recipient_id": row.recipient_id,
            "eligible_after": row.retention_until.isoformat(),
        }
        for row in db.scalars(
            select(m.InternalMessage).where(
                m.InternalMessage.retention_until.is_not(None), m.InternalMessage.retention_until <= now
            )
        ).all()
        if row.sender_id not in held_users and row.recipient_id not in held_users
    ]
    return {
        "accounts": accounts,
        "resumes": resumes,
        "interview_evidence": interview_evidence,
        "employee_documents": employee_documents,
        "candidate_documents": candidate_documents,
        "notifications": notifications,
        "messages": messages,
    }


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


def purge_expired_messages(db, now=None) -> list[str]:
    """Redact expired message bodies and attachment references while retaining evidence."""
    now = now or m.utcnow()
    held_users = {
        hold.subject_id
        for hold in db.scalars(select(m.LegalHold).where(m.LegalHold.active.is_(True))).all()
        if hold.subject_type == "USER"
    }
    rows = db.scalars(
        select(m.InternalMessage).where(
            m.InternalMessage.retention_until.is_not(None),
            m.InternalMessage.retention_until <= now,
        )
    ).all()
    redacted = []
    for row in rows:
        if row.sender_id in held_users or row.recipient_id in held_users:
            continue
        row.body = "[message content redacted by retention policy]"
        row.attachments = []
        row.retention_until = None
        redacted.append(row.id)
    if redacted:
        db.commit()
    return redacted


def purge_expired_documents(db, now=None) -> list[str]:
    """Delete expired document records and process their durable object cleanup."""
    result = report(db, now=now)
    deleted = []
    cleanups = []
    for item in [*result["employee_documents"], *result["candidate_documents"]]:
        model = m.EmployeeDocument if item in result["employee_documents"] else m.CandidateDocument
        row = db.get(model, item["document_id"])
        if not row:
            continue
        cleanups.append(storage_cleanup.enqueue(db, row.storage_key, "retention_expired"))
        deleted.append(row.id)
        db.delete(row)
    if deleted:
        db.commit()
    for cleanup in cleanups:
        storage_cleanup.process(db, cleanup.id)
    return deleted


def purge_expired_notifications(db, now=None) -> list[str]:
    """Remove non-security notification history after its configured period."""
    result = report(db, now=now)
    deleted = []
    for item in result["notifications"]:
        row = db.get(m.Notification, item["notification_id"])
        if row:
            deleted.append(row.id)
            db.delete(row)
    if deleted:
        db.commit()
    return deleted


def purge_expired_data(db, now=None) -> dict[str, list[str]]:
    """Run every local retention action while honoring active legal holds."""
    return {
        "resumes": purge_expired_resumes(db, now=now),
        "interview_evidence": purge_expired_interview_evidence(db, now=now),
        "messages": purge_expired_messages(db, now=now),
        "documents": purge_expired_documents(db, now=now),
        "notifications": purge_expired_notifications(db, now=now),
    }
