from datetime import timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select

from backend import models as m
from backend import schemas as s
from backend.config import settings
from backend.db import get_db
from backend.emailer import render, smtp_client
from backend.security import audit, current_user, encrypt, owned, public
from backend.services import quota

router = APIRouter(prefix="/api", tags=["Connections and outreach"])


@router.get("/connections")
def connections(user=Depends(current_user), db=Depends(get_db)):
    return [public(row) for row in db.scalars(select(m.Connection).where(m.Connection.user_id == user.id)).all()]


@router.post("/connections")
def connect(data: s.ConnectionInput, user=Depends(current_user), db=Depends(get_db)):
    row = db.scalar(select(m.Connection).where(m.Connection.user_id == user.id, m.Connection.provider == data.provider))
    if not row:
        row = m.Connection(user_id=user.id, provider=data.provider)
        db.add(row)
    row.encrypted_secret = encrypt({"username": data.username, "password": data.password})
    row.status, row.tested_at = "UNTESTED", None
    db.flush()
    audit(db, user.id, "connection.saved", row.id)
    db.commit()
    return public(row)


@router.post("/connections/{connection_id}/test")
def test_connection(connection_id: str, user=Depends(current_user), db=Depends(get_db)):
    row = owned(db, m.Connection, connection_id, user.id)
    quota(db, user.id, "connection-test", 5, hourly=True)
    db.commit()
    try:
        if row.provider == "smtp":
            client = smtp_client(db, user.id)
            client.quit()
        else:
            from backend.oauth import test_oauth

            test_oauth(db, row)
        row.status = "CONNECTED"
    except Exception:
        row.status = "ERROR"
    row.tested_at = m.utcnow()
    db.commit()
    return {
        **public(row),
        "message": "Connection authenticated"
        if row.status == "CONNECTED"
        else "Connection failed. Check server settings or reconnect the provider; no test email was sent.",
    }


@router.delete("/connections/{connection_id}")
def disconnect(connection_id: str, user=Depends(current_user), db=Depends(get_db)):
    row = owned(db, m.Connection, connection_id, user.id)
    audit(db, user.id, "connection.revoked", row.id)
    db.delete(row)
    db.commit()
    return {"ok": True}


@router.get("/emails")
def emails(user=Depends(current_user), db=Depends(get_db)):
    return [
        public(row)
        for row in db.scalars(
            select(m.EmailMessage).where(m.EmailMessage.user_id == user.id).order_by(m.EmailMessage.created_at.desc())
        ).all()
    ]


@router.post("/emails", status_code=201)
def draft_email(data: s.EmailInput, user=Depends(current_user), db=Depends(get_db)):
    contact = owned(db, m.Contact, data.contact_id, user.id)
    job = owned(db, m.Job, data.job_id, user.id) if data.job_id else None
    template = owned(db, m.EmailTemplate, data.template_id, user.id) if data.template_id else None
    profile = db.scalar(select(m.Profile).where(m.Profile.user_id == user.id))
    info = profile.data
    values = {
        "candidate_name": info.get("full_name", user.name),
        "recruiter_name": contact.name,
        "company": job.company if job else contact.company,
        "job_title": job.title if job else "",
        "job_url": job.url if job else "",
        "skills": ", ".join(info.get("skills", [])),
        "experience": info.get("experience", ""),
        "role_name": job.title if job else "",
    }
    try:
        subject = render(template.subject if template else data.subject, values)
        body = render(template.body if template else data.body, values)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    if not subject or not body or "\n" in subject or "\r" in subject or len(subject) > 250:
        raise HTTPException(422, "Provide a valid subject and message body")
    row = m.EmailMessage(
        user_id=user.id,
        contact_id=contact.id,
        job_id=job.id if job else None,
        recipient=contact.email,
        subject=subject,
        body=body,
        status="DRAFT",
        provider=data.provider,
    )
    db.add(row)
    db.flush()
    audit(db, user.id, "email.drafted", row.id)
    db.commit()
    return public(row)


class EditDraft(s.Input):
    subject: str = s.Field(min_length=1, max_length=250, pattern=r"^[^\r\n]+$")
    body: str = s.Field(min_length=1, max_length=20000)


@router.patch("/emails/{email_id}")
def edit_draft(email_id: str, data: EditDraft, user=Depends(current_user), db=Depends(get_db)):
    row = owned(db, m.EmailMessage, email_id, user.id)
    db.refresh(row, with_for_update=True)
    if row.status != "DRAFT":
        raise HTTPException(409, "Only unscheduled drafts can be edited")
    row.subject, row.body = data.subject, data.body
    db.commit()
    return public(row)


@router.post("/emails/{email_id}/send", status_code=202)
def send_email(email_id: str, data: s.SendEmail, user=Depends(current_user), db=Depends(get_db)):
    row = owned(db, m.EmailMessage, email_id, user.id)
    db.refresh(row, with_for_update=True)
    if row.status not in {"DRAFT", "FAILED"}:
        raise HTTPException(409, "This email is already queued, sent, or requires delivery verification")
    contact = db.get(m.Contact, row.contact_id) if row.contact_id else None
    if not contact or not contact.consent:
        raise HTTPException(422, "Confirm the contact's business email is authorized for outreach")
    connection = db.scalar(
        select(m.Connection).where(m.Connection.user_id == user.id, m.Connection.provider == row.provider)
    )
    if not connection or connection.status != "CONNECTED" or (row.provider == "smtp" and not settings().smtp_host):
        raise HTTPException(422, "Configure and test this email provider connection before sending")
    when = data.scheduled_at
    if when:
        if when.tzinfo is None:
            raise HTTPException(422, "Scheduled time must include a timezone")
        when = when.astimezone(timezone.utc).replace(tzinfo=None)
        if when <= m.utcnow():
            raise HTTPException(422, "Choose a future send time")
    row.authorized, row.scheduled_at = True, when
    row.status = "SCHEDULED" if when else "QUEUED"
    db.add(m.Task(user_id=user.id, kind="email", target_id=row.id, available_at=when or m.utcnow()))
    audit(db, user.id, "email.authorized", row.id)
    db.commit()
    return public(row)


@router.post("/emails/{email_id}/cancel")
def cancel_email(email_id: str, user=Depends(current_user), db=Depends(get_db)):
    from sqlalchemy import update

    row = owned(db, m.EmailMessage, email_id, user.id)
    db.refresh(row, with_for_update=True)
    if row.status not in {"DRAFT", "QUEUED", "SCHEDULED", "FAILED"}:
        raise HTTPException(409, "This message can no longer be cancelled")
    row.status, row.authorized = "CANCELLED", False
    db.execute(
        update(m.Task)
        .where(
            m.Task.kind == "email", m.Task.target_id == row.id, m.Task.status.in_(["PENDING", "DISPATCHED", "RETRY"])
        )
        .values(status="CANCELLED")
    )
    db.commit()
    return public(row)
