"""Recruiting dashboard queries shared by recruiting-facing API routes."""

from datetime import timedelta

from sqlalchemy import func, select

from backend import models as m
from backend.security import public


def agency_dashboard(db, agency_id, days=30):
    """Return agency-scoped recruiting metrics without API-layer coupling."""
    agency = db.get(m.Agency, agency_id)
    if not agency:
        return None

    cutoff = m.utcnow() - timedelta(days=days)
    total_jobs = db.scalar(select(func.count()).select_from(m.Job).where(m.Job.agency_id == agency_id))
    active_jobs = db.scalar(
        select(func.count())
        .select_from(m.Job)
        .where(m.Job.agency_id == agency_id, m.Job.lifecycle_status.in_(["PUBLISHED", "APPROVED"]))
    )
    expired_jobs = db.scalar(
        select(func.count())
        .select_from(m.Job)
        .where(m.Job.agency_id == agency_id, m.Job.lifecycle_status.in_(["EXPIRED", "CLOSED"]))
    )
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
    funnel = db.execute(
        select(m.Application.status, func.count())
        .join(m.Job, m.Job.id == m.Application.job_id)
        .where(m.Job.agency_id == agency_id, m.Application.created_at >= cutoff)
        .group_by(m.Application.status)
    ).all()
    placements = db.scalar(
        select(func.count())
        .select_from(m.Application)
        .join(m.Job, m.Job.id == m.Application.job_id)
        .where(m.Job.agency_id == agency_id, m.Application.status == "HIRED", m.Application.updated_at >= cutoff)
    )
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
        recruiter_stats.append({"recruiter": public(recruiter), "applications_handled": apps_handled or 0})

    return {
        "agency": public(agency),
        "period_days": days,
        "jobs": {"total": total_jobs, "active": active_jobs, "expired": expired_jobs},
        "applications": {
            "total": total_applications,
            "recent": recent_applications,
            "funnel": {status: count for status, count in funnel},
        },
        "placements": placements,
        "recruiters": recruiter_stats,
    }
