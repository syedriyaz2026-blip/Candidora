from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, String, Text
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


class SupportReply(Record, Base):
    __tablename__ = "support_replies"
    __table_args__ = (Index("ix_support_replies_ticket_created", "ticket_id", "created_at", "id"),)
    ticket_id: Mapped[str] = mapped_column(ForeignKey("support_tickets.id", ondelete="CASCADE"))
    author_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    author_kind: Mapped[str] = mapped_column(String(10))
    body: Mapped[str] = mapped_column(Text)
