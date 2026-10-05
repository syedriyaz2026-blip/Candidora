from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.mysql import DATETIME as MySQLDateTime
from sqlalchemy.orm import Mapped, mapped_column

from backend.db import Base

Timestamp = DateTime().with_variant(MySQLDateTime(fsp=6), "mysql")


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Record:
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    created_at: Mapped[datetime] = mapped_column(Timestamp, default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(Timestamp, default=utcnow, onupdate=utcnow)


class Owned(Record):
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)


class User(Record, Base):
    __tablename__ = "users"
    email: Mapped[str] = mapped_column(String(254), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(255))
    # candidate and agency are self-service account types. Super-admin remains
    # an internal capability represented by is_admin for backwards compatibility.
    account_type: Mapped[str] = mapped_column(String(20), default="candidate", server_default="candidate")
    agency_status: Mapped[str] = mapped_column(String(30), default="NOT_APPLICABLE", server_default="NOT_APPLICABLE", index=True)
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Agency(Record, Base):
    __tablename__ = "agencies"
    __table_args__ = (UniqueConstraint("owner_user_id"),)
    owner_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(30), default="PENDING", index=True)
    contact_email: Mapped[str] = mapped_column(String(254), default="")
    contact_phone: Mapped[str] = mapped_column(String(40), default="")
    website: Mapped[str] = mapped_column(String(500), default="")
    verification_info: Mapped[dict] = mapped_column(JSON, default=dict)


class AgencyMember(Record, Base):
    __tablename__ = "agency_members"
    __table_args__ = (UniqueConstraint("agency_id", "user_id"),)
    agency_id: Mapped[str] = mapped_column(ForeignKey("agencies.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(30), default="RECRUITER")
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Session(Owned, Base):
    __tablename__ = "sessions"
    csrf: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(Timestamp)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)


class AuthAttempt(Record, Base):
    __tablename__ = "auth_attempts"
    key: Mapped[str] = mapped_column(String(64), index=True)


class OAuthGrant(Owned, Base):
    __tablename__ = "oauth_grants"
    provider: Mapped[str] = mapped_column(String(30))
    session_id: Mapped[str] = mapped_column(ForeignKey("sessions.id", ondelete="CASCADE"))
    state_hash: Mapped[str] = mapped_column(String(64), unique=True)
    encrypted_verifier: Mapped[str] = mapped_column(Text)
    expires_at: Mapped[datetime] = mapped_column(Timestamp)


class Profile(Owned, Base):
    __tablename__ = "user_profiles"
    __table_args__ = (UniqueConstraint("user_id"),)
    data: Mapped[dict] = mapped_column(JSON, default=dict)


class Resume(Owned, Base):
    __tablename__ = "resumes"
    name: Mapped[str] = mapped_column(String(160))
    filename: Mapped[str] = mapped_column(String(255))
    storage_key: Mapped[str] = mapped_column(String(64))
    parsed: Mapped[dict] = mapped_column(JSON, default=dict)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    archived: Mapped[bool] = mapped_column(Boolean, default=False)


class ResumeVersion(Owned, Base):
    __tablename__ = "resume_versions"
    resume_id: Mapped[str] = mapped_column(ForeignKey("resumes.id", ondelete="CASCADE"))
    sha256: Mapped[str] = mapped_column(String(64))
    parser_version: Mapped[str] = mapped_column(String(30), default="structured-v1")
    status: Mapped[str] = mapped_column(String(30), default="COMPLETED")
    error: Mapped[str | None] = mapped_column(String(500))
    parsed: Mapped[dict] = mapped_column(JSON, default=dict)


class ResumeParseAttempt(Owned, Base):
    __tablename__ = "resume_parse_attempts"
    filename: Mapped[str] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(30), index=True)
    parser_version: Mapped[str] = mapped_column(String(30), default="structured-v2")
    error: Mapped[str | None] = mapped_column(String(500))


class Role(Owned, Base):
    __tablename__ = "job_roles"
    name: Mapped[str] = mapped_column(String(160))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    resume_id: Mapped[str | None] = mapped_column(ForeignKey("resumes.id", ondelete="SET NULL"))
    config: Mapped[dict] = mapped_column(JSON, default=dict)


class Source(Owned, Base):
    __tablename__ = "job_sources"
    name: Mapped[str] = mapped_column(String(100))
    adapter: Mapped[str] = mapped_column(String(40))
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(30), default="MANUAL")
    config: Mapped[dict] = mapped_column(JSON, default=dict)
    last_success: Mapped[datetime | None] = mapped_column(Timestamp)
    last_error: Mapped[str | None] = mapped_column(String(400))


class Connection(Owned, Base):
    __tablename__ = "source_connections"
    __table_args__ = (UniqueConstraint("user_id", "provider"),)
    provider: Mapped[str] = mapped_column(String(40))
    encrypted_secret: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(30), default="UNTESTED")
    tested_at: Mapped[datetime | None] = mapped_column(Timestamp)


class Company(Owned, Base):
    __tablename__ = "companies"
    __table_args__ = (UniqueConstraint("user_id", "normalized_name"),)
    name: Mapped[str] = mapped_column(String(160))
    normalized_name: Mapped[str] = mapped_column(String(160))
    industry: Mapped[str] = mapped_column(String(100), default="")
    location: Mapped[str] = mapped_column(String(160), default="")


class Job(Owned, Base):
    __tablename__ = "jobs"
    __table_args__ = (
        UniqueConstraint("user_id", "fingerprint"),
        Index("ix_jobs_user_created", "user_id", "created_at"),
    )
    company_id: Mapped[str] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(200))
    company: Mapped[str] = mapped_column(String(160))
    location: Mapped[str] = mapped_column(String(200), default="")
    description: Mapped[str] = mapped_column(Text)
    url: Mapped[str] = mapped_column(String(1000))
    fingerprint: Mapped[str] = mapped_column(String(64))
    skills: Mapped[list] = mapped_column(JSON, default=list)
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    posted_at: Mapped[datetime | None] = mapped_column(Timestamp)
    ignored: Mapped[bool] = mapped_column(Boolean, default=False)
    posting_type: Mapped[str] = mapped_column(String(20), default="DISCOVERY", server_default="DISCOVERY")
    approval_status: Mapped[str] = mapped_column(String(30), default="APPROVED", server_default="APPROVED", index=True)
    published_at: Mapped[datetime | None] = mapped_column(Timestamp)
    agency_id: Mapped[str | None] = mapped_column(ForeignKey("agencies.id", ondelete="SET NULL"), index=True)
    lifecycle_status: Mapped[str] = mapped_column(String(30), default="DISCOVERED", server_default="DISCOVERED", index=True)
    responsibilities: Mapped[str] = mapped_column(Text, default="")
    required_qualifications: Mapped[str] = mapped_column(Text, default="")
    mandatory_skills: Mapped[list] = mapped_column(JSON, default=list)
    preferred_skills: Mapped[list] = mapped_column(JSON, default=list)
    education: Mapped[str] = mapped_column(Text, default="")
    certifications: Mapped[list] = mapped_column(JSON, default=list)
    application_deadline: Mapped[datetime | None] = mapped_column(Timestamp)
    vacancies: Mapped[int | None] = mapped_column(Integer)
    recruiter_contact: Mapped[str] = mapped_column(String(254), default="")
    requirements: Mapped[dict] = mapped_column(JSON, default=dict)
    requirements_version: Mapped[int] = mapped_column(Integer, default=1)


class JobSource(Owned, Base):
    __tablename__ = "job_source_mappings"
    __table_args__ = (UniqueConstraint("source_id", "external_id"),)
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    source_id: Mapped[str] = mapped_column(ForeignKey("job_sources.id", ondelete="CASCADE"))
    external_id: Mapped[str] = mapped_column(String(200))
    url: Mapped[str] = mapped_column(String(1000))


class RecruitmentStage(Record, Base):
    __tablename__ = "recruitment_stages"
    __table_args__ = (UniqueConstraint("job_id", "position"), UniqueConstraint("job_id", "key"))
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    key: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(160))
    stage_type: Mapped[str] = mapped_column(String(30), default="CUSTOM")
    config: Mapped[dict] = mapped_column(JSON, default=dict)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)


class Match(Owned, Base):
    __tablename__ = "job_matches"
    __table_args__ = (
        UniqueConstraint("job_id", "role_id"),
        Index("ix_matches_user_role_score", "user_id", "role_id", "score"),
    )
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    role_id: Mapped[str] = mapped_column(ForeignKey("job_roles.id", ondelete="CASCADE"), index=True)
    score: Mapped[float] = mapped_column(Float)
    explanation: Mapped[dict] = mapped_column(JSON)
    resume_version_id: Mapped[str | None] = mapped_column(ForeignKey("resume_versions.id", ondelete="SET NULL"))
    job_version: Mapped[int] = mapped_column(Integer, default=1)
    engine_version: Mapped[str] = mapped_column(String(30), default="rules-v2")
    input_hash: Mapped[str] = mapped_column(String(64), default="")


class MatchingConfig(Owned, Base):
    __tablename__ = "matching_configurations"
    __table_args__ = (UniqueConstraint("user_id"),)
    weights: Mapped[dict] = mapped_column(JSON)


class Application(Owned, Base):
    __tablename__ = "applications"
    __table_args__ = (
        UniqueConstraint("user_id", "job_id"),
        Index("ix_applications_user_updated", "user_id", "updated_at"),
    )
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"))
    role_id: Mapped[str] = mapped_column(ForeignKey("job_roles.id", ondelete="CASCADE"))
    resume_id: Mapped[str | None] = mapped_column(ForeignKey("resumes.id", ondelete="SET NULL"))
    stage_id: Mapped[str | None] = mapped_column(ForeignKey("recruitment_stages.id", ondelete="SET NULL"), index=True)
    status: Mapped[str] = mapped_column(String(40), default="SHORTLISTED", index=True)
    prepared: Mapped[dict] = mapped_column(JSON, default=dict)
    evidence: Mapped[str | None] = mapped_column(Text)
    applied_at: Mapped[datetime | None] = mapped_column(Timestamp)


class ApplicationEvent(Owned, Base):
    __tablename__ = "application_events"
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(40))
    note: Mapped[str] = mapped_column(Text)


class ApplicationDecision(Record, Base):
    __tablename__ = "application_decisions"
    __table_args__ = (
        Index("ix_application_decisions_application_created", "application_id", "created_at"),
    )
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"))
    actor_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    from_status: Mapped[str] = mapped_column(String(40))
    to_status: Mapped[str] = mapped_column(String(40))
    reason: Mapped[str] = mapped_column(Text, default="")


class Offer(Record, Base):
    __tablename__ = "application_offers"
    __table_args__ = (UniqueConstraint("application_id"),)
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), index=True)
    agency_id: Mapped[str] = mapped_column(ForeignKey("agencies.id", ondelete="CASCADE"), index=True)
    created_by_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    title: Mapped[str] = mapped_column(String(160))
    salary: Mapped[float | None] = mapped_column(Float)
    currency: Mapped[str] = mapped_column(String(3), default="INR")
    start_date: Mapped[datetime | None] = mapped_column(Timestamp)
    expires_at: Mapped[datetime | None] = mapped_column(Timestamp)
    terms: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(30), default="SENT", index=True)
    response_note: Mapped[str] = mapped_column(Text, default="")


class InterviewRound(Record, Base):
    __tablename__ = "interview_rounds"
    __table_args__ = (UniqueConstraint("job_id", "position"),)
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(160))
    interview_type: Mapped[str] = mapped_column(String(50))
    config: Mapped[dict] = mapped_column(JSON, default=dict)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class InterviewSession(Record, Base):
    __tablename__ = "interview_sessions"
    __table_args__ = (UniqueConstraint("application_id", "round_id"), UniqueConstraint("session_key"))
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), index=True)
    round_id: Mapped[str] = mapped_column(ForeignKey("interview_rounds.id", ondelete="CASCADE"), index=True)
    session_key: Mapped[str] = mapped_column(String(64))
    completion_key: Mapped[str | None] = mapped_column(String(100), unique=True)
    status: Mapped[str] = mapped_column(String(40), default="AUTHORIZED", index=True)
    attempt: Mapped[int] = mapped_column(Integer, default=1)
    scheduled_for: Mapped[datetime | None] = mapped_column(Timestamp)
    expires_at: Mapped[datetime | None] = mapped_column(Timestamp)
    started_at: Mapped[datetime | None] = mapped_column(Timestamp)
    completed_at: Mapped[datetime | None] = mapped_column(Timestamp)
    evidence: Mapped[dict] = mapped_column(JSON, default=dict)
    result: Mapped[dict] = mapped_column(JSON, default=dict)


class InterviewEvent(Record, Base):
    __tablename__ = "interview_events"
    session_id: Mapped[str] = mapped_column(ForeignKey("interview_sessions.id", ondelete="CASCADE"), index=True)
    actor_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    event: Mapped[str] = mapped_column(String(50))
    detail: Mapped[dict] = mapped_column(JSON, default=dict)


class InterviewReport(Record, Base):
    __tablename__ = "interview_reports"
    __table_args__ = (UniqueConstraint("session_id"),)
    session_id: Mapped[str] = mapped_column(ForeignKey("interview_sessions.id", ondelete="CASCADE"), index=True)
    questions: Mapped[list] = mapped_column(JSON, default=list)
    responses: Mapped[dict] = mapped_column(JSON, default=dict)
    assessment_results: Mapped[dict] = mapped_column(JSON, default=dict)
    job_requirements: Mapped[dict] = mapped_column(JSON, default=dict)
    evidence: Mapped[dict] = mapped_column(JSON, default=dict)
    unanswered: Mapped[list] = mapped_column(JSON, default=list)
    technical_errors: Mapped[list] = mapped_column(JSON, default=list)
    criteria_outcomes: Mapped[dict] = mapped_column(JSON, default=dict)
    objective_summary: Mapped[str] = mapped_column(Text, default="")
    ai_summary: Mapped[str] = mapped_column(Text, default="")
    ai_provider: Mapped[str] = mapped_column(String(80), default="not-configured")


class InterviewReview(Record, Base):
    __tablename__ = "interview_reviews"
    session_id: Mapped[str] = mapped_column(ForeignKey("interview_sessions.id", ondelete="CASCADE"), index=True)
    reviewer_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    decision: Mapped[str] = mapped_column(String(40))
    reason: Mapped[str] = mapped_column(Text)
    feedback: Mapped[str] = mapped_column(Text, default="")
    score: Mapped[float | None] = mapped_column(Float)


class Answer(Owned, Base):
    __tablename__ = "answer_bank"
    role_id: Mapped[str | None] = mapped_column(ForeignKey("job_roles.id", ondelete="CASCADE"))
    question: Mapped[str] = mapped_column(String(300))
    answer: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(60), default="General")


class Contact(Owned, Base):
    __tablename__ = "contacts"
    name: Mapped[str] = mapped_column(String(160))
    company: Mapped[str] = mapped_column(String(160))
    email: Mapped[str] = mapped_column(String(254))
    designation: Mapped[str] = mapped_column(String(160), default="")
    source: Mapped[str] = mapped_column(String(1000))
    consent: Mapped[bool] = mapped_column(Boolean, default=False)
    contacted: Mapped[bool] = mapped_column(Boolean, default=False)
    follow_up_at: Mapped[datetime | None] = mapped_column(Timestamp)


class EmailTemplate(Owned, Base):
    __tablename__ = "email_templates"
    name: Mapped[str] = mapped_column(String(120))
    subject: Mapped[str] = mapped_column(String(250))
    body: Mapped[str] = mapped_column(Text)


class EmailMessage(Owned, Base):
    __tablename__ = "email_messages"
    contact_id: Mapped[str | None] = mapped_column(ForeignKey("contacts.id", ondelete="SET NULL"))
    job_id: Mapped[str | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"))
    recipient: Mapped[str] = mapped_column(String(254))
    provider: Mapped[str] = mapped_column(String(30), default="smtp", server_default="smtp")
    subject: Mapped[str] = mapped_column(String(250))
    body: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(40), default="DRAFT", index=True)
    authorized: Mapped[bool] = mapped_column(Boolean, default=False)
    scheduled_at: Mapped[datetime | None] = mapped_column(Timestamp)
    sent_at: Mapped[datetime | None] = mapped_column(Timestamp)
    provider_id: Mapped[str | None] = mapped_column(String(200))
    error: Mapped[str | None] = mapped_column(String(400))


class EmailEvent(Owned, Base):
    __tablename__ = "email_events"
    email_id: Mapped[str] = mapped_column(ForeignKey("email_messages.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(40))
    detail: Mapped[str] = mapped_column(String(400))


class Schedule(Owned, Base):
    __tablename__ = "scheduler_jobs"
    __table_args__ = (
        UniqueConstraint("role_id"),
        Index("ix_schedules_due", "enabled", "next_run"),
    )
    role_id: Mapped[str] = mapped_column(ForeignKey("job_roles.id", ondelete="CASCADE"))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    hour: Mapped[int] = mapped_column(Integer, default=8)
    minute: Mapped[int] = mapped_column(Integer, default=0)
    timezone: Mapped[str] = mapped_column(String(80), default="Asia/Kolkata")
    next_run: Mapped[datetime] = mapped_column(Timestamp, index=True)
    last_run: Mapped[datetime | None] = mapped_column(Timestamp)


class Run(Owned, Base):
    __tablename__ = "scheduler_runs"
    __table_args__ = (Index("ix_runs_user_created", "user_id", "created_at"),)
    role_id: Mapped[str] = mapped_column(ForeignKey("job_roles.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(40), default="QUEUED", index=True)
    started_at: Mapped[datetime | None] = mapped_column(Timestamp)
    ended_at: Mapped[datetime | None] = mapped_column(Timestamp)
    counters: Mapped[dict] = mapped_column(JSON, default=dict)
    logs: Mapped[list] = mapped_column(JSON, default=list)


class Task(Owned, Base):
    __tablename__ = "worker_jobs"
    __table_args__ = (Index("ix_tasks_user_status", "user_id", "status"),)
    kind: Mapped[str] = mapped_column(String(40))
    target_id: Mapped[str] = mapped_column(String(36))
    status: Mapped[str] = mapped_column(String(40), default="PENDING", index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3)
    available_at: Mapped[datetime] = mapped_column(Timestamp, default=utcnow, index=True)
    lease_until: Mapped[datetime | None] = mapped_column(Timestamp)
    error: Mapped[str | None] = mapped_column(String(400))


class StorageCleanup(Record, Base):
    """Durable deletion intent for objects whose owner may be deleted."""

    __tablename__ = "storage_cleanups"
    __table_args__ = (Index("ix_storage_cleanups_status_available", "status", "available_at"),)
    storage_key: Mapped[str] = mapped_column(String(500), unique=True)
    reason: Mapped[str] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(30), default="PENDING", index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, default=8)
    available_at: Mapped[datetime] = mapped_column(Timestamp, default=utcnow, index=True)
    lease_until: Mapped[datetime | None] = mapped_column(Timestamp)
    error: Mapped[str | None] = mapped_column(String(400))


class LegalHold(Record, Base):
    """Administrative hold that excludes a user or resume from retention work."""

    __tablename__ = "legal_holds"
    __table_args__ = (Index("ix_legal_holds_subject_active", "subject_type", "subject_id", "active"),)
    subject_type: Mapped[str] = mapped_column(String(20))
    subject_id: Mapped[str] = mapped_column(String(36))
    reason: Mapped[str] = mapped_column(String(500))
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    released_at: Mapped[datetime | None] = mapped_column(Timestamp)


class Notification(Owned, Base):
    __tablename__ = "notifications"
    __table_args__ = (
        Index("ix_notifications_user_created", "user_id", "created_at"),
        Index("uq_notifications_user_dedupe", "user_id", "dedupe_key", unique=True),
    )
    title: Mapped[str] = mapped_column(String(160))
    body: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(40), default="info")
    href: Mapped[str] = mapped_column(String(2048), default="/dashboard")
    read: Mapped[bool] = mapped_column(Boolean, default=False)
    dedupe_key: Mapped[str | None] = mapped_column(String(160), default=None, nullable=True, index=True)


class NotificationDelivery(Record, Base):
    __tablename__ = "notification_deliveries"
    __table_args__ = (UniqueConstraint("notification_id", "channel"), Index("ix_notification_deliveries_status", "status", "available_at"))
    notification_id: Mapped[str] = mapped_column(ForeignKey("notifications.id", ondelete="CASCADE"), index=True)
    channel: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(30), default="PENDING")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    available_at: Mapped[datetime] = mapped_column(Timestamp, default=utcnow, index=True)
    error: Mapped[str | None] = mapped_column(String(400))


class Audit(Owned, Base):
    __tablename__ = "audit_logs"
    action: Mapped[str] = mapped_column(String(100))
    target_id: Mapped[str] = mapped_column(String(100))
    detail: Mapped[dict] = mapped_column(JSON, default=dict)


class ConsentRecord(Owned, Base):
    """Append-only purpose/version consent events owned by the account holder."""

    __tablename__ = "consent_records"
    __table_args__ = (Index("ix_consent_records_user_purpose_created", "user_id", "purpose", "created_at"),)
    purpose: Mapped[str] = mapped_column(String(80))
    version: Mapped[str] = mapped_column(String(40))
    action: Mapped[str] = mapped_column(String(20))
    source: Mapped[str] = mapped_column(String(40), default="settings")
    evidence: Mapped[dict] = mapped_column(JSON, default=dict)


class SystemSetting(Owned, Base):
    __tablename__ = "system_settings"
    __table_args__ = (UniqueConstraint("user_id", "key"),)
    key: Mapped[str] = mapped_column(String(80))
    value: Mapped[dict] = mapped_column(JSON, default=dict)


class WorkflowDefinition(Record, Base):
    __tablename__ = "workflow_definitions"
    __table_args__ = (UniqueConstraint("scope_type", "scope_id", "name", "version"), Index("ix_workflows_active_trigger", "status", "trigger"))
    scope_type: Mapped[str] = mapped_column(String(20))
    scope_id: Mapped[str | None] = mapped_column(String(36), index=True)
    name: Mapped[str] = mapped_column(String(120))
    version: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="DRAFT", index=True)
    trigger: Mapped[str] = mapped_column(String(60), index=True)
    definition: Mapped[dict] = mapped_column(JSON, default=dict)
    policy: Mapped[dict] = mapped_column(JSON, default=dict)


class WorkflowExecution(Record, Base):
    __tablename__ = "workflow_executions"
    __table_args__ = (UniqueConstraint("idempotency_key"), Index("ix_workflow_executions_status_available", "status", "available_at"))
    workflow_id: Mapped[str] = mapped_column(ForeignKey("workflow_definitions.id", ondelete="CASCADE"), index=True)
    idempotency_key: Mapped[str] = mapped_column(String(180))
    event_key: Mapped[str] = mapped_column(String(180), index=True)
    status: Mapped[str] = mapped_column(String(30), default="QUEUED", index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3)
    available_at: Mapped[datetime] = mapped_column(Timestamp, default=utcnow, index=True)
    started_at: Mapped[datetime | None] = mapped_column(Timestamp)
    completed_at: Mapped[datetime | None] = mapped_column(Timestamp)
    input: Mapped[dict] = mapped_column(JSON, default=dict)
    result: Mapped[dict] = mapped_column(JSON, default=dict)
    error: Mapped[str | None] = mapped_column(String(500))


class Quota(Owned, Base):
    __tablename__ = "usage_quotas"
    __table_args__ = (UniqueConstraint("user_id", "key", "period"),)
    key: Mapped[str] = mapped_column(String(100))
    period: Mapped[str] = mapped_column(String(20))
    used: Mapped[int] = mapped_column(Integer, default=0)


class Heartbeat(Record, Base):
    __tablename__ = "service_heartbeats"
    service: Mapped[str] = mapped_column(String(40), unique=True)
    seen_at: Mapped[datetime] = mapped_column(Timestamp, default=utcnow)


Index("ix_tasks_claim", Task.status, Task.available_at)
