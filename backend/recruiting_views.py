"""Shared recruiting projections and input normalization.

Kept outside ``backend.api`` so candidate, company, and agency endpoints do
not depend on one another's transport modules.
"""

from datetime import timezone
from urllib.parse import urlsplit, urlunsplit

from backend import models as m
from backend import schemas as s
from backend.security import public


def clean_url(value):
    parsed = urlsplit(str(value))
    return urlunsplit((parsed.scheme.lower(), parsed.netloc.lower(), parsed.path.rstrip("/"), parsed.query, ""))


def agency_job_view(db, job):
    result = public(job)
    owner = db.get(m.User, job.user_id)
    agency = db.get(m.Agency, job.agency_id) if job.agency_id else None
    result["agency"] = (
        {"id": agency.id, "name": agency.name} if agency else ({"id": owner.id, "name": owner.name} if owner else None)
    )
    return result


def job_values(data: s.AgencyJobInput):
    deadline = data.application_deadline
    if deadline and deadline.tzinfo:
        deadline = deadline.astimezone(timezone.utc).replace(tzinfo=None)
    return {
        "title": data.title,
        "company": data.company,
        "location": data.location,
        "description": data.description,
        "skills": data.mandatory_skills or data.skills,
        "responsibilities": data.responsibilities,
        "required_qualifications": data.required_qualifications,
        "mandatory_skills": data.mandatory_skills,
        "preferred_skills": data.preferred_skills,
        "education": data.education,
        "certifications": data.certifications,
        "application_deadline": deadline,
        "vacancies": data.vacancies,
        "recruiter_contact": str(data.recruiter_contact or ""),
        "details": {
            "work_mode": data.work_mode,
            "employment_type": data.employment_type,
            "salary_min": data.salary_min,
            "salary_max": data.salary_max,
            "currency": data.currency,
            "experience_min": data.experience_min,
            "experience_max": data.experience_max,
            "mandatory_skill_proficiency": data.mandatory_skill_proficiency,
            "preferred_skill_proficiency": data.preferred_skill_proficiency,
            "round1_mode": data.round1_mode,
        },
        "hiring_mode": data.hiring_mode,
    }
