from typing import Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select

from backend import models as m
from backend import schemas as s
from backend.db import get_db
from backend.security import company_user, owned, public

router = APIRouter(prefix="/api/messages", tags=["Internal Messaging"])


@router.post("", status_code=201)
def send_message(
    data: s.InternalMessageCreate,
    user=Depends(company_user),
    db=Depends(get_db),
):
    recipient = db.get(m.User, data.recipient_id)
    if not recipient or not recipient.active:
        raise HTTPException(404, "Recipient not found")

    if data.related_job_id:
        owned(db, m.Job, data.related_job_id, user.id)
    if data.related_application_id:
        owned(db, m.Application, data.related_application_id, user.id)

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
    user=Depends(company_user),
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
    user=Depends(company_user),
    db=Depends(get_db),
):
    threads = db.execute(
        select(
            m.InternalMessage.thread_id,
            func.max(m.InternalMessage.created_at).label("last_message_at"),
            func.count(m.InternalMessage.id).label("message_count"),
            func.sum(
                (
                    m.InternalMessage.recipient_id
                    == user.id & m.InternalMessage.read.is_(False) & m.InternalMessage.archived_by_recipient.is_(False)
                ).cast(int)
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
    user=Depends(company_user),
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
    user=Depends(company_user),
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
    user=Depends(company_user),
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
    user=Depends(company_user),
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
    user=Depends(company_user),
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
