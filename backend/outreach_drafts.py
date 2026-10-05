"""Opt-in discovery drafts for existing, provenance-backed business contacts."""

from fastapi import HTTPException
from sqlalchemy import func, select

from backend import models as m
from backend.emailer import render
from backend.security import audit
from backend.services import quota


def draft_for_match(db, role, job):
    if not role.config.get("email_enabled"):
        return 0
    template = (
        db.get(m.EmailTemplate, role.config.get("email_template_id")) if role.config.get("email_template_id") else None
    )
    if not template or template.user_id != role.user_id:
        return 0
    # Serialize drafts for this job across role/source runs. Never infer a personal address.
    db.refresh(job, with_for_update=True)
    contact = db.scalar(
        select(m.Contact)
        .where(
            m.Contact.user_id == role.user_id, func.lower(func.trim(m.Contact.company)) == job.company.strip().lower()
        )
        .order_by(m.Contact.consent.desc(), m.Contact.created_at)
        .limit(1)
    )
    if not contact or not contact.source:
        return 0
    existing = db.scalar(
        select(m.EmailMessage.id).where(
            m.EmailMessage.user_id == role.user_id,
            m.EmailMessage.job_id == job.id,
            m.EmailMessage.recipient == contact.email,
        )
    )
    if existing:
        return 0
    profile = db.scalar(select(m.Profile).where(m.Profile.user_id == role.user_id))
    info = profile.data if profile else {}
    candidate = db.get(m.User, role.user_id)
    values = {
        "candidate_name": info.get("full_name") or candidate.name,
        "recruiter_name": contact.name,
        "company": job.company,
        "job_title": job.title,
        "job_url": job.url,
        "skills": ", ".join(info.get("skills", [])),
        "experience": info.get("experience", ""),
        "role_name": role.name,
    }
    subject, body = render(template.subject, values), render(template.body, values)
    if not subject or not body or len(subject) > 250 or len(body) > 20000 or "\r" in subject or "\n" in subject:
        raise ValueError("Outreach template produced an invalid subject or message; review the template")
    try:
        quota(db, role.user_id, "drafts:" + role.id, role.config.get("daily_email_draft_limit", 10))
    except HTTPException as exc:
        if exc.status_code == 429:
            return 0
        raise
    draft = m.EmailMessage(
        user_id=role.user_id,
        contact_id=contact.id,
        job_id=job.id,
        recipient=contact.email,
        provider=role.config.get("email_provider", "smtp"),
        subject=subject,
        body=body,
        status="DRAFT",
        authorized=False,
    )
    db.add(draft)
    db.flush()
    audit(db, role.user_id, "email.auto_drafted", draft.id, role_id=role.id, job_id=job.id)
    return 1
