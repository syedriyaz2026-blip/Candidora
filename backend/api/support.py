"""M25 support: own tickets and a separately authorized administration queue."""

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select, update

from backend import models as m
from backend.db import get_db
from backend.security import audit, current_user, require_permission
from backend.support.access import can_manage, management_scope, requester_tenant, self_scope
from backend.support.models import (
    KnowledgeArticle,
    KnowledgeArticleVersion,
    SupportFeedback,
    SupportReply,
    SupportSlaPolicy,
    SupportTicket,
)
from backend.support.schemas import (
    TRANSITIONS,
    Assignment,
    FeedbackInput,
    KnowledgeArticleCreate,
    KnowledgeArticleVersionCreate,
    ReplyCreate,
    SlaPolicyInput,
    Status,
    TicketCreate,
    Transition,
)

router = APIRouter(prefix="/api/support", tags=["Support desk"])
admin = require_permission("support.manage")


def ticket_for(db, user, ticket_id, managing=False):
    scope = management_scope(db, user) if managing else self_scope(db, user)
    ticket = db.scalar(select(SupportTicket).where(SupportTicket.id == ticket_id, scope))
    if ticket is None:
        raise HTTPException(404, "Ticket not found")
    return ticket


def projection(db, ticket, managing=False):
    assignee = db.get(m.User, ticket.assigned_to_id) if ticket.assigned_to_id else None
    result = {
        key: getattr(ticket, key)
        for key in (
            "id",
            "subject",
            "description",
            "category",
            "priority",
            "status",
            "version",
            "created_at",
            "updated_at",
            "sla_due_at",
            "sla_breached_at",
        )
    }
    result["assigned_to_name"] = assignee.name if assignee else None
    result["sla_breached"] = bool(ticket.sla_due_at and ticket.sla_due_at < m.utcnow() and ticket.status not in {"RESOLVED", "CLOSED"})
    result["can_reply"] = ticket.status not in {"RESOLVED", "CLOSED"}
    if managing:
        requester = db.get(m.User, ticket.requester_id)
        organization = db.get(m.Organization, ticket.organization_id) if ticket.organization_id else None
        agency = db.get(m.Agency, ticket.agency_id) if ticket.agency_id else None
        result.update(
            requester_id=ticket.requester_id,
            requester_name=requester.name if requester else "Deleted user",
            organization_id=ticket.organization_id,
            organization_name=organization.name if organization else None,
            agency_id=ticket.agency_id,
            agency_name=agency.name if agency else None,
            assigned_to_id=ticket.assigned_to_id,
            allowed_transitions=TRANSITIONS[ticket.status],
        )
    return result


def listing(db, user, managing, status, page, page_size):
    scope = management_scope(db, user) if managing else self_scope(db, user)
    conditions = [scope]
    if status:
        conditions.append(SupportTicket.status == status)
    total = db.scalar(select(func.count()).select_from(SupportTicket).where(*conditions))
    rows = db.scalars(
        select(SupportTicket)
        .where(*conditions)
        .order_by(SupportTicket.updated_at.desc(), SupportTicket.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return {
        "items": [projection(db, row, managing) for row in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


def advance(db, ticket, expected_version, **changes):
    # Compare-and-swap works on SQLite and MySQL; prevents lost updates and duplicate stale replies.
    result = db.execute(
        update(SupportTicket)
        .where(
            SupportTicket.id == ticket.id,
            SupportTicket.version == expected_version,
        )
        .values(version=SupportTicket.version + 1, updated_at=m.utcnow(), **changes)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(409, "Ticket changed. Refresh the ticket before trying again.")
    db.refresh(ticket)


def record(db, user, ticket, action, **detail):
    audit(
        db,
        user.id,
        "support." + action,
        ticket.id,
        organization_id=ticket.organization_id,
        agency_id=ticket.agency_id,
        ticket_version=ticket.version,
        **detail,
    )


def replies(db, ticket, page, page_size):
    query = select(SupportReply).where(SupportReply.ticket_id == ticket.id)
    total = db.scalar(select(func.count()).select_from(SupportReply).where(SupportReply.ticket_id == ticket.id))
    rows = db.scalars(
        query.order_by(SupportReply.created_at, SupportReply.id).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return {
        "items": [
            {"id": row.id, "body": row.body, "author_kind": row.author_kind, "created_at": row.created_at}
            for row in rows
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


def reply(db, user, ticket, data, managing):
    if ticket.status in {"RESOLVED", "CLOSED"}:
        raise HTTPException(409, "This ticket must be reopened by support before replying")
    old_status = ticket.status
    status = "IN_PROGRESS" if not managing and old_status == "WAITING_ON_REQUESTER" else old_status
    advance(db, ticket, data.expected_version, status=status)
    row = SupportReply(
        ticket_id=ticket.id, author_id=user.id, author_kind="SUPPORT" if managing else "REQUESTER", body=data.body
    )
    db.add(row)
    db.flush()
    record(
        db,
        user,
        ticket,
        "replied",
        reply_id=row.id,
        previous_value={"status": old_status},
        new_value={"status": status},
    )
    db.commit()
    return projection(db, ticket, managing)


@router.get("/tickets")
def own_tickets(
    status: Status | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user=Depends(current_user),
    db=Depends(get_db),
):
    return listing(db, user, False, status, page, page_size)


@router.post("/tickets", status_code=201)
def create_ticket(data: TicketCreate, user=Depends(current_user), db=Depends(get_db)):
    tenant = requester_tenant(db, user)
    policy = db.scalar(select(SupportSlaPolicy).where(
        SupportSlaPolicy.priority == data.priority, SupportSlaPolicy.active.is_(True),
        SupportSlaPolicy.organization_id == tenant["organization_id"], SupportSlaPolicy.agency_id == tenant["agency_id"],
    ))
    due = m.utcnow() + timedelta(minutes=policy.resolution_minutes if policy else 72 * 60)
    ticket = SupportTicket(requester_id=user.id, **tenant, sla_due_at=due, **data.model_dump())
    db.add(ticket)
    db.flush()
    record(db, user, ticket, "created", new_value={"status": ticket.status})
    db.commit()
    return projection(db, ticket)


@router.get("/admin/sla")
def list_sla(user=Depends(admin), db=Depends(get_db)):
    tenant = requester_tenant(db, user)
    rows = db.scalars(select(SupportSlaPolicy).where(
        SupportSlaPolicy.organization_id == tenant["organization_id"], SupportSlaPolicy.agency_id == tenant["agency_id"],
    )).all()
    return [{"id": row.id, "priority": row.priority, "response_minutes": row.response_minutes, "resolution_minutes": row.resolution_minutes, "active": row.active} for row in rows]


@router.post("/admin/sla", status_code=201)
def upsert_sla(data: SlaPolicyInput, user=Depends(admin), db=Depends(get_db)):
    tenant = requester_tenant(db, user)
    if data.resolution_minutes < data.response_minutes:
        raise HTTPException(422, "Resolution SLA must be at least the response SLA")
    row = db.scalar(select(SupportSlaPolicy).where(
        SupportSlaPolicy.priority == data.priority,
        SupportSlaPolicy.organization_id == tenant["organization_id"], SupportSlaPolicy.agency_id == tenant["agency_id"],
    ))
    if row is None:
        row = SupportSlaPolicy(**tenant, **data.model_dump())
        db.add(row)
    else:
        for key, value in data.model_dump().items():
            setattr(row, key, value)
    audit(db, user.id, "support.sla_policy_saved", row.id, **tenant, priority=row.priority)
    db.commit()
    return {"id": row.id, "priority": row.priority, "response_minutes": row.response_minutes, "resolution_minutes": row.resolution_minutes, "active": row.active}


@router.get("/tickets/{ticket_id}")
def own_detail(ticket_id: str, user=Depends(current_user), db=Depends(get_db)):
    return projection(db, ticket_for(db, user, ticket_id))


@router.post("/tickets/{ticket_id}/feedback", status_code=201)
def submit_feedback(ticket_id: str, data: FeedbackInput, user=Depends(current_user), db=Depends(get_db)):
    ticket = ticket_for(db, user, ticket_id)
    if ticket.status not in {"RESOLVED", "CLOSED"}:
        raise HTTPException(409, "Feedback is available after support resolves the ticket")
    if db.scalar(select(SupportFeedback).where(SupportFeedback.ticket_id == ticket.id)):
        raise HTTPException(409, "Feedback has already been submitted for this ticket")
    row = SupportFeedback(ticket_id=ticket.id, requester_id=user.id, **data.model_dump())
    db.add(row)
    audit(db, user.id, "support.feedback_submitted", ticket.id, rating=row.rating)
    db.commit()
    return {"id": row.id, "ticket_id": row.ticket_id, "rating": row.rating, "comment": row.comment}


@router.get("/admin/feedback/summary")
def feedback_summary(user=Depends(admin), db=Depends(get_db)):
    scope = management_scope(db, user)
    total = db.scalar(select(func.count()).select_from(SupportFeedback).join(SupportTicket, SupportTicket.id == SupportFeedback.ticket_id).where(scope)) or 0
    average = db.scalar(select(func.avg(SupportFeedback.rating)).join(SupportTicket, SupportTicket.id == SupportFeedback.ticket_id).where(scope))
    return {"total": total, "average_rating": round(float(average), 2) if average is not None else None}


@router.get("/tickets/{ticket_id}/replies")
def own_replies(
    ticket_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    user=Depends(current_user),
    db=Depends(get_db),
):
    return replies(db, ticket_for(db, user, ticket_id), page, page_size)


@router.post("/tickets/{ticket_id}/replies", status_code=201)
def own_reply(ticket_id: str, data: ReplyCreate, user=Depends(current_user), db=Depends(get_db)):
    return reply(db, user, ticket_for(db, user, ticket_id), data, False)


@router.get("/admin/tickets")
def admin_tickets(
    status: Status | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user=Depends(admin),
    db=Depends(get_db),
):
    return listing(db, user, True, status, page, page_size)


@router.get("/admin/tickets/{ticket_id}")
def admin_detail(ticket_id: str, user=Depends(admin), db=Depends(get_db)):
    return projection(db, ticket_for(db, user, ticket_id, True), True)


@router.get("/admin/tickets/{ticket_id}/replies")
def admin_replies(
    ticket_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    user=Depends(admin),
    db=Depends(get_db),
):
    return replies(db, ticket_for(db, user, ticket_id, True), page, page_size)


@router.post("/admin/tickets/{ticket_id}/replies", status_code=201)
def admin_reply(ticket_id: str, data: ReplyCreate, user=Depends(admin), db=Depends(get_db)):
    return reply(db, user, ticket_for(db, user, ticket_id, True), data, True)


@router.get("/admin/tickets/{ticket_id}/assignees")
def assignees(ticket_id: str, user=Depends(admin), db=Depends(get_db)):
    ticket = ticket_for(db, user, ticket_id, True)
    candidates = db.scalars(
        select(m.User)
        .where(
            m.User.active.is_(True),
            m.User.id.in_(
                select(m.UserRole.user_id)
                .join(m.RolePermission, m.RolePermission.role_id == m.UserRole.role_id)
                .join(m.Permission, m.Permission.id == m.RolePermission.permission_id)
                .where(m.Permission.name == "support.manage")
            ),
        )
        .order_by(m.User.name, m.User.id)
    ).all()
    return [{"id": person.id, "name": person.name} for person in candidates if can_manage(db, person, ticket)]


@router.post("/admin/tickets/{ticket_id}/assignment")
def assign(ticket_id: str, data: Assignment, user=Depends(admin), db=Depends(get_db)):
    ticket = ticket_for(db, user, ticket_id, True)
    if ticket.status == "CLOSED":
        raise HTTPException(409, "Reopen this ticket before changing assignment")
    if data.assigned_to_id is not None:
        target = db.get(m.User, data.assigned_to_id)
        if not target or not can_manage(db, target, ticket):
            raise HTTPException(422, "Assignee must be an active support operator authorized for this ticket")
    previous = ticket.assigned_to_id
    if previous == data.assigned_to_id:
        raise HTTPException(409, "Ticket already has this assignment")
    advance(db, ticket, data.expected_version, assigned_to_id=data.assigned_to_id)
    record(
        db,
        user,
        ticket,
        "assigned",
        previous_value={"assigned_to_id": previous},
        new_value={"assigned_to_id": ticket.assigned_to_id},
    )
    db.commit()
    return projection(db, ticket, True)


@router.post("/admin/tickets/{ticket_id}/status")
def transition(ticket_id: str, data: Transition, user=Depends(admin), db=Depends(get_db)):
    ticket = ticket_for(db, user, ticket_id, True)
    previous = ticket.status
    if data.status not in TRANSITIONS[previous]:
        raise HTTPException(409, "Invalid ticket status transition")
    advance(db, ticket, data.expected_version, status=data.status)
    record(
        db,
        user,
        ticket,
        "status_changed",
        reason=data.reason,
        previous_value={"status": previous},
        new_value={"status": ticket.status},
    )
    db.commit()
    return projection(db, ticket, True)


@router.get("/admin/tickets/{ticket_id}/history")
def history(
    ticket_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    user=Depends(admin),
    db=Depends(get_db),
):
    ticket = ticket_for(db, user, ticket_id, True)
    conditions = (
        m.Audit.target_id == ticket.id,
        m.Audit.action.in_(["support.created", "support.replied", "support.assigned", "support.status_changed"]),
    )
    total = db.scalar(select(func.count()).select_from(m.Audit).where(*conditions))
    rows = db.scalars(
        select(m.Audit)
        .where(*conditions)
        .order_by(m.Audit.created_at.desc(), m.Audit.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    # Deliberate projection: no global chain links, IP addresses, or reply/description bodies.
    return {
        "items": [
            {
                "id": row.id,
                "action": row.action,
                "actor_id": row.user_id,
                "created_at": row.created_at,
                "reason": row.reason,
                "previous_value": row.previous_value,
                "new_value": row.new_value,
            }
            for row in rows
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


def article_scope(db, user, published_only=True):
    tenant = requester_tenant(db, user)
    tenant_match = or_(
        KnowledgeArticle.organization_id == tenant["organization_id"] if tenant["organization_id"] else False,
        KnowledgeArticle.agency_id == tenant["agency_id"] if tenant["agency_id"] else False,
        KnowledgeArticle.visibility == "PUBLIC",
    )
    clauses = [tenant_match]
    if published_only:
        clauses.append(KnowledgeArticle.status == "PUBLISHED")
    return clauses


def article_projection(db, article):
    version = db.scalar(select(KnowledgeArticleVersion).where(
        KnowledgeArticleVersion.article_id == article.id,
        KnowledgeArticleVersion.version_number == article.version,
    ))
    return {
        "id": article.id, "title": article.title, "slug": article.slug, "category": article.category,
        "status": article.status, "visibility": article.visibility, "version": article.version,
        "summary": version.summary if version else "", "body": version.body if version else "",
        "created_at": article.created_at, "updated_at": article.updated_at,
    }


@router.get("/knowledge")
def knowledge_search(
    q: str = Query("", max_length=120),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user=Depends(current_user), db=Depends(get_db),
):
    conditions = article_scope(db, user)
    if q.strip():
        term = f"%{q.strip()}%"
        conditions.append(or_(KnowledgeArticle.title.ilike(term), KnowledgeArticle.slug.ilike(term), KnowledgeArticle.category.ilike(term)))
    total = db.scalar(select(func.count()).select_from(KnowledgeArticle).where(*conditions))
    rows = db.scalars(select(KnowledgeArticle).where(*conditions).order_by(KnowledgeArticle.updated_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return {"items": [article_projection(db, row) for row in rows], "total": total, "page": page, "page_size": page_size}


@router.post("/admin/knowledge", status_code=201)
def create_knowledge(data: KnowledgeArticleCreate, user=Depends(admin), db=Depends(get_db)):
    tenant = requester_tenant(db, user)
    article = KnowledgeArticle(author_id=user.id, **tenant, title=data.title, slug=data.slug, category=data.category, visibility=data.visibility)
    db.add(article)
    db.flush()
    db.add(KnowledgeArticleVersion(article_id=article.id, author_id=user.id, version_number=1, summary=data.summary, body=data.body))
    audit(db, user.id, "support.knowledge_created", article.id, organization_id=article.organization_id, agency_id=article.agency_id)
    db.commit()
    return article_projection(db, article)


@router.post("/admin/knowledge/{article_id}/versions", status_code=201)
def add_knowledge_version(article_id: str, data: KnowledgeArticleVersionCreate, user=Depends(admin), db=Depends(get_db)):
    article = db.scalar(select(KnowledgeArticle).where(KnowledgeArticle.id == article_id, *article_scope(db, user, False)))
    if article is None:
        raise HTTPException(404, "Knowledge article not found")
    article.version += 1
    article.status = "DRAFT"
    db.add(KnowledgeArticleVersion(article_id=article.id, author_id=user.id, version_number=article.version, summary=data.summary, body=data.body))
    audit(db, user.id, "support.knowledge_versioned", article.id, version=article.version)
    db.commit()
    return article_projection(db, article)


@router.post("/admin/knowledge/{article_id}/publish")
def publish_knowledge(article_id: str, user=Depends(admin), db=Depends(get_db)):
    article = db.scalar(select(KnowledgeArticle).where(KnowledgeArticle.id == article_id, *article_scope(db, user, False)))
    if article is None:
        raise HTTPException(404, "Knowledge article not found")
    article.status = "PUBLISHED"
    audit(db, user.id, "support.knowledge_published", article.id, version=article.version)
    db.commit()
    return article_projection(db, article)
