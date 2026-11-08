"""Small, privacy-safe projections used by public SEO endpoints."""

import re
from urllib.parse import quote

from backend import models as m

_NON_WORD = re.compile(r"[^a-z0-9]+")


def slugify(value: str) -> str:
    slug = _NON_WORD.sub("-", (value or "").strip().casefold()).strip("-")
    return slug or "job"


def public_job_path(job) -> str:
    return f"/jobs/{quote(slugify(job.title), safe='')}-{job.id}"


def public_job_projection(job, similar_jobs=None) -> dict:
    """Return only fields intentionally approved for public job pages."""
    details = job.details or {}
    result = {
        "id": job.id,
        "canonical_path": public_job_path(job),
        "title": job.title,
        "company": job.company,
        "location": job.location,
        "description": job.description,
        "url": job.url,
        "skills": job.skills or [],
        "responsibilities": job.responsibilities,
        "required_qualifications": job.required_qualifications,
        "education": job.education,
        "certifications": job.certifications or [],
        "application_deadline": job.application_deadline,
        "expires_at": job.expires_at,
        "posted_at": job.posted_at,
        "published_at": job.published_at,
        "created_at": job.created_at,
        "details": {
            key: details.get(key)
            for key in (
                "work_mode",
                "employment_type",
                "salary_min",
                "salary_max",
                "currency",
                "experience_min",
                "experience_max",
            )
            if details.get(key) is not None
        },
    }
    if similar_jobs is not None:
        result["similar_jobs"] = [public_job_projection(item) for item in similar_jobs]
    return result


def public_job_predicate(now):
    """SQLAlchemy conditions for an active, public, non-expired job."""
    return (
        m.Job.posting_type.in_(["AGENCY", "COMPANY"]),
        m.Job.hiring_mode.in_(["DIRECT_ONLY", "DIRECT_AND_AGENCY"]),
        m.Job.lifecycle_status.in_(["ACTIVE", "PUBLISHED"]),
        m.Job.approval_status == "APPROVED",
        m.Job.ignored.is_(False),
        (m.Job.expires_at.is_(None) | (m.Job.expires_at > now)),
        (m.Job.application_deadline.is_(None) | (m.Job.application_deadline > now)),
    )
