from datetime import timedelta

import redis
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import JSONResponse
from sqlalchemy import case, func, select, text, update

from backend import models as m
from backend import privacy, retention, storage, storage_cleanup
from backend import schemas as s
from backend.config import settings
from backend.db import Base, get_db
from backend.rbac import user_has_role
from backend.security import (
    admin_user,
    audit,
    company_user,
    current_user,
    owned,
    password_hasher,
    public,
    require_permission,
    require_role,
)
from backend.workflow_engine import validate_definition
from scheduler.service import next_occurrence

router = APIRouter(prefix="/api", tags=["Automation and reporting"])


def _local_job(job_id: str, user, db):
    task = db.scalar(select(m.Task).where(m.Task.id == job_id, m.Task.user_id == user.id))
    if not task:
        raise HTTPException(404, "Job not found")
    return task


@router.get("/legacy-jobs/GetStatus")
def legacy_job_status(jobId: str, user=Depends(current_user), db=Depends(get_db)):
    task = _local_job(jobId, user, db)
    return [
        {
            "Status": 1,
            "Message": "Job status fetched successfully",
            "data": {
                "job_id": task.id,
                "kind": task.kind,
                "status": task.status,
                "attempts": task.attempts,
                "error": task.error,
            },
            "local_only": True,
        }
    ]


@router.get("/legacy-jobs/GetLogs")
def legacy_job_logs(jobId: str, user=Depends(current_user), db=Depends(get_db)):
    task = _local_job(jobId, user, db)
    run = db.get(m.Run, task.target_id) if task.kind == "discovery" else None
    logs = run.logs if run else ([{"time": task.available_at.isoformat(), "message": task.error}] if task.error else [])
    return [{"Status": 1, "Message": "Job logs fetched successfully", "data": logs, "local_only": True}]


@router.get("/legacy-jobs/GetResult")
def legacy_job_result(jobId: str, user=Depends(current_user), db=Depends(get_db)):
    task = _local_job(jobId, user, db)
    run = db.get(m.Run, task.target_id) if task.kind == "discovery" else None
    result = {"status": task.status, "result": run.counters if run else {}, "error": task.error}
    return [{"Status": 1, "Message": "Job result fetched successfully", "data": result, "local_only": True}]


ALLOWED_PRODUCT_EVENTS = {
    "dashboard.viewed",
    "jobs.search",
    "job.saved",
    "job.unsaved",
    "application.started",
    "application.submitted",
    "interview.scheduled",
    "interview.calendar_exported",
    "saved_search.created",
    "notification.opened",
}


@router.post("/events", status_code=202)
def record_product_event(data: s.ProductEventInput, user=Depends(current_user), db=Depends(get_db)):
    if data.event not in ALLOWED_PRODUCT_EVENTS:
        raise HTTPException(422, "This product event is not tracked")
    privacy = db.scalar(
        select(m.SystemSetting).where(m.SystemSetting.user_id == user.id, m.SystemSetting.key == "privacy")
    )
    if privacy and privacy.value.get("analytics_opt_out"):
        return {"accepted": False, "reason": "analytics_opt_out"}
    safe_properties = {
        key: value
        for key, value in data.properties.items()
        if key.lower() not in {"email", "name", "resume", "password", "token"}
    }
    audit(db, user.id, "product." + data.event, user.id, properties=safe_properties)
    db.commit()
    return {"accepted": True}


@router.get("/privacy")
def get_privacy_preferences(user=Depends(current_user), db=Depends(get_db)):
    row = db.scalar(select(m.SystemSetting).where(m.SystemSetting.user_id == user.id, m.SystemSetting.key == "privacy"))
    return {"privacy": row.value if row else {"analytics_opt_out": False, "retention_days": 365}}


@router.get("/privacy/purposes")
def list_privacy_purposes(user=Depends(current_user)):
    return {"items": [privacy.purpose_payload(purpose) for purpose in privacy.PURPOSES]}


@router.put("/privacy")
def save_privacy_preferences(data: s.PrivacyPreferences, user=Depends(current_user), db=Depends(get_db)):
    row = db.scalar(select(m.SystemSetting).where(m.SystemSetting.user_id == user.id, m.SystemSetting.key == "privacy"))
    if not row:
        row = m.SystemSetting(user_id=user.id, key="privacy")
        db.add(row)
    row.value = data.model_dump()
    audit(
        db,
        user.id,
        "privacy.preferences.updated",
        user.id,
        analytics_opt_out=data.analytics_opt_out,
        retention_days=data.retention_days,
    )
    db.commit()
    return {"privacy": row.value}


def _consent_payload(row: m.ConsentRecord) -> dict:
    return {
        "id": row.id,
        "purpose": row.purpose,
        "version": row.version,
        "action": row.action,
        "source": row.source,
        "evidence": row.evidence,
        "created_at": row.created_at,
    }


@router.get("/privacy/consents")
def list_consents(user=Depends(current_user), db=Depends(get_db)):
    rows = db.scalars(
        select(m.ConsentRecord).where(m.ConsentRecord.user_id == user.id).order_by(m.ConsentRecord.created_at.desc())
    ).all()
    return {"items": [_consent_payload(row) for row in rows]}


@router.get("/privacy/consents/current")
def current_consents(user=Depends(current_user), db=Depends(get_db)):
    rows = db.scalars(
        select(m.ConsentRecord).where(m.ConsentRecord.user_id == user.id).order_by(m.ConsentRecord.created_at.desc())
    ).all()
    latest = {}
    for row in rows:
        latest.setdefault(row.purpose, row)
    return {"items": [_consent_payload(row) for row in latest.values()]}


@router.post("/privacy/consents", status_code=201)
def record_consent(data: s.ConsentInput, user=Depends(current_user), db=Depends(get_db)):
    purpose = privacy.PURPOSE_BY_KEY.get(data.purpose)
    if not purpose:
        raise HTTPException(422, "Unknown privacy purpose")
    if data.version != purpose.version:
        raise HTTPException(422, "Unsupported privacy purpose version")
    row = m.ConsentRecord(
        user_id=user.id,
        purpose=data.purpose,
        version=data.version,
        action="GRANTED",
        source=data.source,
        evidence={"ip_recorded": False},
    )
    db.add(row)
    audit(
        db, user.id, "privacy.consent.granted", row.id, purpose=data.purpose, version=data.version, source=data.source
    )
    db.commit()
    db.refresh(row)
    return _consent_payload(row)


@router.post("/privacy/consents/revoke", status_code=201)
def revoke_consent(data: s.ConsentInput, user=Depends(current_user), db=Depends(get_db)):
    purpose = privacy.PURPOSE_BY_KEY.get(data.purpose)
    if not purpose:
        raise HTTPException(422, "Unknown privacy purpose")
    if data.version != purpose.version:
        raise HTTPException(422, "Unsupported privacy purpose version")
    row = m.ConsentRecord(
        user_id=user.id,
        purpose=data.purpose,
        version=data.version,
        action="REVOKED",
        source=data.source,
        evidence={"ip_recorded": False},
    )
    db.add(row)
    audit(
        db, user.id, "privacy.consent.revoked", row.id, purpose=data.purpose, version=data.version, source=data.source
    )
    db.commit()
    db.refresh(row)
    return _consent_payload(row)


@router.get("/admin/analytics/events")
def product_event_summary(
    days: int = Query(default=30, ge=1, le=365), user=Depends(require_permission("operations.read")), db=Depends(get_db)
):
    cutoff = m.utcnow() - timedelta(days=days)
    rows = db.execute(
        select(m.Audit.action, func.count())
        .where(m.Audit.action.like("product.%"), m.Audit.created_at >= cutoff)
        .group_by(m.Audit.action)
        .order_by(func.count().desc())
    ).all()
    return {
        "days": days,
        "events": [{"event": action.removeprefix("product."), "count": count} for action, count in rows],
    }


@router.get("/admin/analytics/notification-delivery")
def notification_delivery_summary(user=Depends(require_permission("operations.read")), db=Depends(get_db)):
    counts = db.execute(
        select(m.NotificationDelivery.status, func.count()).group_by(m.NotificationDelivery.status)
    ).all()
    oldest_pending = db.scalar(
        select(func.min(m.NotificationDelivery.created_at)).where(m.NotificationDelivery.status == "PENDING")
    )
    return {
        "statuses": {status: count for status, count in counts},
        "oldest_pending_at": oldest_pending,
        "failed": sum(count for status, count in counts if status in {"FAILED", "DEAD"}),
    }


@router.get("/admin/analytics/funnel")
def recruitment_funnel(
    days: int = Query(default=90, ge=1, le=730), user=Depends(require_permission("operations.read")), db=Depends(get_db)
):
    cutoff = m.utcnow() - timedelta(days=days)
    rows = db.execute(
        select(m.Application.status, func.count())
        .where(m.Application.created_at >= cutoff)
        .group_by(m.Application.status)
    ).all()
    counts = {status: count for status, count in rows}
    submitted = counts.get("SUBMITTED", 0)
    return {
        "days": days,
        "counts": counts,
        "conversion": {
            "shortlisted_from_submitted": round(counts.get("SHORTLISTED", 0) / submitted * 100, 1) if submitted else 0,
            "interview_from_submitted": round(counts.get("INTERVIEW_APPROVED", 0) / submitted * 100, 1)
            if submitted
            else 0,
            "hired_from_submitted": round(counts.get("HIRED", 0) / submitted * 100, 1) if submitted else 0,
        },
    }


@router.get("/admin/analytics/sources")
def recruitment_source_attribution(
    days: int = Query(default=90, ge=1, le=730), user=Depends(require_permission("operations.read")), db=Depends(get_db)
):
    cutoff = m.utcnow() - timedelta(days=days)
    rows = db.execute(
        select(m.Source.adapter, func.count(func.distinct(m.Application.id)))
        .join(m.JobSource, m.JobSource.source_id == m.Source.id)
        .join(m.Application, m.Application.job_id == m.JobSource.job_id)
        .where(m.Application.created_at >= cutoff)
        .group_by(m.Source.adapter)
        .order_by(func.count(func.distinct(m.Application.id)).desc())
    ).all()
    return {"days": days, "sources": [{"source": source, "applications": count} for source, count in rows]}


@router.get("/admin/analytics/retention")
def product_retention(
    days: int = Query(default=30, ge=1, le=365), user=Depends(require_permission("operations.read")), db=Depends(get_db)
):
    cutoff = m.utcnow() - timedelta(days=days)
    rows = db.execute(
        select(m.Audit.user_id, m.Audit.created_at)
        .where(m.Audit.action.like("product.%"), m.Audit.created_at >= cutoff)
        .limit(100000)
    ).all()
    activity = {}
    for user_id, created_at in rows:
        activity.setdefault(user_id, set()).add(created_at.date())
    active = len(activity)
    returning = sum(len(dates) >= 2 for dates in activity.values())
    return {
        "days": days,
        "active_users": active,
        "returning_users": returning,
        "returning_rate": round(returning / active * 100, 1) if active else 0,
        "events": len(rows),
    }


@router.get("/admin/privacy/retention-eligibility")
def retention_eligibility(user=Depends(require_permission("retention.read")), db=Depends(get_db)):
    result = retention.report(db)
    return {
        **result,
        "account_count": len(result["accounts"]),
        "resume_count": len(result["resumes"]),
        "message_count": len(result.get("messages", [])),
        "read_only": True,
    }


@router.post("/admin/privacy/messages/purge")
def purge_retained_messages(user=Depends(require_permission("retention.manage")), db=Depends(get_db)):
    redacted = retention.purge_expired_messages(db)
    audit(db, user.id, "privacy.messages.retention_purged", user.id, redacted_count=len(redacted))
    db.commit()
    return {"redacted": redacted, "count": len(redacted)}


@router.get("/admin/privacy/legal-holds")
def list_legal_holds(user=Depends(require_permission("retention.read")), db=Depends(get_db)):
    rows = db.scalars(select(m.LegalHold).order_by(m.LegalHold.created_at.desc())).all()
    return {
        "items": [
            {
                "id": row.id,
                "subject_type": row.subject_type,
                "subject_id": row.subject_id,
                "reason": row.reason,
                "active": row.active,
                "created_at": row.created_at,
                "released_at": row.released_at,
            }
            for row in rows
        ]
    }


@router.post("/admin/privacy/legal-holds", status_code=201)
def create_legal_hold(data: s.LegalHoldInput, user=Depends(require_permission("retention.manage")), db=Depends(get_db)):
    if data.subject_type == "USER" and not db.get(m.User, data.subject_id):
        raise HTTPException(404, "User not found")
    if data.subject_type == "RESUME" and not db.get(m.Resume, data.subject_id):
        raise HTTPException(404, "Resume not found")
    row = m.LegalHold(subject_type=data.subject_type, subject_id=data.subject_id, reason=data.reason)
    db.add(row)
    audit(db, user.id, "privacy.legal_hold.created", row.id, subject_type=data.subject_type, subject_id=data.subject_id)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "subject_type": row.subject_type, "subject_id": row.subject_id, "active": row.active}


@router.post("/admin/privacy/legal-holds/{hold_id}/release")
def release_legal_hold(hold_id: str, user=Depends(require_permission("retention.manage")), db=Depends(get_db)):
    row = db.get(m.LegalHold, hold_id)
    if not row:
        raise HTTPException(404, "Legal hold not found")
    row.active, row.released_at = False, m.utcnow()
    audit(db, user.id, "privacy.legal_hold.released", row.id)
    db.commit()
    return {"id": row.id, "active": row.active, "released_at": row.released_at}


@router.get("/scheduler")
def schedules(user=Depends(current_user), db=Depends(get_db)):
    return [public(row) for row in db.scalars(select(m.Schedule).where(m.Schedule.user_id == user.id)).all()]


@router.post("/scheduler")
def save_schedule(data: s.ScheduleInput, user=Depends(current_user), db=Depends(get_db)):
    owned(db, m.Role, data.role_id, user.id)
    row = db.scalar(select(m.Schedule).where(m.Schedule.role_id == data.role_id))
    if not row:
        row = m.Schedule(user_id=user.id, role_id=data.role_id)
        db.add(row)
    for key, value in data.model_dump().items():
        setattr(row, key, value)
    row.next_run = next_occurrence(data.hour, data.minute, data.timezone)
    db.flush()
    audit(db, user.id, "schedule.updated", row.id)
    db.commit()
    return public(row)


@router.delete("/scheduler/{schedule_id}")
def delete_schedule(schedule_id: str, user=Depends(current_user), db=Depends(get_db)):
    db.delete(owned(db, m.Schedule, schedule_id, user.id))
    db.commit()
    return {"ok": True}


@router.get("/automation")
def runs(user=Depends(current_user), db=Depends(get_db)):
    return [
        public(row)
        for row in db.scalars(
            select(m.Run).where(m.Run.user_id == user.id).order_by(m.Run.created_at.desc()).limit(100)
        ).all()
    ]


@router.get("/automation/{run_id}")
def run_detail(run_id: str, user=Depends(current_user), db=Depends(get_db)):
    return public(owned(db, m.Run, run_id, user.id))


@router.post("/automation/{run_id}/retry")
def retry(run_id: str, user=Depends(current_user), db=Depends(get_db)):
    run = owned(db, m.Run, run_id, user.id)
    if run.status not in {"FAILED", "ACTION_REQUIRED", "CANCELLED"}:
        raise HTTPException(409, "Only finished failures or cancelled runs can be retried")
    task = db.scalar(select(m.Task).where(m.Task.target_id == run.id, m.Task.kind == "discovery"))
    if not task:
        raise HTTPException(404, "Worker task not found")
    task.status, task.attempts, task.available_at = "PENDING", 0, m.utcnow()
    run.status, run.ended_at = "QUEUED", None
    audit(db, user.id, "run.retry", run.id)
    db.commit()
    return public(run)


@router.post("/automation/{run_id}/cancel")
def cancel(run_id: str, user=Depends(current_user), db=Depends(get_db)):
    run = owned(db, m.Run, run_id, user.id)
    if run.status in {"COMPLETED", "FAILED"}:
        raise HTTPException(409, "Run already finished")
    run.status, run.ended_at = "CANCELLED", m.utcnow()
    db.execute(update(m.Task).where(m.Task.target_id == run.id, m.Task.kind == "discovery").values(status="CANCELLED"))
    db.commit()
    return public(run)


@router.get("/notifications")
def notifications(
    page: int | None = Query(default=None, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    user=Depends(current_user),
    db=Depends(get_db),
):
    statement = (
        select(m.Notification).where(m.Notification.user_id == user.id).order_by(m.Notification.created_at.desc())
    )
    total = db.scalar(select(func.count()).select_from(m.Notification).where(m.Notification.user_id == user.id))
    if page:
        rows = db.scalars(statement.offset((page - 1) * page_size).limit(page_size)).all()
        return {"items": [public(row) for row in rows], "total": total, "page": page, "page_size": page_size}
    return [public(row) for row in db.scalars(statement.limit(200)).all()]


@router.post("/notifications/read-all")
def read_notifications(user=Depends(current_user), db=Depends(get_db)):
    db.execute(update(m.Notification).where(m.Notification.user_id == user.id).values(read=True))
    db.commit()
    return {"ok": True}


@router.get("/companies")
def companies(user=Depends(current_user), db=Depends(get_db)):
    companies = db.scalars(select(m.Company).where(m.Company.user_id == user.id)).all()
    job_counts = dict(
        db.execute(
            select(m.Job.company_id, func.count()).where(m.Job.user_id == user.id).group_by(m.Job.company_id)
        ).all()
    )
    application_metrics = {
        company_id: (applications, interviews, offers)
        for company_id, applications, interviews, offers in db.execute(
            select(
                m.Job.company_id,
                func.count(m.Application.id),
                func.sum(case((m.Application.status == "INTERVIEW", 1), else_=0)),
                func.sum(case((m.Application.status == "OFFER", 1), else_=0)),
            )
            .join(m.Application, m.Application.job_id == m.Job.id)
            .where(m.Job.user_id == user.id, m.Application.user_id == user.id)
            .group_by(m.Job.company_id)
        ).all()
    }
    return [
        {
            **public(company),
            "jobs": job_counts.get(company.id, 0),
            "applications": application_metrics.get(company.id, (0, 0, 0))[0],
            "interviews": application_metrics.get(company.id, (0, 0, 0))[1],
            "offers": application_metrics.get(company.id, (0, 0, 0))[2],
        }
        for company in companies
    ]


@router.get("/dashboard")
def dashboard(days: int = Query(default=7, ge=1, le=90), user=Depends(current_user), db=Depends(get_db)):
    today = m.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    since = today - timedelta(days=days - 1)
    roles = db.scalars(select(m.Role).where(m.Role.user_id == user.id)).all()
    action_statuses = {"ACTION_REQUIRED", "MANUAL_REVIEW", "APPROVAL_REQUIRED", "BLOCKED"}
    activity = [
        {
            "date": (since + timedelta(days=offset)).strftime("%Y-%m-%d"),
            "jobs": 0,
            "applications": 0,
            "emails": 0,
        }
        for offset in range(days)
    ]
    activity_by_date = {item["date"]: item for item in activity}
    for created_at in db.scalars(select(m.Job.created_at).where(m.Job.user_id == user.id, m.Job.created_at >= since)):
        item = activity_by_date.get(created_at.strftime("%Y-%m-%d"))
        if item:
            item["jobs"] += 1
    for applied_at in db.scalars(
        select(m.Application.applied_at).where(
            m.Application.user_id == user.id,
            m.Application.applied_at.is_not(None),
            m.Application.applied_at >= since,
        )
    ):
        item = activity_by_date.get(applied_at.strftime("%Y-%m-%d"))
        if item:
            item["applications"] += 1
    for sent_at in db.scalars(
        select(m.EmailMessage.sent_at).where(
            m.EmailMessage.user_id == user.id,
            m.EmailMessage.sent_at.is_not(None),
            m.EmailMessage.sent_at >= since,
        )
    ):
        item = activity_by_date.get(sent_at.strftime("%Y-%m-%d"))
        if item:
            item["emails"] += 1
    by_source = db.execute(
        select(m.Source.name, func.count(m.JobSource.id))
        .outerjoin(m.JobSource, m.Source.id == m.JobSource.source_id)
        .where(m.Source.user_id == user.id)
        .group_by(m.Source.id)
    ).all()
    application_statuses = dict(
        db.execute(
            select(m.Application.status, func.count())
            .where(m.Application.user_id == user.id)
            .group_by(m.Application.status)
        ).all()
    )
    applied = db.scalar(
        select(func.count())
        .select_from(m.Application)
        .where(m.Application.user_id == user.id, m.Application.applied_at.is_not(None))
    )
    interviews = sum(application_statuses.get(status, 0) for status in {"INTERVIEW", "SELECTED", "OFFER"})
    match_rows = db.execute(
        select(m.Match.job_id, m.Match.role_id, m.Match.score).where(m.Match.user_id == user.id)
    ).all()
    role_thresholds = {role.id: role.config.get("minimum_match", 70) for role in roles}
    matching_job_ids = {job_id for job_id, role_id, score in match_rows if score >= role_thresholds.get(role_id, 70)}
    job_scores = {}
    role_job_counts = {}
    for job_id, role_id, score in match_rows:
        job_scores[job_id] = max(score, job_scores.get(job_id, 0))
        role_job_counts[role_id] = role_job_counts.get(role_id, 0) + 1
    application_role_counts = dict(
        db.execute(
            select(m.Application.role_id, func.count())
            .where(m.Application.user_id == user.id)
            .group_by(m.Application.role_id)
        ).all()
    )
    top_ids = [job_id for job_id, _ in sorted(job_scores.items(), key=lambda item: item[1], reverse=True)[:5]]
    if top_ids:
        top_rows = db.scalars(select(m.Job).where(m.Job.user_id == user.id, m.Job.id.in_(top_ids))).all()
        top_jobs = [{**public(job), "score": job_scores.get(job.id)} for job in top_rows]
        top_jobs.sort(key=lambda item: item["score"] or 0, reverse=True)
    else:
        top_jobs = [
            {**public(job), "score": None}
            for job in db.scalars(
                select(m.Job).where(m.Job.user_id == user.id).order_by(m.Job.created_at.desc()).limit(5)
            ).all()
        ]
    profile = db.scalar(select(m.Profile).where(m.Profile.user_id == user.id))
    resumes = db.scalars(
        select(m.Resume)
        .where(m.Resume.user_id == user.id, m.Resume.archived.is_(False), m.Resume.deleted_at.is_(None))
        .order_by(m.Resume.created_at.desc())
    ).all()
    sessions = db.scalars(
        select(m.InterviewSession)
        .join(m.Application, m.Application.id == m.InterviewSession.application_id)
        .where(m.Application.user_id == user.id)
        .order_by(m.InterviewSession.scheduled_for, m.InterviewSession.created_at.desc())
        .limit(20)
    ).all()
    applications = db.scalars(
        select(m.Application)
        .where(m.Application.user_id == user.id)
        .order_by(m.Application.updated_at.desc())
        .limit(20)
    ).all()
    return {
        "jobs_total": db.scalar(select(func.count()).select_from(m.Job).where(m.Job.user_id == user.id)),
        "jobs_today": db.scalar(
            select(func.count()).select_from(m.Job).where(m.Job.user_id == user.id, m.Job.created_at >= today)
        ),
        "matching_jobs": len(matching_job_ids),
        "applications_sent": applied,
        "shortlisted": application_statuses.get("SHORTLISTED", 0),
        "emails_sent": db.scalar(
            select(func.count())
            .select_from(m.EmailMessage)
            .where(m.EmailMessage.user_id == user.id, m.EmailMessage.status == "SENT")
        ),
        "interviews": interviews,
        "offers": application_statuses.get("OFFER", 0),
        "pending_actions": sum(application_statuses.get(status, 0) for status in action_statuses),
        "failures": db.scalar(
            select(func.count()).select_from(m.Task).where(m.Task.user_id == user.id, m.Task.status == "DEAD")
        ),
        "response_rate": round(100 * interviews / applied, 1) if applied else 0,
        "active_roles": sum(r.enabled for r in roles),
        "activity": activity,
        "by_source": [{"name": row[0], "count": row[1]} for row in by_source],
        "by_role": [
            {
                "name": r.name,
                "jobs": role_job_counts.get(r.id, 0),
                "applications": application_role_counts.get(r.id, 0),
            }
            for r in roles
        ],
        "top_jobs": top_jobs,
        "recent_runs": [
            public(row)
            for row in db.scalars(
                select(m.Run).where(m.Run.user_id == user.id).order_by(m.Run.created_at.desc()).limit(5)
            ).all()
        ],
        "profile_status": {"complete": bool(profile and profile.data.get("full_name") and profile.data.get("email"))},
        "resume_status": {
            "count": len(resumes),
            "default": next((public(row) for row in resumes if row.is_default), None),
        },
        "application_timeline": [
            {
                "id": row.id,
                "job_id": row.job_id,
                "job_title": (db.get(m.Job, row.job_id).title if db.get(m.Job, row.job_id) else "Job"),
                "company": (db.get(m.Job, row.job_id).company if db.get(m.Job, row.job_id) else ""),
                "status": row.status,
                "updated_at": row.updated_at,
            }
            for row in applications
        ],
        "upcoming_interviews": [
            public(row) for row in sessions if row.status in {"AUTHORIZED", "SCHEDULED", "IN_PROGRESS"}
        ],
        "completed_rounds": [public(row) for row in sessions if row.status in {"COMPLETED", "AWAITING_REVIEW"}],
        "offers_hiring": [
            {"id": row.id, "job_id": row.job_id, "status": row.status}
            for row in applications
            if row.status in {"OFFER", "HIRED"}
        ],
        "notifications_unread": db.scalar(
            select(func.count())
            .select_from(m.Notification)
            .where(m.Notification.user_id == user.id, m.Notification.read.is_(False))
        ),
    }


# ``/api/agency/dashboard`` is owned by the completion-focused agency portal
# router.  Retain this older projection only as an explicitly named internal
# compatibility endpoint; duplicate paths previously made the selected
# implementation depend on router registration order.
@router.get("/agency/dashboard/legacy", include_in_schema=False)
def agency_dashboard(user=Depends(current_user), db=Depends(get_db)):
    if (
        user_has_role(db, user.id, "admin") or user_has_role(db, user.id, "super_admin")
    ) or user.account_type != "agency":
        raise HTTPException(403, "Agency access required")
    from backend.security import agency_membership

    agency_id = agency_membership(db, user).agency_id
    jobs = db.scalars(select(m.Job).where(m.Job.agency_id == agency_id)).all()
    applications = db.scalars(
        select(m.Application).join(m.Job, m.Job.id == m.Application.job_id).where(m.Job.agency_id == agency_id)
    ).all()
    sessions = db.scalars(
        select(m.InterviewSession)
        .join(m.Application, m.Application.id == m.InterviewSession.application_id)
        .join(m.Job, m.Job.id == m.Application.job_id)
        .where(m.Job.agency_id == agency_id)
    ).all()
    funnel = {
        status: sum(row.status == status for row in applications)
        for status in {"SUBMITTED", "SHORTLISTED", "INTERVIEW_APPROVED", "OFFER", "HIRED", "REJECTED", "WITHDRAWN"}
    }
    hired = [row for row in applications if row.status == "HIRED"]
    time_to_hire = [
        max(0, (row.updated_at - row.created_at).total_seconds() / 86400)
        for row in hired
        if row.updated_at and row.created_at
    ]
    return {
        "jobs": {
            status: sum(row.lifecycle_status == status for row in jobs)
            for status in {"DRAFT", "PUBLISHED", "PAUSED", "CLOSED"}
        },
        "applicants": len(applications),
        "applications_awaiting_review": sum(row.status in {"SUBMITTED", "INFO_REQUESTED"} for row in applications),
        "shortlisted": sum(row.status == "SHORTLISTED" for row in applications),
        "interviews_upcoming": sum(row.status in {"AUTHORIZED", "SCHEDULED", "IN_PROGRESS"} for row in sessions),
        "interviews_completed": sum(row.status == "COMPLETED" for row in sessions),
        "reports_awaiting_review": sum(row.status == "AWAITING_REVIEW" for row in sessions),
        "stages": {
            status: sum(row.status == status for row in applications)
            for status in {"SUBMITTED", "SHORTLISTED", "INTERVIEW_APPROVED", "REJECTED", "HIRED"}
        },
        "funnel": funnel,
        "conversion_rates": {
            "shortlisted_from_submitted": round(funnel["SHORTLISTED"] / funnel["SUBMITTED"] * 100, 1)
            if funnel["SUBMITTED"]
            else 0,
            "hired_from_submitted": round(funnel["HIRED"] / funnel["SUBMITTED"] * 100, 1) if funnel["SUBMITTED"] else 0,
        },
        "average_time_to_hire_days": round(sum(time_to_hire) / len(time_to_hire), 1) if time_to_hire else None,
        "offers": sum(row.status == "OFFER" for row in applications),
        "hired": sum(row.status == "HIRED" for row in applications),
    }


@router.get("/company/dashboard")
def company_dashboard(user=Depends(current_user), db=Depends(get_db)):
    """PII-free funnel metrics for the owning company organization."""
    if user.account_type != "company" or not user.organization_id:
        raise HTTPException(403, "Company access required")
    jobs = db.scalars(select(m.Job).where(m.Job.organization_id == user.organization_id)).all()
    applications = db.scalars(
        select(m.Application)
        .join(m.Job, m.Job.id == m.Application.job_id)
        .where(m.Job.organization_id == user.organization_id)
    ).all()
    offers = db.scalars(
        select(m.Offer)
        .join(m.Application, m.Application.id == m.Offer.application_id)
        .join(m.Job, m.Job.id == m.Application.job_id)
        .where(m.Job.organization_id == user.organization_id)
    ).all()
    interviews = db.scalars(
        select(m.InterviewSession)
        .join(m.Application, m.Application.id == m.InterviewSession.application_id)
        .join(m.Job, m.Job.id == m.Application.job_id)
        .where(m.Job.organization_id == user.organization_id)
    ).all()
    funnel = {
        status: sum(row.status == status for row in applications)
        for status in {"SUBMITTED", "SHORTLISTED", "INTERVIEW_APPROVED", "OFFER", "HIRED", "REJECTED", "WITHDRAWN"}
    }
    source_breakdown = {}
    for application in applications:
        source = application.source_type or "DIRECT"
        source_breakdown[source] = source_breakdown.get(source, 0) + 1
    submitted = funnel["SUBMITTED"]
    return {
        "jobs": {
            status: sum(row.lifecycle_status == status for row in jobs)
            for status in {"DRAFT", "PENDING_REVIEW", "PUBLISHED", "PAUSED", "CLOSED", "EXPIRED"}
        },
        "applicants": len(applications),
        "active_jobs": sum(job.lifecycle_status in {"ACTIVE", "PUBLISHED", "APPROVED"} for job in jobs),
        "pending_job_approvals": sum(job.lifecycle_status == "PENDING_REVIEW" for job in jobs),
        "funnel": funnel,
        "source_breakdown": source_breakdown,
        "conversion_rates": {
            "shortlisted_from_submitted": round(funnel["SHORTLISTED"] / submitted * 100, 1) if submitted else 0,
            "hired_from_submitted": round(funnel["HIRED"] / submitted * 100, 1) if submitted else 0,
        },
        "offers": funnel["OFFER"],
        "pending_offer_approvals": sum(offer.approval_status == "PENDING" for offer in offers),
        "offers_sent": sum(offer.status == "SENT" for offer in offers),
        "interviews_upcoming": sum(
            session.status in {"AUTHORIZED", "SCHEDULED", "IN_PROGRESS"} for session in interviews
        ),
        "interviews_awaiting_review": sum(session.status == "AWAITING_REVIEW" for session in interviews),
        "agency_applications": sum(row.source_type == "AGENCY" for row in applications),
        "hired": funnel["HIRED"],
    }


@router.get("/admin/dashboard")
def admin_dashboard(user=Depends(require_permission("operations.read")), db=Depends(get_db)):
    application_statuses = {
        row[0]: row[1]
        for row in db.execute(select(m.Application.status, func.count()).group_by(m.Application.status)).all()
    }
    offer_statuses = {
        row[0]: row[1] for row in db.execute(select(m.Offer.status, func.count()).group_by(m.Offer.status)).all()
    }
    recruitment_stages = {
        row[0]: row[1]
        for row in db.execute(
            select(m.RecruitmentStage.key, func.count(m.Application.id))
            .join(m.Application, m.Application.stage_id == m.RecruitmentStage.id, isouter=True)
            .where(m.RecruitmentStage.active.is_(True))
            .group_by(m.RecruitmentStage.key)
        ).all()
    }
    return {
        "users": db.scalar(select(func.count()).select_from(m.User)),
        "agencies": db.scalar(select(func.count()).select_from(m.Agency)),
        "verification_requests": db.scalar(
            select(func.count()).select_from(m.Agency).where(m.Agency.status.in_(["PENDING", "REACTIVATION_PENDING"]))
        ),
        "jobs": db.scalar(select(func.count()).select_from(m.Job).where(m.Job.posting_type == "AGENCY")),
        "jobs_pending_moderation": db.scalar(
            select(func.count()).select_from(m.Job).where(m.Job.lifecycle_status == "PENDING_REVIEW")
        ),
        "applications": db.scalar(select(func.count()).select_from(m.Application)),
        "application_statuses": application_statuses,
        "recruitment_stages": recruitment_stages,
        "offers": offer_statuses,
        "hired": application_statuses.get("HIRED", 0),
        "interviews": db.scalar(select(func.count()).select_from(m.InterviewSession)),
        "reports_awaiting_review": db.scalar(
            select(func.count()).select_from(m.InterviewSession).where(m.InterviewSession.status == "AWAITING_REVIEW")
        ),
        "tasks": {
            row[0]: row[1] for row in db.execute(select(m.Task.status, func.count()).group_by(m.Task.status)).all()
        },
        "failed_workflows": db.scalar(
            select(func.count()).select_from(m.Task).where(m.Task.status.in_(["FAILED", "DEAD"]))
        ),
        "notification_failures": db.scalar(
            select(func.count()).select_from(m.NotificationDelivery).where(m.NotificationDelivery.status == "FAILED")
        ),
        "security_events": db.scalar(
            select(func.count()).select_from(m.Audit).where(m.Audit.action.like("%security%"))
        ),
        "audit_events": db.scalar(select(func.count()).select_from(m.Audit)),
    }


@router.get("/admin/workflows")
def admin_workflows(user=Depends(require_permission("workflows.read")), db=Depends(get_db)):
    return [
        public(row)
        for row in db.scalars(
            select(m.WorkflowDefinition)
            .where(m.WorkflowDefinition.scope_type == "PLATFORM")
            .order_by(m.WorkflowDefinition.name, m.WorkflowDefinition.version.desc())
        ).all()
    ]


@router.get("/admin/workflows/meta")
def admin_workflows_meta(user=Depends(require_permission("workflows.read"))):
    return {
        "triggers": [
            {
                "value": "agency_verified",
                "label": "Agency Verified",
                "description": "When an agency is verified/approved",
            },
            {"value": "job_published", "label": "Job Published", "description": "When a job is published"},
            {
                "value": "application_created",
                "label": "Application Created",
                "description": "When a candidate creates an application",
            },
            {
                "value": "application_submitted",
                "label": "Application Submitted",
                "description": "When a candidate submits an application",
            },
            {
                "value": "interview_completed",
                "label": "Interview Completed",
                "description": "When an interview session is completed",
            },
            {
                "value": "interview_reviewed",
                "label": "Interview Reviewed",
                "description": "When an interview is reviewed by a recruiter",
            },
            {
                "value": "notification_delivery_failed",
                "label": "Notification Delivery Failed",
                "description": "When a notification fails to deliver",
            },
        ],
        "conditions": [
            {
                "value": "agency_approved",
                "label": "Agency Approved",
                "description": "Check if agency is approved/verified",
            },
            {"value": "job_published", "label": "Job Published", "description": "Check if job is published"},
            {
                "value": "application_status",
                "label": "Application Status",
                "description": "Check application status",
                "params": [
                    {
                        "name": "value",
                        "label": "Status",
                        "type": "select",
                        "options": [
                            "SHORTLISTED",
                            "SUBMITTED",
                            "INFO_REQUESTED",
                            "ON_HOLD",
                            "INTERVIEW_APPROVED",
                            "OFFER",
                            "OFFER_ACCEPTED",
                            "OFFER_DECLINED",
                            "HIRED",
                            "REJECTED",
                            "WITHDRAWN",
                        ],
                    }
                ],
            },
            {
                "value": "interview_status",
                "label": "Interview Status",
                "description": "Check interview session status",
                "params": [
                    {
                        "name": "value",
                        "label": "Status",
                        "type": "select",
                        "options": [
                            "AUTHORIZED",
                            "SCHEDULED",
                            "IN_PROGRESS",
                            "COMPLETED",
                            "AWAITING_REVIEW",
                            "EXPIRED",
                            "FAILED",
                            "CANCELLED",
                        ],
                    }
                ],
            },
            {
                "value": "match_score_at_least",
                "label": "Match Score At Least",
                "description": "Check if match score meets threshold",
                "params": [{"name": "value", "label": "Minimum Score", "type": "number", "min": 0, "max": 100}],
            },
            {
                "value": "preference_enabled",
                "label": "Preference Enabled",
                "description": "Check if a user preference is enabled",
                "params": [{"name": "value", "label": "Preference Key", "type": "string"}],
            },
        ],
        "actions": [
            {
                "value": "notify_user",
                "label": "Notify User",
                "description": "Send a notification to the user",
                "params": [
                    {"name": "title", "label": "Title", "type": "string"},
                    {"name": "body", "label": "Message", "type": "string"},
                    {"name": "href", "label": "Link", "type": "string"},
                    {
                        "name": "category",
                        "label": "Category",
                        "type": "select",
                        "options": ["info", "action", "workflow", "application", "interview", "error"],
                    },
                ],
            },
            {
                "value": "mark_application_status",
                "label": "Mark Application Status",
                "description": "Change application status",
                "params": [
                    {
                        "name": "status",
                        "label": "Status",
                        "type": "select",
                        "options": ["SHORTLISTED", "REJECTED", "INFO_REQUESTED", "ON_HOLD", "INTERVIEW_APPROVED"],
                    }
                ],
            },
            {
                "value": "create_interview_session",
                "label": "Create Interview Session",
                "description": "Authorize first interview round for application",
                "params": [],
            },
            {"value": "audit", "label": "Audit Log", "description": "Create an audit log entry", "params": []},
        ],
    }


@router.post("/admin/workflows", status_code=201)
def create_admin_workflow(
    data: s.WorkflowDefinitionInput, user=Depends(require_permission("workflows.manage")), db=Depends(get_db)
):
    validate_definition(data.trigger, data.definition, data.policy)
    version = (
        db.scalar(
            select(func.max(m.WorkflowDefinition.version)).where(
                m.WorkflowDefinition.scope_type == "PLATFORM",
                m.WorkflowDefinition.scope_id.is_(None),
                m.WorkflowDefinition.name == data.name,
            )
        )
        or 0
    ) + 1
    row = m.WorkflowDefinition(
        scope_type="PLATFORM",
        name=data.name,
        version=version,
        trigger=data.trigger,
        definition=data.definition,
        policy=data.policy,
        owner_user_id=user.id,
        approval_status="DRAFT",
        test_mode=True,
    )
    db.add(row)
    audit(db, user.id, "workflow.created", data.name, version=version)
    db.commit()
    return public(row)


@router.get("/admin/workflows/{workflow_id}")
def get_admin_workflow(workflow_id: str, user=Depends(require_permission("workflows.read")), db=Depends(get_db)):
    row = db.get(m.WorkflowDefinition, workflow_id)
    if not row or row.scope_type != "PLATFORM":
        raise HTTPException(404, "Workflow not found")
    return public(row)


@router.put("/admin/workflows/{workflow_id}")
def update_admin_workflow(
    workflow_id: str,
    data: s.WorkflowDefinitionInput,
    user=Depends(require_permission("workflows.manage")),
    db=Depends(get_db),
):
    row = db.get(m.WorkflowDefinition, workflow_id)
    if not row or row.scope_type != "PLATFORM":
        raise HTTPException(404, "Workflow not found")
    validate_definition(data.trigger, data.definition, data.policy)
    row.trigger = data.trigger
    row.definition = data.definition
    row.policy = data.policy
    audit(db, user.id, "workflow.updated", row.id, version=row.version)
    db.commit()
    return public(row)


@router.post("/admin/workflows/{workflow_id}/decision")
def decide_admin_workflow(
    workflow_id: str,
    data: s.WorkflowDecisionInput,
    user=Depends(require_permission("workflows.manage")),
    db=Depends(get_db),
):
    row = db.get(m.WorkflowDefinition, workflow_id)
    if not row or row.scope_type != "PLATFORM":
        raise HTTPException(404, "Workflow not found")
    if data.status == "ACTIVATE":
        validate_definition(row.trigger, row.definition, row.policy)
        row.status = "ACTIVE"
    elif data.status == "PAUSE":
        row.status = "PAUSED"
    else:
        row.status = "RETIRED"
    audit(db, user.id, "workflow." + data.status.lower(), row.id, version=row.version)
    db.commit()
    return public(row)


@router.get("/admin/workflow-executions")
def admin_workflow_executions(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    user=Depends(require_permission("workflows.read")),
    db=Depends(get_db),
):
    statement = select(m.WorkflowExecution).order_by(m.WorkflowExecution.created_at.desc())
    total = db.scalar(select(func.count()).select_from(statement.subquery()))
    rows = db.scalars(statement.offset((page - 1) * page_size).limit(page_size)).all()
    return {"items": [public(row) for row in rows], "total": total, "page": page, "page_size": page_size}


@router.get("/daily-summary")
def get_daily_summary(user=Depends(current_user), db=Depends(get_db)):
    from backend.summary import daily_summary

    return daily_summary(db, user.id)


@router.get("/health")
def health():
    """Cheap process liveness probe; dependency checks belong to /ready."""
    return {"status": "ok", "api": "UP"}


@router.get("/ready")
def ready(db=Depends(get_db)):
    """Bounded readiness probe with a deliberately small, non-sensitive response."""
    checks = {"database": "UP", "storage": "UP"}
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        checks["database"] = "UNAVAILABLE"

    if settings().storage_backend == "s3":
        try:
            storage._client().head_bucket(Bucket=settings().s3_bucket)
        except Exception:
            checks["storage"] = "UNAVAILABLE"
    elif not settings().storage_path.is_dir():
        checks["storage"] = "UNAVAILABLE"

    if settings().app_env == "production":
        checks["antivirus"] = "CONFIGURED" if settings().antivirus_command.strip() else "UNAVAILABLE"
        try:
            client = redis.Redis.from_url(settings().redis_url, socket_connect_timeout=1, socket_timeout=1)
            client.ping()
            client.close()
            checks["broker"] = "UP"
        except Exception:
            checks["broker"] = "UNAVAILABLE"
    else:
        checks["broker"] = "NOT_REQUIRED"
        checks["antivirus"] = "NOT_REQUIRED"

    ready_state = all(value in {"UP", "NOT_REQUIRED", "CONFIGURED"} for value in checks.values())
    payload = {"status": "ready" if ready_state else "not_ready", "checks": checks}
    return JSONResponse(payload, status_code=200 if ready_state else 503)


@router.get("/system-health")
def system_health(user=Depends(current_user), db=Depends(get_db)):
    db.execute(text("SELECT 1"))
    try:
        client = redis.Redis.from_url(settings().redis_url, socket_connect_timeout=1, socket_timeout=1)
        client.ping()
        redis_status = "UP"
        client.close()
    except Exception:
        redis_status = "UNAVAILABLE"
    heartbeats = {row.service: row.seen_at for row in db.scalars(select(m.Heartbeat)).all()}
    cutoff = m.utcnow() - timedelta(seconds=90)
    counts = db.execute(
        select(m.Task.status, func.count()).where(m.Task.user_id == user.id).group_by(m.Task.status)
    ).all()
    return {
        "api": "UP",
        "database": "UP",
        "database_engine": db.bind.dialect.name,
        "storage_backend": settings().storage_backend,
        "antivirus": "CONFIGURED" if settings().antivirus_command.strip() else "DETERMINISTIC_ONLY",
        "redis": redis_status,
        "worker": "UP" if heartbeats.get("worker", cutoff) > cutoff else "NO_RECENT_HEARTBEAT",
        "scheduler": "UP" if heartbeats.get("scheduler", cutoff) > cutoff else "NO_RECENT_HEARTBEAT",
        "heartbeats": heartbeats,
        "tasks": {row[0]: row[1] for row in counts},
        "email": "CONFIGURED" if settings().smtp_host else "NOT_CONFIGURED",
    }


@router.get("/admin")
def admin(user=Depends(admin_user), db=Depends(get_db)):
    return {
        "users": [public(row) for row in db.scalars(select(m.User)).all()],
        "tasks": [
            public(row) for row in db.scalars(select(m.Task).order_by(m.Task.created_at.desc()).limit(100)).all()
        ],
        "audit": [
            public(row) for row in db.scalars(select(m.Audit).order_by(m.Audit.created_at.desc()).limit(200)).all()
        ],
        "runs": [public(row) for row in db.scalars(select(m.Run).order_by(m.Run.created_at.desc()).limit(100)).all()],
    }


@router.get("/settings")
def get_settings(user=Depends(current_user), db=Depends(get_db)):
    return {
        row.key: row.value
        for row in db.scalars(select(m.SystemSetting).where(m.SystemSetting.user_id == user.id)).all()
    }


@router.get("/saved-searches")
def saved_searches(user=Depends(current_user), db=Depends(get_db)):
    row = db.scalar(
        select(m.SystemSetting).where(m.SystemSetting.user_id == user.id, m.SystemSetting.key == "saved_searches")
    )
    return {"items": row.value.get("items", []) if row else []}


@router.get("/saved-jobs")
def saved_jobs(user=Depends(current_user), db=Depends(get_db)):
    row = db.scalar(
        select(m.SystemSetting).where(m.SystemSetting.user_id == user.id, m.SystemSetting.key == "saved_jobs")
    )
    return {"items": row.value.get("items", []) if row else []}


@router.put("/saved-jobs")
def save_jobs(data: list[str], user=Depends(current_user), db=Depends(get_db)):
    items = list(dict.fromkeys(data))[:100]
    if items:
        visible = db.scalars(
            select(m.Job.id).where(
                m.Job.id.in_(items),
                (m.Job.user_id == user.id)
                | (
                    (m.Job.posting_type == "AGENCY")
                    & (m.Job.lifecycle_status == "PUBLISHED")
                    & (m.Job.approval_status == "APPROVED")
                ),
            )
        ).all()
        items = [job_id for job_id in items if job_id in set(visible)]
    row = db.scalar(
        select(m.SystemSetting).where(m.SystemSetting.user_id == user.id, m.SystemSetting.key == "saved_jobs")
    )
    if not row:
        row = m.SystemSetting(user_id=user.id, key="saved_jobs")
        db.add(row)
    row.value = {"items": items}
    db.commit()
    return {"items": items}


@router.put("/saved-searches")
def save_saved_searches(data: list[s.SavedSearchInput], user=Depends(current_user), db=Depends(get_db)):
    if len(data) > 10:
        raise HTTPException(422, "You can save up to 10 searches")
    # Keep older saved-search records compact; alert fields are only stored
    # when the caller explicitly configures them.
    items = [item.model_dump(exclude_unset=True) for item in data]
    row = db.scalar(
        select(m.SystemSetting).where(m.SystemSetting.user_id == user.id, m.SystemSetting.key == "saved_searches")
    )
    if not row:
        row = m.SystemSetting(user_id=user.id, key="saved_searches")
        db.add(row)
    row.value = {"items": items}
    db.commit()
    return {"items": items}


class Preferences(s.Input):
    theme: str = s.Field(default="light", pattern="^(light|dark)$")
    daily_summary: bool = True
    high_match_notifications: bool = True
    email_notifications: bool = False
    sms_notifications: bool = False
    push_notifications: bool = False
    quiet_hours_start: str | None = s.Field(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    quiet_hours_end: str | None = s.Field(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")


@router.put("/settings")
def save_settings(data: Preferences, user=Depends(current_user), db=Depends(get_db)):
    row = db.scalar(
        select(m.SystemSetting).where(m.SystemSetting.user_id == user.id, m.SystemSetting.key == "preferences")
    )
    if not row:
        row = m.SystemSetting(user_id=user.id, key="preferences")
        db.add(row)
    row.value = data.model_dump(exclude_unset=True)
    if not data.email_notifications:
        row.value.pop("email_notifications", None)
    for key in ("quiet_hours_start", "quiet_hours_end"):
        if row.value.get(key) is None:
            row.value.pop(key, None)
    db.commit()
    return {"preferences": row.value}


@router.get("/account/export")
def export_account(user=Depends(current_user), db=Depends(get_db)):
    data = {"user": public(user)}
    for mapper in Base.registry.mappers:
        model = mapper.class_
        if hasattr(model, "user_id") and model not in {m.Session, m.Connection, m.OAuthGrant}:
            data[model.__tablename__] = [
                public(row) for row in db.scalars(select(model).where(model.user_id == user.id)).all()
            ]
    audit(db, user.id, "account.exported", user.id)
    db.commit()
    return data


class DeleteAccount(s.Input):
    password: str
    confirmation: str = s.Field(pattern="^DELETE MY ACCOUNT$")


@router.delete("/account")
def delete_account(data: DeleteAccount, response: Response, user=Depends(current_user), db=Depends(get_db)):
    if not password_hasher.verify(data.password, user.password_hash):
        raise HTTPException(403, "Password is incorrect")
    files = [row.storage_key for row in db.scalars(select(m.Resume).where(m.Resume.user_id == user.id)).all()]
    cleanups = [storage_cleanup.enqueue(db, key, "account_deleted") for key in files]
    db.delete(user)
    db.commit()
    for cleanup in cleanups:
        storage_cleanup.process(db, cleanup.id)
    response.delete_cookie("jobagent_session", path="/api")
    return {"ok": True}


@router.get("/dashboard/executive")
def get_executive_dashboard(
    days: int = Query(30, ge=1, le=365),
    user=Depends(require_role("super_admin")),
    db=Depends(get_db),
):
    from backend.summary import executive_dashboard

    return executive_dashboard(db, days)


@router.get("/dashboard/agency/{agency_id}")
def get_agency_dashboard(
    agency_id: str,
    days: int = Query(30, ge=1, le=365),
    user=Depends(require_permission("agencies.read")),
    db=Depends(get_db),
):
    from backend.recruiting_dashboard import agency_dashboard

    result = agency_dashboard(db, agency_id, days)
    if not result:
        raise HTTPException(404, "Agency not found")
    return result


@router.get("/dashboard/candidate")
def get_candidate_dashboard(
    days: int = Query(30, ge=1, le=365),
    user=Depends(company_user),
    db=Depends(get_db),
):
    from backend.summary import candidate_dashboard

    return candidate_dashboard(db, user.id, days)
