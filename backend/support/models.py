from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from backend.db import Base
from backend.models import Record


class SupportTicket(Record, Base):
    __tablename__ = "support_tickets"
    __table_args__ = (
        Index("ix_support_tenant_status", "organization_id", "status", "updated_at"),
        Index("ix_support_agency_status", "agency_id", "status", "updated_at"),
        Index("ix_support_requester_updated", "requester_id", "updated_at"),
        CheckConstraint(
            "status IN ('OPEN','IN_PROGRESS','WAITING_ON_REQUESTER','RESOLVED','CLOSED')", name="ck_support_status"
        ),
        CheckConstraint("priority IN ('LOW','NORMAL','HIGH')", name="ck_support_priority"),
        CheckConstraint(
            "category IN ('ACCOUNT','APPLICATION','EMPLOYMENT','TECHNICAL','OTHER')", name="ck_support_category"
        ),
        CheckConstraint("version >= 1", name="ck_support_version"),
        CheckConstraint("organization_id IS NULL OR agency_id IS NULL", name="ck_support_single_tenant"),
    )
    # A null organization is a personal candidate ticket, never an organization wildcard.
    organization_id: Mapped[str | None] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"))
    agency_id: Mapped[str | None] = mapped_column(ForeignKey("agencies.id", ondelete="CASCADE"))
    requester_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    assigned_to_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    subject: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(24), default="OTHER")
    priority: Mapped[str] = mapped_column(String(10), default="NORMAL")
    status: Mapped[str] = mapped_column(String(24), default="OPEN")
    version: Mapped[int] = mapped_column(Integer, default=1)
    sla_due_at: Mapped[datetime | None] = mapped_column(index=True)
    sla_breached_at: Mapped[datetime | None] = mapped_column()


class SupportSlaPolicy(Record, Base):
    __tablename__ = "support_sla_policies"
    __table_args__ = (
        UniqueConstraint("organization_id", "agency_id", "priority"),
        CheckConstraint("priority IN ('LOW','NORMAL','HIGH')", name="ck_support_sla_priority"),
        CheckConstraint("response_minutes >= 1 AND resolution_minutes >= response_minutes", name="ck_support_sla_minutes"),
        CheckConstraint("organization_id IS NULL OR agency_id IS NULL", name="ck_support_sla_single_tenant"),
    )
    organization_id: Mapped[str | None] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    agency_id: Mapped[str | None] = mapped_column(ForeignKey("agencies.id", ondelete="CASCADE"), index=True)
    priority: Mapped[str] = mapped_column(String(10))
    response_minutes: Mapped[int] = mapped_column(Integer)
    resolution_minutes: Mapped[int] = mapped_column(Integer)
    active: Mapped[bool] = mapped_column(default=True, index=True)


class SupportReply(Record, Base):
    __tablename__ = "support_replies"
    __table_args__ = (Index("ix_support_replies_ticket_created", "ticket_id", "created_at", "id"),)
    ticket_id: Mapped[str] = mapped_column(ForeignKey("support_tickets.id", ondelete="CASCADE"))
    author_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    author_kind: Mapped[str] = mapped_column(String(10))
    body: Mapped[str] = mapped_column(Text)


class SupportFeedback(Record, Base):
    __tablename__ = "support_feedback"
    __table_args__ = (
        UniqueConstraint("ticket_id"),
        CheckConstraint("rating BETWEEN 1 AND 5", name="ck_support_feedback_rating"),
        Index("ix_support_feedback_created", "created_at"),
    )
    ticket_id: Mapped[str] = mapped_column(ForeignKey("support_tickets.id", ondelete="CASCADE"), index=True)
    requester_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    rating: Mapped[int] = mapped_column(Integer)
    comment: Mapped[str] = mapped_column(String(1000), default="")


class KnowledgeArticle(Record, Base):
    __tablename__ = "support_knowledge_articles"
    __table_args__ = (
        UniqueConstraint("organization_id", "agency_id", "slug"),
        Index("ix_support_knowledge_tenant_status", "organization_id", "agency_id", "status", "updated_at"),
        CheckConstraint("status IN ('DRAFT','IN_REVIEW','PUBLISHED','ARCHIVED')", name="ck_support_knowledge_status"),
        CheckConstraint("visibility IN ('TENANT','PUBLIC')", name="ck_support_knowledge_visibility"),
        CheckConstraint("version >= 1", name="ck_support_knowledge_version"),
        CheckConstraint("organization_id IS NULL OR agency_id IS NULL", name="ck_support_knowledge_single_tenant"),
    )
    organization_id: Mapped[str | None] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    agency_id: Mapped[str | None] = mapped_column(ForeignKey("agencies.id", ondelete="CASCADE"), index=True)
    author_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    title: Mapped[str] = mapped_column(String(180))
    slug: Mapped[str] = mapped_column(String(180))
    category: Mapped[str] = mapped_column(String(60), default="GENERAL")
    status: Mapped[str] = mapped_column(String(20), default="DRAFT")
    visibility: Mapped[str] = mapped_column(String(10), default="TENANT")
    version: Mapped[int] = mapped_column(Integer, default=1)


class KnowledgeArticleVersion(Record, Base):
    __tablename__ = "support_knowledge_versions"
    __table_args__ = (
        UniqueConstraint("article_id", "version_number"),
        Index("ix_support_knowledge_versions_article", "article_id", "version_number"),
    )
    article_id: Mapped[str] = mapped_column(ForeignKey("support_knowledge_articles.id", ondelete="CASCADE"), index=True)
    author_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    version_number: Mapped[int] = mapped_column(Integer)
    summary: Mapped[str] = mapped_column(String(320), default="")
    body: Mapped[str] = mapped_column(Text)
    published_at: Mapped[datetime | None] = mapped_column()
