from datetime import timedelta

from sqlalchemy import func, select

from backend import models as m
from backend.security import public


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


def executive_dashboard(db, days=30):
    """Platform-wide executive dashboard metrics."""
    cutoff = m.utcnow() - timedelta(days=days)

    total_users = db.scalar(select(func.count()).select_from(m.User).where(m.User.active.is_(True)))
    total_agencies = db.scalar(
        select(func.count()).select_from(m.Agency).where(m.Agency.status.in_(["VERIFIED", "APPROVED"]))
    )
    total_jobs = db.scalar(select(func.count()).select_from(m.Job))
    total_applications = db.scalar(select(func.count()).select_from(m.Application))

    recent_users = db.scalar(
        select(func.count()).select_from(m.User).where(m.User.created_at >= cutoff, m.User.active.is_(True))
    )
    recent_jobs = db.scalar(select(func.count()).select_from(m.Job).where(m.Job.created_at >= cutoff))
    recent_applications = db.scalar(
        select(func.count()).select_from(m.Application).where(m.Application.created_at >= cutoff)
    )

    # Application funnel
    funnel = db.execute(
        select(m.Application.status, func.count())
        .where(m.Application.created_at >= cutoff)
        .group_by(m.Application.status)
    ).all()
    funnel_data = {status: count for status, count in funnel}

    # Conversion rates
    submitted = funnel_data.get("SUBMITTED", 0)
    hired = funnel_data.get("HIRED", 0)
    conversion_rate = round(hired / submitted * 100, 2) if submitted > 0 else 0

    # Revenue metrics (for agency placements)
    offers_accepted = db.scalar(
        select(func.count()).select_from(m.Offer).where(m.Offer.status == "ACCEPTED", m.Offer.created_at >= cutoff)
    )

    # Top sources
    top_sources = db.execute(
        select(m.Source.name, func.count(m.Job.id))
        .join(m.JobSource, m.JobSource.source_id == m.Source.id)
        .join(m.Job, m.Job.id == m.JobSource.job_id)
        .where(m.Job.created_at >= cutoff)
        .group_by(m.Source.name)
        .order_by(func.count(m.Job.id).desc())
        .limit(10)
    ).all()

    return {
        "period_days": days,
        "totals": {
            "users": total_users,
            "agencies": total_agencies,
            "jobs": total_jobs,
            "applications": total_applications,
        },
        "recent_activity": {
            "new_users": recent_users,
            "new_jobs": recent_jobs,
            "new_applications": recent_applications,
        },
        "funnel": funnel_data,
        "conversion_rate": conversion_rate,
        "placements": offers_accepted,
        "top_sources": [{"source": s, "jobs": c} for s, c in top_sources],
    }


def agency_dashboard(db, agency_id, days=30):
    """Agency-specific dashboard metrics."""
    agency = db.get(m.Agency, agency_id)
    if not agency:
        return None

    cutoff = m.utcnow() - timedelta(days=days)

    # Agency jobs
    total_jobs = db.scalar(select(func.count()).select_from(m.Job).where(m.Job.agency_id == agency_id))
    active_jobs = db.scalar(
        select(func.count())
        .select_from(m.Job)
        .where(
            m.Job.agency_id == agency_id,
            m.Job.lifecycle_status.in_(["PUBLISHED", "APPROVED"]),
        )
    )
    expired_jobs = db.scalar(
        select(func.count())
        .select_from(m.Job)
        .where(
            m.Job.agency_id == agency_id,
            m.Job.lifecycle_status.in_(["EXPIRED", "CLOSED"]),
        )
    )

    # Applications
    total_applications = db.scalar(
        select(func.count())
        .select_from(m.Application)
        .join(m.Job, m.Job.id == m.Application.job_id)
        .where(m.Job.agency_id == agency_id)
    )
    recent_applications = db.scalar(
        select(func.count())
        .select_from(m.Application)
        .join(m.Job, m.Job.id == m.Application.job_id)
        .where(m.Job.agency_id == agency_id, m.Application.created_at >= cutoff)
    )

    # Application funnel
    funnel = db.execute(
        select(m.Application.status, func.count())
        .join(m.Job, m.Job.id == m.Application.job_id)
        .where(m.Job.agency_id == agency_id, m.Application.created_at >= cutoff)
        .group_by(m.Application.status)
    ).all()
    funnel_data = {status: count for status, count in funnel}

    # Placements
    placements = db.scalar(
        select(func.count())
        .select_from(m.Application)
        .join(m.Job, m.Job.id == m.Application.job_id)
        .where(m.Job.agency_id == agency_id, m.Application.status == "HIRED", m.Application.updated_at >= cutoff)
    )

    # Recruiter performance
    recruiters = db.scalars(
        select(m.User)
        .join(m.AgencyMember, m.AgencyMember.user_id == m.User.id)
        .where(m.AgencyMember.agency_id == agency_id, m.AgencyMember.active.is_(True))
    ).all()

    recruiter_stats = []
    for recruiter in recruiters:
        apps_handled = db.scalar(
            select(func.count())
            .select_from(m.Application)
            .join(m.Job, m.Job.id == m.Application.job_id)
            .where(
                m.Job.agency_id == agency_id, m.Application.stage_id.is_not(None), m.Application.updated_at >= cutoff
            )
        )
        recruiter_stats.append(
            {
                "recruiter": public(recruiter),
                "applications_handled": apps_handled or 0,
            }
        )

    return {
        "agency": public(agency),
        "period_days": days,
        "jobs": {
            "total": total_jobs,
            "active": active_jobs,
            "expired": expired_jobs,
        },
        "applications": {
            "total": total_applications,
            "recent": recent_applications,
            "funnel": funnel_data,
        },
        "placements": placements,
        "recruiters": recruiter_stats,
    }


def candidate_dashboard(db, user_id, days=30):
    """Candidate-specific dashboard metrics."""
    user = db.get(m.User, user_id)
    if not user:
        return None

    cutoff = m.utcnow() - timedelta(days=days)

    # Applications
    total_applications = db.scalar(
        select(func.count()).select_from(m.Application).where(m.Application.user_id == user_id)
    )
    recent_applications = db.scalar(
        select(func.count())
        .select_from(m.Application)
        .where(m.Application.user_id == user_id, m.Application.created_at >= cutoff)
    )

    # Application funnel
    funnel = db.execute(
        select(m.Application.status, func.count())
        .where(m.Application.user_id == user_id, m.Application.created_at >= cutoff)
        .group_by(m.Application.status)
    ).all()
    funnel_data = {status: count for status, count in funnel}

    # Interviews
    total_interviews = db.scalar(
        select(func.count())
        .select_from(m.InterviewSession)
        .join(m.Application, m.Application.id == m.InterviewSession.application_id)
        .where(m.Application.user_id == user_id)
    )
    upcoming_interviews = db.scalar(
        select(func.count())
        .select_from(m.InterviewSession)
        .join(m.Application, m.Application.id == m.InterviewSession.application_id)
        .where(
            m.Application.user_id == user_id,
            m.InterviewSession.status == "SCHEDULED",
            m.InterviewSession.scheduled_for >= m.utcnow(),
        )
    )

    # Offers
    offers = db.scalar(
        select(func.count())
        .select_from(m.Offer)
        .join(m.Application, m.Application.id == m.Offer.application_id)
        .where(m.Application.user_id == user_id)
    )
    pending_offers = db.scalar(
        select(func.count())
        .select_from(m.Offer)
        .join(m.Application, m.Application.id == m.Offer.application_id)
        .where(m.Application.user_id == user_id, m.Offer.status == "SENT")
    )

    # Match scores distribution
    matches = db.scalars(select(m.Match.score).where(m.Match.user_id == user_id)).all()
    match_scores = [m for m in matches if m is not None]
    avg_match = round(sum(match_scores) / len(match_scores), 1) if match_scores else 0

    # Resume status
    resume_count = db.scalar(
        select(func.count()).select_from(m.Resume).where(m.Resume.user_id == user_id, m.Resume.deleted_at.is_(None))
    )
    default_resume = db.scalar(
        select(m.Resume).where(
            m.Resume.user_id == user_id, m.Resume.is_default.is_(True), m.Resume.deleted_at.is_(None)
        )
    )

    return {
        "user": public(user),
        "period_days": days,
        "applications": {
            "total": total_applications,
            "recent": recent_applications,
            "funnel": funnel_data,
        },
        "interviews": {
            "total": total_interviews,
            "upcoming": upcoming_interviews,
        },
        "offers": {
            "total": offers,
            "pending": pending_offers,
        },
        "matching": {
            "average_score": avg_match,
            "total_matches": len(match_scores),
        },
        "resumes": {
            "count": resume_count,
            "has_default": default_resume is not None,
        },
    }
