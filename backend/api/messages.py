from datetime import timezone
from typing import Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import Integer, func, or_, select

from backend import models as m
from backend import schemas as s
from backend.db import get_db
from backend.security import audit, current_user, public, user_has_role

router = APIRouter(prefix="/api/messages", tags=["Internal Messaging"])


def _messageable_ids(db, user):
    """Return users connected through an application, tenant, agency, or thread."""
    ids = {user.id}
    ids.update(db.scalars(select(m.InternalMessage.sender_id).where(m.InternalMessage.recipient_id == user.id)).all())
    ids.update(db.scalars(select(m.InternalMessage.recipient_id).where(m.InternalMessage.sender_id == user.id)).all())

    agency_ids = set(
        db.scalars(
            select(m.AgencyMember.agency_id).where(
                m.AgencyMember.user_id == user.id,
                m.AgencyMember.active.is_(True),
                m.AgencyMember.agency_id.is_not(None),
            )
        ).all()
    )
    job_ids = set()
    if user.account_type == "candidate" or user_has_role(db, user.id, "candidate"):
        job_ids.update(db.scalars(select(m.Application.job_id).where(m.Application.user_id == user.id)).all())
    if user.organization_id:
        job_ids.update(db.scalars(select(m.Job.id).where(m.Job.organization_id == user.organization_id)).all())
    if agency_ids:
        job_ids.update(db.scalars(select(m.Job.id).where(m.Job.agency_id.in_(agency_ids))).all())

    if job_ids:
        ids.update(db.scalars(select(m.Job.user_id).where(m.Job.id.in_(job_ids))).all())
        app_query = select(m.Application.user_id).where(m.Application.job_id.in_(job_ids))
        ids.update(db.scalars(app_query).all())
        org_ids = set(
            db.scalars(
                select(m.Job.organization_id).where(m.Job.id.in_(job_ids), m.Job.organization_id.is_not(None))
            ).all()
        )
        if org_ids:
            ids.update(
                db.scalars(select(m.User.id).where(m.User.organization_id.in_(org_ids), m.User.active.is_(True))).all()
            )
        linked_agencies = (
            set(db.scalars(select(m.Job.agency_id).where(m.Job.id.in_(job_ids), m.Job.agency_id.is_not(None))).all())
            | agency_ids
        )
        if linked_agencies:
            ids.update(
                db.scalars(
                    select(m.AgencyMember.user_id).where(
                        m.AgencyMember.agency_id.in_(linked_agencies), m.AgencyMember.active.is_(True)
                    )
                ).all()
            )

    # Company and agency colleagues are always valid local collaborators.
    if user.organization_id:
        ids.update(
            db.scalars(
                select(m.User.id).where(m.User.organization_id == user.organization_id, m.User.active.is_(True))
            ).all()
        )
    if agency_ids:
        ids.update(
            db.scalars(
                select(m.AgencyMember.user_id).where(
                    m.AgencyMember.agency_id.in_(agency_ids), m.AgencyMember.active.is_(True)
                )
            ).all()
        )
    return ids


@router.get("/participants")
def list_participants(user=Depends(current_user), db=Depends(get_db)):
    ids = _messageable_ids(db, user) - {user.id}
    users = db.scalars(select(m.User).where(m.User.id.in_(ids), m.User.active.is_(True)).order_by(m.User.name)).all()
    return [public(item) for item in users]


def _relationship_control(db, user_id: str, other_user_id: str):
    return db.scalar(
        select(m.MessageRelationshipControl).where(
            m.MessageRelationshipControl.user_id == user_id,
            m.MessageRelationshipControl.other_user_id == other_user_id,
        )
    )


def _context_participants(db, context_type, context_id):
    """Return the people entitled to a bounded recruiting conversation."""
    participants = set()
    if context_type == "JOB":
        job = db.get(m.Job, context_id)
        if not job:
            raise HTTPException(404, "Job context not found")
        if job.user_id:
            participants.add(job.user_id)
        if job.organization_id:
            participants.update(
                db.scalars(
                    select(m.User.id).where(m.User.organization_id == job.organization_id, m.User.active.is_(True))
                ).all()
            )
        if job.agency_id:
            participants.update(
                db.scalars(
                    select(m.AgencyMember.user_id).where(
                        m.AgencyMember.agency_id == job.agency_id, m.AgencyMember.active.is_(True)
                    )
                ).all()
            )
        participants.update(db.scalars(select(m.Application.user_id).where(m.Application.job_id == job.id)).all())
    elif context_type == "APPLICATION":
        application = db.get(m.Application, context_id)
        if not application:
            raise HTTPException(404, "Application context not found")
        participants.update({application.user_id})
        job = db.get(m.Job, application.job_id)
        if job:
            if job.user_id:
                participants.add(job.user_id)
            if job.organization_id:
                participants.update(
                    db.scalars(
                        select(m.User.id).where(m.User.organization_id == job.organization_id, m.User.active.is_(True))
                    ).all()
                )
            submission = db.scalar(
                select(m.AgencyCandidateSubmission).where(m.AgencyCandidateSubmission.application_id == application.id)
            )
            if submission:
                participants.add(submission.recruiter_user_id)
                participants.update(
                    db.scalars(
                        select(m.AgencyMember.user_id).where(
                            m.AgencyMember.agency_id == submission.agency_id, m.AgencyMember.active.is_(True)
                        )
                    ).all()
                )
    elif context_type == "PLACEMENT":
        placement = db.get(m.AgencyPlacement, context_id)
        if not placement:
            raise HTTPException(404, "Placement context not found")
        participants.add(placement.candidate_user_id)
        participants.update(
            db.scalars(
                select(m.User.id).where(
                    m.User.organization_id == placement.company_organization_id, m.User.active.is_(True)
                )
            ).all()
        )
        participants.update(
            db.scalars(
                select(m.AgencyMember.user_id).where(
                    m.AgencyMember.agency_id == placement.agency_id, m.AgencyMember.active.is_(True)
                )
            ).all()
        )
    elif context_type == "CONTRACT":
        contract = db.get(m.ClientContract, context_id)
        if not contract:
            raise HTTPException(404, "Contract context not found")
        participants.update(
            db.scalars(
                select(m.User.id).where(
                    m.User.organization_id == contract.client_organization_id, m.User.active.is_(True)
                )
            ).all()
        )
        participants.update(
            db.scalars(
                select(m.AgencyMember.user_id).where(
                    m.AgencyMember.agency_id == contract.agency_id, m.AgencyMember.active.is_(True)
                )
            ).all()
        )
    elif context_type == "CANDIDATE":
        candidate = db.get(m.User, context_id)
        if not candidate or candidate.account_type != "candidate":
            raise HTTPException(404, "Candidate context not found")
        participants.add(candidate.id)
        participants.update(
            db.scalars(
                select(m.AgencyMember.user_id)
                .join(m.AgencyCandidate, m.AgencyCandidate.agency_id == m.AgencyMember.agency_id)
                .where(m.AgencyCandidate.candidate_user_id == candidate.id, m.AgencyMember.active.is_(True))
            ).all()
        )
        participants.update(
            db.scalars(
                select(m.User.id)
                .join(m.Application, m.Application.user_id == candidate.id)
                .join(m.Job, m.Job.id == m.Application.job_id)
                .where(m.User.organization_id == m.Job.organization_id, m.User.active.is_(True))
            ).all()
        )
    elif context_type != "WORKSPACE":
        raise HTTPException(422, "Unsupported message context")
    return participants


@router.get("/controls")
def list_message_controls(user=Depends(current_user), db=Depends(get_db)):
    rows = db.scalars(
        select(m.MessageRelationshipControl)
        .where(m.MessageRelationshipControl.user_id == user.id)
        .order_by(m.MessageRelationshipControl.updated_at.desc())
    ).all()
    return {
        "items": [
            {
                "other_user_id": row.other_user_id,
                "muted": row.muted,
                "blocked": row.blocked,
                "reported": row.reported,
                "report_reason": row.report_reason,
                "updated_at": row.updated_at,
            }
            for row in rows
        ]
    }


@router.put("/controls/{other_user_id}")
def update_message_control(
    other_user_id: str,
    data: s.MessagingControlInput,
    user=Depends(current_user),
    db=Depends(get_db),
):
    if other_user_id == user.id or not db.scalar(
        select(m.User.id).where(m.User.id == other_user_id, m.User.active.is_(True))
    ):
        raise HTTPException(404, "Participant not found")
    if other_user_id not in _messageable_ids(db, user):
        raise HTTPException(403, "This participant is outside your workspace")
    row = _relationship_control(db, user.id, other_user_id)
    if not row:
        row = m.MessageRelationshipControl(user_id=user.id, other_user_id=other_user_id)
        db.add(row)
    row.muted = data.muted
    row.blocked = data.blocked
    row.reported = data.reported
    row.report_reason = data.report_reason if data.reported else ""
    row.reported_at = m.utcnow() if data.reported else None
    audit(
        db,
        user.id,
        "messages.relationship_control.updated",
        row.id,
        other_user_id=other_user_id,
        muted=row.muted,
        blocked=row.blocked,
        reported=row.reported,
    )
    db.commit()
    return {
        "other_user_id": other_user_id,
        "muted": row.muted,
        "blocked": row.blocked,
        "reported": row.reported,
        "report_reason": row.report_reason,
    }


@router.post("", status_code=201)
def send_message(
    data: s.InternalMessageCreate,
    user=Depends(current_user),
    db=Depends(get_db),
):
    recipient = db.get(m.User, data.recipient_id)
    if not recipient or not recipient.active:
        raise HTTPException(404, "Recipient not found")
    if data.recipient_id not in _messageable_ids(db, user):
        raise HTTPException(403, "This recipient is not part of your hiring or employment workspace")
    if data.context_type != "WORKSPACE" and not data.context_id:
        raise HTTPException(422, "A context id is required for bounded messages")
    context_participants = (
        _context_participants(db, data.context_type, data.context_id) if data.context_id else {user.id, recipient.id}
    )
    if user.id not in context_participants or recipient.id not in context_participants:
        raise HTTPException(403, "Both participants must belong to the selected message context")
    outbound = _relationship_control(db, user.id, data.recipient_id)
    inbound = _relationship_control(db, data.recipient_id, user.id)
    if (outbound and outbound.blocked) or (inbound and inbound.blocked):
        raise HTTPException(403, "Messaging is blocked for this participant")

    if data.related_job_id:
        job = db.get(m.Job, data.related_job_id)
        if not job or (job.user_id != user.id and job.organization_id != user.organization_id):
            raise HTTPException(403, "Job is outside your workspace")
    if data.related_application_id:
        application = db.get(m.Application, data.related_application_id)
        if not application:
            raise HTTPException(404, "Application not found")
        job = db.get(m.Job, application.job_id)
        if application.user_id != user.id and (not job or job.organization_id != user.organization_id):
            raise HTTPException(403, "Application is outside your workspace")

    for attachment in data.attachments:
        if not isinstance(attachment, dict) or not attachment.get("name") or not attachment.get("mime_type"):
            raise HTTPException(422, "Attachments require a name and MIME type")
        if int(attachment.get("size", 0) or 0) < 0 or int(attachment.get("size", 0) or 0) > 25 * 1024 * 1024:
            raise HTTPException(422, "Attachments must be 25 MB or smaller")
        if attachment.get("storage_key"):
            raise HTTPException(422, "Attachments must use an approved upload reference")
    retention_until = (
        data.retention_until.astimezone(timezone.utc).replace(tzinfo=None) if data.retention_until else None
    )

    thread_id = data.thread_id
    if thread_id:
        participants = db.execute(
            select(m.InternalMessage.sender_id, m.InternalMessage.recipient_id).where(
                m.InternalMessage.thread_id == thread_id
            )
        ).all()
        if not participants:
            raise HTTPException(404, "Thread not found")
        allowed_participants = {user.id, data.recipient_id}
        if any({sender_id, recipient_id} != allowed_participants for sender_id, recipient_id in participants):
            raise HTTPException(403, "Thread participants cannot be changed")
    else:
        thread_id = str(uuid4())

    message = m.InternalMessage(
        sender_id=user.id,
        recipient_id=data.recipient_id,
        thread_id=thread_id,
        subject=data.subject,
        body=data.body,
        related_job_id=data.related_job_id,
        related_application_id=data.related_application_id,
        context_type=data.context_type,
        context_id=data.context_id,
        attachments=data.attachments,
        retention_until=retention_until,
    )
    db.add(message)
    db.flush()

    # Create notification for recipient
    from backend.services import notify

    notify(
        db,
        data.recipient_id,
        f"New message: {data.subject}",
        f"You have a new message from {user.name}",
        f"/messages/{thread_id}",
        "message",
    )

    db.commit()
    return public(message)


@router.get("")
def list_messages(
    thread_id: Optional[str] = None,
    unread_only: bool = False,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user=Depends(current_user),
    db=Depends(get_db),
):
    query = select(m.InternalMessage).where(
        or_(
            m.InternalMessage.sender_id == user.id,
            m.InternalMessage.recipient_id == user.id,
        )
    )

    if thread_id:
        query = query.where(m.InternalMessage.thread_id == thread_id)

    if unread_only:
        query = query.where(
            m.InternalMessage.recipient_id == user.id,
            m.InternalMessage.read.is_(False),
            m.InternalMessage.archived_by_recipient.is_(False),
        )
    else:
        query = query.where(
            or_(
                m.InternalMessage.sender_id == user.id,
                m.InternalMessage.recipient_id == user.id,
            )
        )
        # Filter out archived messages
        query = query.where(
            or_(
                m.InternalMessage.sender_id != user.id,
                m.InternalMessage.archived_by_sender.is_(False),
            )
        ).where(
            or_(
                m.InternalMessage.recipient_id != user.id,
                m.InternalMessage.archived_by_recipient.is_(False),
            )
        )

    total = db.scalar(select(func.count()).select_from(query.subquery()))
    messages = db.scalars(
        query.order_by(m.InternalMessage.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()

    return {
        "items": [public(m) for m in messages],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/threads")
def list_threads(
    user=Depends(current_user),
    db=Depends(get_db),
):
    threads = db.execute(
        select(
            m.InternalMessage.thread_id,
            func.max(m.InternalMessage.created_at).label("last_message_at"),
            func.count(m.InternalMessage.id).label("message_count"),
            func.sum(
                (
                    (m.InternalMessage.recipient_id == user.id)
                    & (m.InternalMessage.read.is_(False))
                    & (m.InternalMessage.archived_by_recipient.is_(False))
                ).cast(Integer)
            ).label("unread_count"),
        )
        .where(
            or_(
                m.InternalMessage.sender_id == user.id,
                m.InternalMessage.recipient_id == user.id,
            )
        )
        .group_by(m.InternalMessage.thread_id)
        .order_by(func.max(m.InternalMessage.created_at).desc())
    ).all()

    result = []
    for thread in threads:
        latest = db.scalar(
            select(m.InternalMessage)
            .where(
                m.InternalMessage.thread_id == thread.thread_id,
                or_(m.InternalMessage.sender_id == user.id, m.InternalMessage.recipient_id == user.id),
            )
            .order_by(m.InternalMessage.created_at.desc())
        )
        other_user_id = latest.sender_id if latest.recipient_id == user.id else latest.recipient_id
        other_user = db.get(m.User, other_user_id)

        result.append(
            {
                "thread_id": thread.thread_id,
                "last_message_at": thread.last_message_at,
                "message_count": thread.message_count,
                "unread_count": thread.unread_count or 0,
                "other_user": public(other_user) if other_user else None,
                "subject": latest.subject if latest else "",
                "preview": latest.body[:100] if latest else "",
            }
        )

    return result


@router.get("/unread-count")
def get_unread_count(
    user=Depends(current_user),
    db=Depends(get_db),
):
    count = db.scalar(
        select(func.count(m.InternalMessage.id)).where(
            m.InternalMessage.recipient_id == user.id,
            m.InternalMessage.read.is_(False),
            m.InternalMessage.archived_by_recipient.is_(False),
        )
    )
    return {"unread_count": count or 0}


@router.post("/{message_id}/read")
def mark_as_read(
    message_id: str,
    user=Depends(current_user),
    db=Depends(get_db),
):
    message = db.get(m.InternalMessage, message_id)
    if not message:
        raise HTTPException(404, "Message not found")
    if message.recipient_id != user.id:
        raise HTTPException(403, "Not authorized")
    message.read = True
    db.commit()
    return {"ok": True}


@router.post("/threads/{thread_id}/read")
def mark_thread_as_read(
    thread_id: str,
    user=Depends(current_user),
    db=Depends(get_db),
):
    messages = db.scalars(
        select(m.InternalMessage).where(
            m.InternalMessage.thread_id == thread_id,
            m.InternalMessage.recipient_id == user.id,
            m.InternalMessage.read.is_(False),
        )
    ).all()
    for msg in messages:
        msg.read = True
    db.commit()
    return {"ok": True, "marked": len(messages)}


@router.post("/{message_id}/archive")
def archive_message(
    message_id: str,
    user=Depends(current_user),
    db=Depends(get_db),
):
    message = db.get(m.InternalMessage, message_id)
    if not message:
        raise HTTPException(404, "Message not found")
    if message.sender_id == user.id:
        message.archived_by_sender = True
    if message.recipient_id == user.id:
        message.archived_by_recipient = True
    if message.sender_id != user.id and message.recipient_id != user.id:
        raise HTTPException(404, "Message not found")
    db.commit()
    return {"ok": True}


@router.post("/threads/{thread_id}/archive")
def archive_thread(
    thread_id: str,
    user=Depends(current_user),
    db=Depends(get_db),
):
    messages = db.scalars(
        select(m.InternalMessage).where(
            m.InternalMessage.thread_id == thread_id,
            or_(
                m.InternalMessage.sender_id == user.id,
                m.InternalMessage.recipient_id == user.id,
            ),
        )
    ).all()
    for msg in messages:
        if msg.sender_id == user.id:
            msg.archived_by_sender = True
        if msg.recipient_id == user.id:
            msg.archived_by_recipient = True
    db.commit()
    return {"ok": True, "archived": len(messages)}
