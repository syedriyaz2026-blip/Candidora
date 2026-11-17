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


class SystemRole(Record, Base):
    __tablename__ = "system_roles"
    __table_args__ = (UniqueConstraint("name"),)
    name: Mapped[str] = mapped_column(String(30), unique=True)
    display_name: Mapped[str] = mapped_column(String(80))
    description: Mapped[str] = mapped_column(Text, default="")
    is_system: Mapped[bool] = mapped_column(Boolean, default=False)


class Permission(Record, Base):
    __tablename__ = "permissions"
    __table_args__ = (UniqueConstraint("name"),)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    display_name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text, default="")
    module: Mapped[str] = mapped_column(String(50))
    action: Mapped[str] = mapped_column(String(50))


class RolePermission(Record, Base):
    __tablename__ = "role_permissions"
    __table_args__ = (UniqueConstraint("role_id", "permission_id"),)
    role_id: Mapped[str] = mapped_column(ForeignKey("system_roles.id", ondelete="CASCADE"), index=True)
    permission_id: Mapped[str] = mapped_column(ForeignKey("permissions.id", ondelete="CASCADE"), index=True)


class UserRole(Record, Base):
    __tablename__ = "user_roles"
    __table_args__ = (UniqueConstraint("user_id", "role_id", "scope_type", "scope_id"),)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    role_id: Mapped[str] = mapped_column(ForeignKey("system_roles.id", ondelete="CASCADE"), index=True)
    scope_type: Mapped[str | None] = mapped_column(String(30), index=True)
    scope_id: Mapped[str | None] = mapped_column(String(36), index=True)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)


class Organization(Record, Base):
    __tablename__ = "organizations"
    name: Mapped[str] = mapped_column(String(160))
    normalized_name: Mapped[str] = mapped_column(String(160), index=True)
    industry: Mapped[str] = mapped_column(String(100), default="")
    location: Mapped[str] = mapped_column(String(160), default="")
    status: Mapped[str] = mapped_column(String(30), default="ACTIVE", index=True)
    owner_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL", name="fk_organizations_owner_user_id", use_alter=True),
        index=True,
    )
    contact_email: Mapped[str] = mapped_column(String(254), default="")
    contact_phone: Mapped[str] = mapped_column(String(40), default="")
    website: Mapped[str] = mapped_column(String(500), default="")
    org_metadata: Mapped[dict] = mapped_column(JSON, default=dict)


class MarketingLead(Record, Base):
    """Consent-scoped CRM lead; never store resumes or sensitive application data."""

    __tablename__ = "marketing_leads"
    __table_args__ = (
        Index("ix_marketing_leads_status_created", "status", "created_at"),
        Index("ix_marketing_leads_type_status", "lead_type", "status"),
        Index("ix_marketing_leads_assignee_follow_up", "assigned_to_user_id", "next_follow_up_at"),
    )
    email: Mapped[str] = mapped_column(String(254), index=True)
    name: Mapped[str] = mapped_column(String(160), default="")
    phone: Mapped[str] = mapped_column(String(40), default="")
    company_name: Mapped[str] = mapped_column(String(160), default="")
    job_title: Mapped[str] = mapped_column(String(160), default="")
    lead_type: Mapped[str] = mapped_column(String(30), default="GENERAL", index=True)
    interested_in: Mapped[str] = mapped_column(String(80), default="")
    source: Mapped[str] = mapped_column(String(200), default="/")
    campaign: Mapped[str] = mapped_column(String(120), default="")
    landing_path: Mapped[str] = mapped_column(String(500), default="/")
    message: Mapped[str] = mapped_column(Text, default="")
    consent: Mapped[bool] = mapped_column(Boolean, default=True)
    consent_version: Mapped[str] = mapped_column(String(40), default="website-v1")
    status: Mapped[str] = mapped_column(String(30), default="NEW", index=True)
    assigned_to_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    next_follow_up_at: Mapped[datetime | None] = mapped_column(Timestamp, index=True)
    last_contacted_at: Mapped[datetime | None] = mapped_column(Timestamp)
    converted_at: Mapped[datetime | None] = mapped_column(Timestamp)
    converted_entity_type: Mapped[str | None] = mapped_column(String(30))
    converted_entity_id: Mapped[str | None] = mapped_column(String(36))
    metadata_json: Mapped[dict | None] = mapped_column(JSON, default=dict, nullable=True)


class MarketingLeadActivity(Record, Base):
    """Append-only CRM activity history for a marketing lead."""

    __tablename__ = "marketing_lead_activities"
    __table_args__ = (Index("ix_marketing_lead_activities_lead_occurred", "lead_id", "occurred_at"),)
    lead_id: Mapped[str] = mapped_column(ForeignKey("marketing_leads.id", ondelete="CASCADE"), index=True)
    actor_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    activity_type: Mapped[str] = mapped_column(String(30), index=True)
    note: Mapped[str] = mapped_column(Text, default="")
    occurred_at: Mapped[datetime] = mapped_column(Timestamp, default=utcnow, index=True)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)


class ServiceCatalogueItem(Record, Base):
    """Versioned, public-safe service marketplace hierarchy.

    Categories and services share one table so future feature/workflow/task
    nodes can be added without another parallel catalogue model.
    """

    __tablename__ = "service_catalogue_items"
    __table_args__ = (
        UniqueConstraint("node_type", "slug", name="uq_service_catalogue_node_slug"),
        Index("ix_service_catalogue_parent_status", "parent_id", "status"),
        Index("ix_service_catalogue_module_public", "module_code", "is_public", "status"),
    )
    parent_id: Mapped[str | None] = mapped_column(
        ForeignKey("service_catalogue_items.id", ondelete="CASCADE"), index=True
    )
    node_type: Mapped[str] = mapped_column(String(20), default="SERVICE", index=True)
    module_code: Mapped[str] = mapped_column(String(12), default="", index=True)
    name: Mapped[str] = mapped_column(String(180))
    slug: Mapped[str] = mapped_column(String(180))
    description: Mapped[str] = mapped_column(Text, default="")
    icon: Mapped[str] = mapped_column(String(80), default="layers")
    image_url: Mapped[str] = mapped_column(String(500), default="")
    public_path: Mapped[str] = mapped_column(String(300), default="")
    features: Mapped[list] = mapped_column(JSON, default=list)
    deliverables: Mapped[list] = mapped_column(JSON, default=list)
    eligibility: Mapped[list] = mapped_column(JSON, default=list)
    target_customers: Mapped[list] = mapped_column(JSON, default=list)
    pricing_model: Mapped[str] = mapped_column(String(60), default="CUSTOM")
    subscription_plans: Mapped[list] = mapped_column(JSON, default=list)
    configuration: Mapped[dict] = mapped_column(JSON, default=dict)
    required_documents: Mapped[list] = mapped_column(JSON, default=list)
    required_workflows: Mapped[list] = mapped_column(JSON, default=list)
    sla: Mapped[dict] = mapped_column(JSON, default=dict)
    dependencies: Mapped[list] = mapped_column(JSON, default=list)
    permissions: Mapped[list] = mapped_column(JSON, default=list)
    activation_rules: Mapped[dict] = mapped_column(JSON, default=dict)
    renewal_rules: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", index=True)
    is_public: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)


class ServiceModuleRelationship(Record, Base):
    """Governed edge between two top-level service modules."""

    __tablename__ = "service_module_relationships"
    __table_args__ = (
        UniqueConstraint(
            "source_service_id",
            "target_service_id",
            "relationship_type",
            name="uq_service_module_relationship",
        ),
        Index("ix_service_module_relationships_source", "source_service_id", "status"),
        Index("ix_service_module_relationships_target", "target_service_id", "status"),
        Index("ix_service_module_relationships_type", "relationship_type", "status"),
    )
    source_service_id: Mapped[str] = mapped_column(
        ForeignKey("service_catalogue_items.id", ondelete="CASCADE"), index=True
    )
    target_service_id: Mapped[str] = mapped_column(
        ForeignKey("service_catalogue_items.id", ondelete="CASCADE"), index=True
    )
    relationship_type: Mapped[str] = mapped_column(String(40), index=True)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", index=True)
    rationale: Mapped[str] = mapped_column(Text, default="")
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)


class ServiceEntitlement(Record, Base):
    """Auditable activation of a catalogue service for one subscriber."""

    __tablename__ = "service_entitlements"
    __table_args__ = (
        UniqueConstraint("subscriber_type", "subscriber_id", "service_id", name="uq_service_entitlement"),
        Index("ix_service_entitlements_subscriber_status", "subscriber_type", "subscriber_id", "status"),
    )
    subscriber_type: Mapped[str] = mapped_column(String(20), index=True)
    subscriber_id: Mapped[str] = mapped_column(String(36), index=True)
    service_id: Mapped[str] = mapped_column(ForeignKey("service_catalogue_items.id", ondelete="RESTRICT"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", index=True)
    config: Mapped[dict] = mapped_column(JSON, default=dict)
    activated_by_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    activated_at: Mapped[datetime] = mapped_column(Timestamp, default=utcnow)
    expires_at: Mapped[datetime | None] = mapped_column(Timestamp, index=True)
    audit_metadata: Mapped[dict] = mapped_column(JSON, default=dict)


class OrganizationUnit(Record, Base):
    """Departments, teams and cost centres in the organization hierarchy."""

    __tablename__ = "organization_units"
    __table_args__ = (UniqueConstraint("organization_id", "unit_type", "name"),)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    parent_id: Mapped[str | None] = mapped_column(ForeignKey("organization_units.id", ondelete="SET NULL"), index=True)
    unit_type: Mapped[str] = mapped_column(String(30), default="DEPARTMENT", index=True)
    name: Mapped[str] = mapped_column(String(160))
    code: Mapped[str] = mapped_column(String(40), default="")
    manager_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)


class Position(Record, Base):
    __tablename__ = "positions"
    __table_args__ = (UniqueConstraint("organization_id", "code"),)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    unit_id: Mapped[str | None] = mapped_column(ForeignKey("organization_units.id", ondelete="SET NULL"), index=True)
    code: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(160))
    level: Mapped[str] = mapped_column(String(40), default="")
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)


class Employee(Record, Base):
    __tablename__ = "employees"
    __table_args__ = (UniqueConstraint("organization_id", "employee_number"),)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    employee_number: Mapped[str] = mapped_column(String(40), index=True)
    unit_id: Mapped[str | None] = mapped_column(ForeignKey("organization_units.id", ondelete="SET NULL"), index=True)
    position_id: Mapped[str | None] = mapped_column(ForeignKey("positions.id", ondelete="SET NULL"), index=True)
    manager_id: Mapped[str | None] = mapped_column(ForeignKey("employees.id", ondelete="SET NULL"), index=True)
    status: Mapped[str] = mapped_column(String(30), default="ONBOARDING", index=True)
    employment_type: Mapped[str] = mapped_column(String(30), default="FULL_TIME")
    joined_at: Mapped[datetime | None] = mapped_column(Timestamp)
    confirmed_at: Mapped[datetime | None] = mapped_column(Timestamp)
    source_application_id: Mapped[str | None] = mapped_column(
        ForeignKey("applications.id", ondelete="SET NULL"), index=True
    )
    source_offer_id: Mapped[str | None] = mapped_column(
        ForeignKey("application_offers.id", ondelete="SET NULL"), index=True
    )
    profile: Mapped[dict] = mapped_column(JSON, default=dict)


class WorkforceDeployment(Record, Base):
    """Tenant-scoped allocation of an employee to a client or internal job."""

    __tablename__ = "workforce_deployments"
    __table_args__ = (
        Index("ix_workforce_deployments_org_status", "organization_id", "status"),
        Index("ix_workforce_deployments_employee_status", "employee_id", "status"),
    )
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), index=True)
    client_organization_id: Mapped[str | None] = mapped_column(
        ForeignKey("organizations.id", ondelete="SET NULL"), index=True
    )
    job_id: Mapped[str | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"), index=True)
    title: Mapped[str] = mapped_column(String(160), default="")
    status: Mapped[str] = mapped_column(String(30), default="PLANNED", index=True)
    utilization_percent: Mapped[float] = mapped_column(Float, default=100)
    start_date: Mapped[datetime | None] = mapped_column(Timestamp)
    end_date: Mapped[datetime | None] = mapped_column(Timestamp)
    notes: Mapped[str] = mapped_column(Text, default="")


class TrainingCourse(Record, Base):
    """Organization-owned learning course catalog entry."""

    __tablename__ = "training_courses"
    __table_args__ = (UniqueConstraint("organization_id", "code"),)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(String(60))
    title: Mapped[str] = mapped_column(String(180))
    description: Mapped[str] = mapped_column(Text, default="")
    duration_hours: Mapped[float] = mapped_column(Float, default=0)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)


class TrainingEnrollment(Record, Base):
    """Employee enrollment and completion evidence for a course."""

    __tablename__ = "training_enrollments"
    __table_args__ = (
        UniqueConstraint("course_id", "employee_id"),
        Index("ix_training_enrollments_org_status", "organization_id", "status"),
    )
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    course_id: Mapped[str] = mapped_column(ForeignKey("training_courses.id", ondelete="CASCADE"), index=True)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), index=True)
    assigned_by_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    status: Mapped[str] = mapped_column(String(30), default="ENROLLED", index=True)
    due_at: Mapped[datetime | None] = mapped_column(Timestamp)
    completed_at: Mapped[datetime | None] = mapped_column(Timestamp)
    evidence: Mapped[dict] = mapped_column(JSON, default=dict)


class ApprenticeshipProgram(Record, Base):
    """Tenant-owned apprenticeship programme definition."""

    __tablename__ = "apprenticeship_programs"
    __table_args__ = (UniqueConstraint("organization_id", "code"),)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(String(60))
    title: Mapped[str] = mapped_column(String(180))
    occupation: Mapped[str] = mapped_column(String(160), default="")
    duration_months: Mapped[int] = mapped_column(Integer, default=12)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)


class ApprenticeshipAgreement(Record, Base):
    """Auditable employee apprenticeship agreement; external filing is not implied."""

    __tablename__ = "apprenticeship_agreements"
    __table_args__ = (
        UniqueConstraint("organization_id", "agreement_number"),
        UniqueConstraint("program_id", "employee_id"),
        Index("ix_apprenticeship_agreements_org_status", "organization_id", "status"),
    )
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    program_id: Mapped[str] = mapped_column(ForeignKey("apprenticeship_programs.id", ondelete="RESTRICT"), index=True)
    training_course_id: Mapped[str | None] = mapped_column(ForeignKey("training_courses.id", ondelete="SET NULL"), index=True)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), index=True)
    agreement_number: Mapped[str] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(20), default="DRAFT", index=True)
    start_date: Mapped[datetime] = mapped_column(Timestamp)
    end_date: Mapped[datetime | None] = mapped_column(Timestamp)
    stipend_monthly: Mapped[float] = mapped_column(Float, default=0)
    external_reference: Mapped[str] = mapped_column(String(160), default="")
    evidence: Mapped[dict] = mapped_column(JSON, default=dict)


class InternationalMobilityCase(Record, Base):
    """Tenant-scoped mobility case; provider/government filing is separately verified."""

    __tablename__ = "international_mobility_cases"
    __table_args__ = (
        Index("ix_mobility_cases_org_status", "organization_id", "status"),
        Index("ix_mobility_cases_candidate", "candidate_user_id", "status"),
    )
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    candidate_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    employee_id: Mapped[str | None] = mapped_column(ForeignKey("employees.id", ondelete="SET NULL"), index=True)
    job_id: Mapped[str | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"), index=True)
    destination_country: Mapped[str] = mapped_column(String(2))
    visa_type: Mapped[str] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(30), default="DRAFT", index=True)
    target_start_date: Mapped[datetime | None] = mapped_column(Timestamp)
    document_checklist: Mapped[dict] = mapped_column(JSON, default=dict)
    notes: Mapped[str] = mapped_column(Text, default="")
    filing_verified: Mapped[bool] = mapped_column(Boolean, default=False)


class GccEngagement(Record, Base):
    """GCC/Nano-GCC planning engagement with auditable stage transitions."""

    __tablename__ = "gcc_engagements"
    __table_args__ = (Index("ix_gcc_engagements_org_stage", "organization_id", "stage"),)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(180))
    operating_country: Mapped[str] = mapped_column(String(2))
    stage: Mapped[str] = mapped_column(String(30), default="FEASIBILITY", index=True)
    target_headcount: Mapped[int] = mapped_column(Integer, default=0)
    planned_start_date: Mapped[datetime | None] = mapped_column(Timestamp)
    notes: Mapped[str] = mapped_column(Text, default="")
    provider_verified: Mapped[bool] = mapped_column(Boolean, default=False)


class ManagedServiceEngagement(Record, Base):
    """IT/offshore managed-service engagement connected to a client and project."""

    __tablename__ = "managed_service_engagements"
    __table_args__ = (Index("ix_managed_services_org_status", "organization_id", "status"),)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    client_organization_id: Mapped[str | None] = mapped_column(ForeignKey("organizations.id", ondelete="SET NULL"), index=True)
    project_id: Mapped[str | None] = mapped_column(ForeignKey("employee_projects.id", ondelete="SET NULL"), index=True)
    name: Mapped[str] = mapped_column(String(180))
    service_type: Mapped[str] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(30), default="PLANNED", index=True)
    sla_hours: Mapped[int] = mapped_column(Integer, default=24)
    start_date: Mapped[datetime | None] = mapped_column(Timestamp)
    end_date: Mapped[datetime | None] = mapped_column(Timestamp)
    notes: Mapped[str] = mapped_column(Text, default="")


class ManagedServiceIncident(Record, Base):
    __tablename__ = "managed_service_incidents"
    __table_args__ = (Index("ix_managed_incidents_org_status", "organization_id", "status"),)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    engagement_id: Mapped[str] = mapped_column(ForeignKey("managed_service_engagements.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(180))
    severity: Mapped[str] = mapped_column(String(20), default="MEDIUM", index=True)
    status: Mapped[str] = mapped_column(String(30), default="OPEN", index=True)
    assigned_to_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    sla_due_at: Mapped[datetime | None] = mapped_column(Timestamp, index=True)
    resolved_at: Mapped[datetime | None] = mapped_column(Timestamp)
    description: Mapped[str] = mapped_column(Text, default="")


class OrganizationIntegrationConnection(Record, Base):
    """Tenant integration registry; secrets are encrypted and never projected."""

    __tablename__ = "organization_integration_connections"
    __table_args__ = (UniqueConstraint("organization_id", "provider"),)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    provider: Mapped[str] = mapped_column(String(60))
    status: Mapped[str] = mapped_column(String(30), default="CONFIGURED", index=True)
    encrypted_secret: Mapped[str] = mapped_column(Text)
    config: Mapped[dict] = mapped_column(JSON, default=dict)
    last_sync_at: Mapped[datetime | None] = mapped_column(Timestamp)
    last_error: Mapped[str] = mapped_column(Text, default="")


class PatientSupportCase(Record, Base):
    """Privacy-first patient support case; stores a reference, not unnecessary PII."""

    __tablename__ = "patient_support_cases"
    __table_args__ = (Index("ix_patient_support_org_status", "organization_id", "status"),)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    patient_reference: Mapped[str] = mapped_column(String(160))
    service_type: Mapped[str] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(30), default="OPEN", index=True)
    assigned_to_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    sla_due_at: Mapped[datetime | None] = mapped_column(Timestamp, index=True)
    consent_recorded: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[str] = mapped_column(Text, default="")


class OnboardingCase(Record, Base):
    """The auditable bridge between an accepted offer and an employee record."""

    __tablename__ = "candidate_onboarding_cases"
    __table_args__ = (
        UniqueConstraint("offer_id"),
        Index("ix_onboarding_cases_org_status", "organization_id", "status"),
    )
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    candidate_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), index=True)
    offer_id: Mapped[str] = mapped_column(ForeignKey("application_offers.id", ondelete="CASCADE"), index=True)
    employee_id: Mapped[str | None] = mapped_column(ForeignKey("employees.id", ondelete="SET NULL"), index=True)
    status: Mapped[str] = mapped_column(String(30), default="INVITED", index=True)
    required_items: Mapped[list] = mapped_column(JSON, default=list)
    item_status: Mapped[dict] = mapped_column(JSON, default=dict)
    candidate_data: Mapped[dict] = mapped_column(JSON, default=dict)
    submitted_at: Mapped[datetime | None] = mapped_column(Timestamp)
    reviewed_at: Mapped[datetime | None] = mapped_column(Timestamp)
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    completed_at: Mapped[datetime | None] = mapped_column(Timestamp)


class CandidateOnboardingItemReview(Record, Base):
    """Immutable HR decisions for each candidate onboarding checklist item."""

    __tablename__ = "candidate_onboarding_item_reviews"
    __table_args__ = (Index("ix_onboarding_item_reviews_case_item", "case_id", "item_key", "created_at"),)
    case_id: Mapped[str] = mapped_column(ForeignKey("candidate_onboarding_cases.id", ondelete="CASCADE"), index=True)
    item_key: Mapped[str] = mapped_column(String(60), index=True)
    status: Mapped[str] = mapped_column(String(30), index=True)
    note: Mapped[str] = mapped_column(Text, default="")
    reviewer_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)


class CandidateLifecycleEvent(Record, Base):
    """Append-only lifecycle evidence for a candidate account."""

    __tablename__ = "candidate_lifecycle_events"
    __table_args__ = (Index("ix_candidate_lifecycle_user_created", "user_id", "created_at"),)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    actor_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    status: Mapped[str] = mapped_column(String(40), index=True)
    note: Mapped[str] = mapped_column(Text, default="")
    application_id: Mapped[str | None] = mapped_column(ForeignKey("applications.id", ondelete="SET NULL"), index=True)
    offer_id: Mapped[str | None] = mapped_column(ForeignKey("application_offers.id", ondelete="SET NULL"), index=True)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)


class ApprovalRequest(Record, Base):
    __tablename__ = "approval_requests"
    __table_args__ = (Index("ix_approval_scope_status", "organization_id", "status"),)
    organization_id: Mapped[str | None] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    requester_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    approver_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    request_type: Mapped[str] = mapped_column(String(50), index=True)
    target_type: Mapped[str] = mapped_column(String(50))
    target_id: Mapped[str] = mapped_column(String(36), index=True)
    status: Mapped[str] = mapped_column(String(30), default="PENDING", index=True)
    reason: Mapped[str] = mapped_column(Text, default="")
    decision_note: Mapped[str] = mapped_column(Text, default="")
    decided_at: Mapped[datetime | None] = mapped_column(Timestamp)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)


class EmployeeDocument(Record, Base):
    __tablename__ = "employee_documents"
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), index=True)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    document_type: Mapped[str] = mapped_column(String(50), index=True)
    storage_key: Mapped[str] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(30), default="PENDING", index=True)
    expires_at: Mapped[datetime | None] = mapped_column(Timestamp, index=True)
    verified_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    verified_at: Mapped[datetime | None] = mapped_column(Timestamp)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)
    onboarding_case_id: Mapped[str | None] = mapped_column(
        ForeignKey("candidate_onboarding_cases.id", ondelete="SET NULL"), index=True
    )
    version: Mapped[int] = mapped_column(Integer, default=1)
    supersedes_id: Mapped[str | None] = mapped_column(String(36), index=True)
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True, default="")


class EmployeeAsset(Record, Base):
    __tablename__ = "employee_assets"
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), index=True)
    asset_code: Mapped[str] = mapped_column(String(80), index=True)
    asset_type: Mapped[str] = mapped_column(String(80))
    description: Mapped[str] = mapped_column(String(500), default="")
    issued_at: Mapped[datetime] = mapped_column(Timestamp)
    returned_at: Mapped[datetime | None] = mapped_column(Timestamp)
    status: Mapped[str] = mapped_column(String(30), default="ISSUED", index=True)


class EmployeeProject(Record, Base):
    __tablename__ = "employee_projects"
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), index=True)
    project_code: Mapped[str] = mapped_column(String(80), index=True)
    project_name: Mapped[str] = mapped_column(String(160))
    role: Mapped[str] = mapped_column(String(120), default="")
    starts_at: Mapped[datetime] = mapped_column(Timestamp)
    ends_at: Mapped[datetime | None] = mapped_column(Timestamp)
    status: Mapped[str] = mapped_column(String(30), default="ACTIVE", index=True)


class StatutoryConfiguration(Record, Base):
    __tablename__ = "statutory_configurations"
    __table_args__ = (UniqueConstraint("organization_id", "config_type", "code"),)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    config_type: Mapped[str] = mapped_column(String(40), index=True)
    code: Mapped[str] = mapped_column(String(80))
    name: Mapped[str] = mapped_column(String(200))
    state: Mapped[str] = mapped_column(String(80), default="ALL")
    settings: Mapped[dict] = mapped_column(JSON, default=dict)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)


class StatutoryHoliday(Record, Base):
    __tablename__ = "statutory_holidays"
    __table_args__ = (UniqueConstraint("organization_id", "holiday_date", "state"),)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    holiday_date: Mapped[datetime] = mapped_column(Timestamp, index=True)
    name: Mapped[str] = mapped_column(String(160))
    state: Mapped[str] = mapped_column(String(80), default="ALL")
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)


class StatutoryLocation(Record, Base):
    __tablename__ = "statutory_locations"
    __table_args__ = (UniqueConstraint("organization_id", "code"),)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(120))
    state: Mapped[str] = mapped_column(String(80), default="")
    address: Mapped[str] = mapped_column(String(500), default="")
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)


class FormDefinition(Record, Base):
    __tablename__ = "form_definitions"
    __table_args__ = (UniqueConstraint("organization_id", "code"),)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(String(60))
    name: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text, default="")
    fields: Mapped[list] = mapped_column(JSON, default=list)
    validations: Mapped[dict] = mapped_column(JSON, default=dict)
    transitions: Mapped[list] = mapped_column(JSON, default=list)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)


class FormSubmission(Record, Base):
    __tablename__ = "form_submissions"
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    form_id: Mapped[str] = mapped_column(ForeignKey("form_definitions.id", ondelete="CASCADE"), index=True)
    values: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(40), default="SUBMITTED", index=True)
    submitted_by: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    review_note: Mapped[str] = mapped_column(Text, default="")


class PfMonthlyBatch(Record, Base):
    __tablename__ = "pf_monthly_batches"
    __table_args__ = (UniqueConstraint("organization_id", "period_year", "period_month"),)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    period_year: Mapped[int] = mapped_column(Integer)
    period_month: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(30), default="UPLOADED", index=True)
    rows: Mapped[list] = mapped_column(JSON, default=list)
    errors: Mapped[list] = mapped_column(JSON, default=list)
    totals: Mapped[dict] = mapped_column(JSON, default=dict)


class PfPortalCredential(Record, Base):
    __tablename__ = "pf_portal_credentials"
    __table_args__ = (UniqueConstraint("organization_id", "portal"),)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    portal: Mapped[str] = mapped_column(String(40))
    username: Mapped[str] = mapped_column(String(160))
    encrypted_secret: Mapped[str] = mapped_column(Text)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)


class EmployeeStatutoryProfile(Record, Base):
    __tablename__ = "employee_statutory_profiles"
    __table_args__ = (UniqueConstraint("organization_id", "employee_id"),)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), index=True)
    uan: Mapped[str] = mapped_column(String(30), default="")
    pf_number: Mapped[str] = mapped_column(String(40), default="")
    esi_number: Mapped[str] = mapped_column(String(40), default="")
    pf_eligible: Mapped[bool] = mapped_column(Boolean, default=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)


class ItDeclaration(Record, Base):
    __tablename__ = "it_declarations"
    __table_args__ = (UniqueConstraint("organization_id", "employee_id", "financial_year"),)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), index=True)
    financial_year: Mapped[str] = mapped_column(String(12), index=True)
    tax_regime: Mapped[str] = mapped_column(String(20), default="OLD")
    components: Mapped[dict] = mapped_column(JSON, default=dict)
    total_declared: Mapped[float] = mapped_column(Float, default=0)
    status: Mapped[str] = mapped_column(String(30), default="DRAFT", index=True)
    review_note: Mapped[str] = mapped_column(Text, default="")


class ItProofDocument(Record, Base):
    __tablename__ = "it_proof_documents"
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    declaration_id: Mapped[str] = mapped_column(ForeignKey("it_declarations.id", ondelete="CASCADE"), index=True)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), index=True)
    component: Mapped[str] = mapped_column(String(100))
    file_name: Mapped[str] = mapped_column(String(255))
    content_base64: Mapped[str] = mapped_column(Text)
    vouched_amount: Mapped[float] = mapped_column(Float, default=0)
    status: Mapped[str] = mapped_column(String(30), default="SUBMITTED", index=True)
    review_note: Mapped[str] = mapped_column(Text, default="")


class LeavePolicy(Record, Base):
    __tablename__ = "leave_policies"
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    leave_type: Mapped[str] = mapped_column(String(40))
    annual_days: Mapped[float] = mapped_column(Float, default=0)
    requires_approval: Mapped[bool] = mapped_column(Boolean, default=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    grant_frequency: Mapped[str] = mapped_column(String(20), default="ANNUAL")
    carry_forward_days: Mapped[float] = mapped_column(Float, default=0)
    weekend_rule: Mapped[str] = mapped_column(String(30), default="CALENDAR_DAYS")
    prorate_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    year_end_action: Mapped[str] = mapped_column(String(20), default="EXPIRE")


class LeaveRequest(Record, Base):
    __tablename__ = "leave_requests"
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), index=True)
    policy_id: Mapped[str] = mapped_column(ForeignKey("leave_policies.id", ondelete="RESTRICT"), index=True)
    start_date: Mapped[datetime] = mapped_column(Timestamp)
    end_date: Mapped[datetime] = mapped_column(Timestamp)
    days: Mapped[float] = mapped_column(Float)
    reason: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(30), default="PENDING", index=True)
    decided_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    decision_note: Mapped[str] = mapped_column(Text, default="")


class LeaveGrant(Record, Base):
    __tablename__ = "leave_grants"
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), index=True)
    policy_id: Mapped[str] = mapped_column(ForeignKey("leave_policies.id", ondelete="RESTRICT"), index=True)
    grant_year: Mapped[int] = mapped_column(Integer, index=True)
    reason: Mapped[str] = mapped_column(Text, default="")
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    days: Mapped[float] = mapped_column(Float)


class LeaveEncashment(Record, Base):
    __tablename__ = "leave_encashments"
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), index=True)
    policy_id: Mapped[str] = mapped_column(ForeignKey("leave_policies.id", ondelete="RESTRICT"), index=True)
    leave_year: Mapped[int] = mapped_column(Integer, index=True)
    days: Mapped[float] = mapped_column(Float)
    daily_rate: Mapped[float] = mapped_column(Float, default=0)
    amount: Mapped[float] = mapped_column(Float, default=0)
    status: Mapped[str] = mapped_column(String(30), default="PENDING", index=True)
    decided_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    decision_note: Mapped[str] = mapped_column(Text, default="")


class AttendanceRecord(Record, Base):
    __tablename__ = "attendance_records"
    __table_args__ = (UniqueConstraint("employee_id", "work_date"),)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), index=True)
    work_date: Mapped[datetime] = mapped_column(Timestamp, index=True)
    status: Mapped[str] = mapped_column(String(30), default="PRESENT")
    hours: Mapped[float] = mapped_column(Float, default=0)
    source: Mapped[str] = mapped_column(String(30), default="MANUAL")
    note: Mapped[str] = mapped_column(Text, default="")


class WorkShift(Record, Base):
    __tablename__ = "work_shifts"
    __table_args__ = (UniqueConstraint("organization_id", "code"),)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(120))
    start_time: Mapped[str] = mapped_column(String(5))
    end_time: Mapped[str] = mapped_column(String(5))
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)


class EmployeeShiftAssignment(Record, Base):
    __tablename__ = "employee_shift_assignments"
    __table_args__ = (UniqueConstraint("employee_id", "shift_id"),)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), index=True)
    shift_id: Mapped[str] = mapped_column(ForeignKey("work_shifts.id", ondelete="CASCADE"), index=True)
    effective_from: Mapped[datetime] = mapped_column(Timestamp)
    effective_to: Mapped[datetime | None] = mapped_column(Timestamp)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)


class AttendanceRegularization(Record, Base):
    __tablename__ = "attendance_regularizations"
    attendance_id: Mapped[str] = mapped_column(ForeignKey("attendance_records.id", ondelete="CASCADE"), index=True)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), index=True)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    requested_status: Mapped[str] = mapped_column(String(30))
    requested_hours: Mapped[float] = mapped_column(Float, default=0)
    reason: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(30), default="PENDING", index=True)
    decided_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    decision_note: Mapped[str] = mapped_column(Text, default="")


class WorkforceMonitoringPolicy(Record, Base):
    """Tenant policy for visible, consent-based workforce signals."""

    __tablename__ = "workforce_monitoring_policies"
    __table_args__ = (UniqueConstraint("organization_id"),)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(30), default="DRAFT", index=True)
    collection_mode: Mapped[str] = mapped_column(String(30), default="ATTENDANCE_ONLY")
    consent_required: Mapped[bool] = mapped_column(Boolean, default=True)
    idle_threshold_minutes: Mapped[int] = mapped_column(Integer, default=15)
    retention_days: Mapped[int] = mapped_column(Integer, default=90)
    allowed_signals: Mapped[list] = mapped_column(JSON, default=lambda: ["attendance", "work_sessions"])
    prohibited_signals: Mapped[list] = mapped_column(
        JSON, default=lambda: ["passwords", "keystrokes", "clipboard", "private_messages", "screen_capture"]
    )
    published_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    published_at: Mapped[datetime | None] = mapped_column(Timestamp)


class WorkforceDevice(Record, Base):
    __tablename__ = "workforce_devices"
    __table_args__ = (UniqueConstraint("organization_id", "device_key"),)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), index=True)
    device_key: Mapped[str] = mapped_column(String(120))
    name: Mapped[str] = mapped_column(String(160), default="")
    platform: Mapped[str] = mapped_column(String(40), default="unknown")
    agent_version: Mapped[str] = mapped_column(String(40), default="")
    status: Mapped[str] = mapped_column(String(30), default="PENDING_CONSENT", index=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(Timestamp, index=True)


class WorkforceWorkSession(Record, Base):
    __tablename__ = "workforce_work_sessions"
    __table_args__ = (UniqueConstraint("device_id", "client_event_id"),)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), index=True)
    device_id: Mapped[str] = mapped_column(ForeignKey("workforce_devices.id", ondelete="CASCADE"), index=True)
    client_event_id: Mapped[str] = mapped_column(String(120))
    started_at: Mapped[datetime] = mapped_column(Timestamp, index=True)
    ended_at: Mapped[datetime | None] = mapped_column(Timestamp)
    active_minutes: Mapped[int] = mapped_column(Integer, default=0)
    source: Mapped[str] = mapped_column(String(30), default="DESKTOP_AGENT")


class SalaryStructure(Record, Base):
    __tablename__ = "salary_structures"
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), index=True)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    currency: Mapped[str] = mapped_column(String(3), default="INR")
    components: Mapped[dict] = mapped_column(JSON, default=dict)
    effective_from: Mapped[datetime] = mapped_column(Timestamp)
    effective_to: Mapped[datetime | None] = mapped_column(Timestamp)
    status: Mapped[str] = mapped_column(String(30), default="ACTIVE", index=True)


class PayrollAdvance(Record, Base):
    __tablename__ = "payroll_advances"
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), index=True)
    amount: Mapped[float] = mapped_column(Float)
    installments: Mapped[int] = mapped_column(Integer, default=1)
    outstanding: Mapped[float] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(30), default="ACTIVE", index=True)
    note: Mapped[str] = mapped_column(Text, default="")


class PayrollLoan(Record, Base):
    __tablename__ = "payroll_loans"
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), index=True)
    principal: Mapped[float] = mapped_column(Float)
    installments: Mapped[int] = mapped_column(Integer, default=1)
    interest_rate: Mapped[float] = mapped_column(Float, default=0)
    outstanding: Mapped[float] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(30), default="PENDING", index=True)
    note: Mapped[str] = mapped_column(Text, default="")


class PayrollAdjustment(Record, Base):
    __tablename__ = "payroll_adjustments"
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), index=True)
    adjustment_type: Mapped[str] = mapped_column(String(30), index=True)
    amount: Mapped[float] = mapped_column(Float)
    period_year: Mapped[int] = mapped_column(Integer)
    period_month: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(30), default="PENDING", index=True)
    note: Mapped[str] = mapped_column(Text, default="")


class PayrollRun(Record, Base):
    __tablename__ = "payroll_runs"
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    period_start: Mapped[datetime] = mapped_column(Timestamp)
    period_end: Mapped[datetime] = mapped_column(Timestamp)
    status: Mapped[str] = mapped_column(String(30), default="DRAFT", index=True)
    totals: Mapped[dict] = mapped_column(JSON, default=dict)


class PayrollEntry(Record, Base):
    __tablename__ = "payroll_entries"
    __table_args__ = (UniqueConstraint("payroll_run_id", "employee_id"),)
    payroll_run_id: Mapped[str] = mapped_column(ForeignKey("payroll_runs.id", ondelete="CASCADE"), index=True)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), index=True)
    earnings: Mapped[dict] = mapped_column(JSON, default=dict)
    deductions: Mapped[dict] = mapped_column(JSON, default=dict)
    gross: Mapped[float] = mapped_column(Float, default=0)
    net: Mapped[float] = mapped_column(Float, default=0)
    status: Mapped[str] = mapped_column(String(30), default="CALCULATED")


class PerformanceCycle(Record, Base):
    __tablename__ = "performance_cycles"
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    starts_at: Mapped[datetime] = mapped_column(Timestamp)
    ends_at: Mapped[datetime] = mapped_column(Timestamp)
    status: Mapped[str] = mapped_column(String(30), default="DRAFT", index=True)


class PerformanceReview(Record, Base):
    __tablename__ = "performance_reviews"
    cycle_id: Mapped[str] = mapped_column(ForeignKey("performance_cycles.id", ondelete="CASCADE"), index=True)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), index=True)
    reviewer_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    goals: Mapped[dict] = mapped_column(JSON, default=dict)
    rating: Mapped[float | None] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(30), default="DRAFT", index=True)


class ExitCase(Record, Base):
    __tablename__ = "exit_cases"
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), index=True)
    reason: Mapped[str] = mapped_column(Text, default="")
    requested_at: Mapped[datetime] = mapped_column(Timestamp)
    last_working_day: Mapped[datetime | None] = mapped_column(Timestamp)
    status: Mapped[str] = mapped_column(String(30), default="REQUESTED", index=True)
    checklist: Mapped[dict] = mapped_column(JSON, default=dict)
    settlement: Mapped[dict] = mapped_column(JSON, default=dict)


class AdminScope(Record, Base):
    __tablename__ = "admin_scopes"
    __table_args__ = (UniqueConstraint("admin_user_id", "scope_type", "scope_id"),)
    admin_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    scope_type: Mapped[str] = mapped_column(String(30), index=True)
    scope_id: Mapped[str] = mapped_column(String(36), index=True)


class User(Record, Base):
    __tablename__ = "users"
    email: Mapped[str] = mapped_column(String(254), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(255))
    account_type: Mapped[str] = mapped_column(String(20), default="candidate")
    account_status: Mapped[str] = mapped_column(String(40), default="REGISTERED", index=True)
    account_status_reason: Mapped[str] = mapped_column(String(500), default="")
    candidate_status: Mapped[str] = mapped_column(String(40), default="REGISTERED", index=True)
    employee_status: Mapped[str] = mapped_column(String(30), default="NOT_EMPLOYEE", index=True)
    agency_status: Mapped[str] = mapped_column(String(30), default="NOT_APPLICABLE")
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    primary_role_id: Mapped[str | None] = mapped_column(ForeignKey("system_roles.id", ondelete="SET NULL"), index=True)
    organization_id: Mapped[str | None] = mapped_column(ForeignKey("organizations.id", ondelete="SET NULL"), index=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_login_at: Mapped[datetime | None] = mapped_column(Timestamp, index=True)
    login_failure_count: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(Timestamp, index=True)
    consent_status: Mapped[str] = mapped_column(String(30), default="PENDING")
    retention_status: Mapped[str] = mapped_column(String(30), default="ACTIVE")


class Agency(Record, Base):
    __tablename__ = "agencies"
    __table_args__ = (UniqueConstraint("owner_user_id"),)
    owner_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(30), default="PENDING", index=True)
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    review_reason: Mapped[str] = mapped_column(String(500), default="")
    next_review_at: Mapped[datetime | None] = mapped_column(Timestamp, index=True)
    contact_email: Mapped[str] = mapped_column(String(254), default="")
    contact_phone: Mapped[str] = mapped_column(String(40), default="")
    website: Mapped[str] = mapped_column(String(500), default="")
    verification_info: Mapped[dict] = mapped_column(JSON, default=dict)


class AgencyMember(Record, Base):
    __tablename__ = "agency_members"
    __table_args__ = (UniqueConstraint("agency_id", "user_id"),)
    agency_id: Mapped[str | None] = mapped_column(
        ForeignKey("agencies.id", ondelete="SET NULL"), index=True, nullable=True
    )
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    # Human-readable agency permission level. `role_id` is retained for the
    # platform RBAC layer; agency workflow authorization uses this scoped role.
    role: Mapped[str] = mapped_column(String(30), default="RECRUITER", server_default="RECRUITER")
    role_id: Mapped[str | None] = mapped_column(
        ForeignKey("system_roles.id", ondelete="SET NULL"), index=True, nullable=True
    )
    scope_type: Mapped[str] = mapped_column(String(30), default="AGENCY", server_default="AGENCY")
    scope_ids: Mapped[list] = mapped_column(JSON, default=list)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Session(Owned, Base):
    __tablename__ = "sessions"
    csrf: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(Timestamp)
    last_activity_at: Mapped[datetime | None] = mapped_column(Timestamp, index=True)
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
    deleted_at: Mapped[datetime | None] = mapped_column(Timestamp, index=True)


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


class UniversalIndustry(Record, Base):
    __tablename__ = "universal_industries"
    __table_args__ = (UniqueConstraint("code"), UniqueConstraint("normalized_name"))
    code: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(160))
    normalized_name: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text, default="")
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)


class UniversalJobFamily(Record, Base):
    __tablename__ = "universal_job_families"
    __table_args__ = (UniqueConstraint("industry_id", "normalized_name"),)
    industry_id: Mapped[str] = mapped_column(ForeignKey("universal_industries.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(String(60))
    name: Mapped[str] = mapped_column(String(160))
    normalized_name: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text, default="")
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)


class UniversalJobRole(Record, Base):
    __tablename__ = "universal_job_roles"
    __table_args__ = (
        UniqueConstraint("normalized_title"),
        Index("ix_universal_roles_family_active", "family_id", "active"),
    )
    family_id: Mapped[str] = mapped_column(ForeignKey("universal_job_families.id", ondelete="RESTRICT"), index=True)
    canonical_title: Mapped[str] = mapped_column(String(200))
    normalized_title: Mapped[str] = mapped_column(String(200))
    slug: Mapped[str] = mapped_column(String(220), unique=True)
    description_template: Mapped[str] = mapped_column(Text, default="")
    required_skills: Mapped[list] = mapped_column(JSON, default=list)
    optional_skills: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(30), default="ACTIVE", index=True)
    source: Mapped[str] = mapped_column(String(40), default="seed")
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)


class UniversalJobRoleAlias(Record, Base):
    __tablename__ = "universal_job_role_aliases"
    __table_args__ = (UniqueConstraint("normalized_alias"), Index("ix_universal_role_alias_role", "role_id"))
    role_id: Mapped[str] = mapped_column(ForeignKey("universal_job_roles.id", ondelete="CASCADE"), index=True)
    alias: Mapped[str] = mapped_column(String(200))
    normalized_alias: Mapped[str] = mapped_column(String(200))
    source: Mapped[str] = mapped_column(String(40), default="seed")


class UniversalJobRoleVersion(Record, Base):
    __tablename__ = "universal_job_role_versions"
    __table_args__ = (UniqueConstraint("role_id", "version_number"),)
    role_id: Mapped[str] = mapped_column(ForeignKey("universal_job_roles.id", ondelete="CASCADE"), index=True)
    version_number: Mapped[int] = mapped_column(Integer)
    description_template: Mapped[str] = mapped_column(Text, default="")
    snapshot: Mapped[dict] = mapped_column(JSON, default=dict)
    source: Mapped[str] = mapped_column(String(40), default="seed")
    created_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)


class UniversalSubjectCategory(Record, Base):
    __tablename__ = "universal_subject_categories"
    __table_args__ = (UniqueConstraint("normalized_name"),)
    code: Mapped[str] = mapped_column(String(60), unique=True)
    name: Mapped[str] = mapped_column(String(160))
    normalized_name: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text, default="")
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)


class UniversalSubject(Record, Base):
    __tablename__ = "universal_subjects"
    __table_args__ = (
        UniqueConstraint("normalized_name"),
        Index("ix_universal_subject_category_active", "category_id", "active"),
    )
    category_id: Mapped[str] = mapped_column(
        ForeignKey("universal_subject_categories.id", ondelete="RESTRICT"), index=True
    )
    code: Mapped[str] = mapped_column(String(80), unique=True)
    name: Mapped[str] = mapped_column(String(160))
    normalized_name: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text, default="")
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)


class UniversalSubjectTopic(Record, Base):
    __tablename__ = "universal_subject_topics"
    __table_args__ = (UniqueConstraint("subject_id", "normalized_name"),)
    subject_id: Mapped[str] = mapped_column(ForeignKey("universal_subjects.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    normalized_name: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text, default="")
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)


class UniversalSubjectSubtopic(Record, Base):
    __tablename__ = "universal_subject_subtopics"
    __table_args__ = (UniqueConstraint("topic_id", "normalized_name"),)
    topic_id: Mapped[str] = mapped_column(ForeignKey("universal_subject_topics.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    normalized_name: Mapped[str] = mapped_column(String(160))
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)


class UniversalSkill(Record, Base):
    __tablename__ = "universal_skills"
    __table_args__ = (UniqueConstraint("normalized_name"),)
    subject_id: Mapped[str | None] = mapped_column(ForeignKey("universal_subjects.id", ondelete="SET NULL"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    normalized_name: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text, default="")
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)


class UniversalSkillAlias(Record, Base):
    __tablename__ = "universal_skill_aliases"
    __table_args__ = (UniqueConstraint("normalized_alias"),)
    skill_id: Mapped[str] = mapped_column(ForeignKey("universal_skills.id", ondelete="CASCADE"), index=True)
    alias: Mapped[str] = mapped_column(String(160))
    normalized_alias: Mapped[str] = mapped_column(String(160))


class UniversalExperienceLevel(Record, Base):
    __tablename__ = "universal_experience_levels"
    __table_args__ = (UniqueConstraint("code"), UniqueConstraint("sort_order"))
    code: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(100))
    sort_order: Mapped[int] = mapped_column(Integer)
    min_years: Mapped[float | None] = mapped_column(Float)
    max_years: Mapped[float | None] = mapped_column(Float)
    expectations: Mapped[dict] = mapped_column(JSON, default=dict)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)


class UniversalRoleSubjectMapping(Record, Base):
    __tablename__ = "universal_role_subject_mappings"
    __table_args__ = (UniqueConstraint("role_id", "subject_id"), Index("ix_role_subject_mapping_type", "mapping_type"))
    role_id: Mapped[str] = mapped_column(ForeignKey("universal_job_roles.id", ondelete="CASCADE"), index=True)
    subject_id: Mapped[str] = mapped_column(ForeignKey("universal_subjects.id", ondelete="CASCADE"), index=True)
    mapping_type: Mapped[str] = mapped_column(String(20), default="CORE")
    weight: Mapped[float] = mapped_column(Float, default=1)
    topics: Mapped[list] = mapped_column(JSON, default=list)
    practical_categories: Mapped[list] = mapped_column(JSON, default=list)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)


class UniversalRoleSkillMapping(Record, Base):
    __tablename__ = "universal_role_skill_mappings"
    __table_args__ = (UniqueConstraint("role_id", "skill_id"),)
    role_id: Mapped[str] = mapped_column(ForeignKey("universal_job_roles.id", ondelete="CASCADE"), index=True)
    skill_id: Mapped[str] = mapped_column(ForeignKey("universal_skills.id", ondelete="CASCADE"), index=True)
    required: Mapped[bool] = mapped_column(Boolean, default=True)
    proficiency: Mapped[str] = mapped_column(String(40), default="WORKING")
    weight: Mapped[float] = mapped_column(Float, default=1)


class UniversalRoleExperienceMapping(Record, Base):
    __tablename__ = "universal_role_experience_mappings"
    __table_args__ = (UniqueConstraint("role_id", "experience_level_id"),)
    role_id: Mapped[str] = mapped_column(ForeignKey("universal_job_roles.id", ondelete="CASCADE"), index=True)
    experience_level_id: Mapped[str] = mapped_column(
        ForeignKey("universal_experience_levels.id", ondelete="CASCADE"), index=True
    )
    expectations: Mapped[dict] = mapped_column(JSON, default=dict)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)


class UniversalRoleCompetency(Record, Base):
    __tablename__ = "universal_role_competencies"
    __table_args__ = (UniqueConstraint("role_id", "normalized_name"),)
    role_id: Mapped[str] = mapped_column(ForeignKey("universal_job_roles.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    normalized_name: Mapped[str] = mapped_column(String(160))
    category: Mapped[str] = mapped_column(String(50), default="ROLE")
    rubric: Mapped[dict] = mapped_column(JSON, default=dict)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)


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
    universal_role_id: Mapped[str | None] = mapped_column(
        ForeignKey("universal_job_roles.id", ondelete="SET NULL"), index=True, nullable=True
    )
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
    organization_id: Mapped[str | None] = mapped_column(ForeignKey("organizations.id", ondelete="SET NULL"), index=True)
    lifecycle_status: Mapped[str] = mapped_column(String(30), default="DRAFT", server_default="DRAFT", index=True)
    # Company-owned jobs explicitly declare whether sourcing may come from the
    # company, an agency, or both.  Agency-created jobs retain the same field
    # for a consistent public projection, but company/agency sharing enforces
    # this value at the boundary.
    hiring_mode: Mapped[str] = mapped_column(
        String(30), default="DIRECT_AND_AGENCY", server_default="DIRECT_AND_AGENCY", index=True
    )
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
    # Approval workflow fields
    submitted_for_review_at: Mapped[datetime | None] = mapped_column(Timestamp)
    reviewed_at: Mapped[datetime | None] = mapped_column(Timestamp)
    reviewed_by: Mapped[str | None] = mapped_column(String(36))
    review_notes: Mapped[str] = mapped_column(Text, default="")
    # Expiry handling
    expires_at: Mapped[datetime | None] = mapped_column(Timestamp, index=True)
    auto_expire_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    expiry_notified: Mapped[bool] = mapped_column(Boolean, default=False)


class AgencyJobShare(Record, Base):
    """An explicit, revocable company authorization for one agency and job."""

    __tablename__ = "agency_job_shares"
    __table_args__ = (
        UniqueConstraint("job_id", "agency_id"),
        Index("ix_agency_job_shares_agency_status", "agency_id", "status"),
        Index("ix_agency_job_shares_job_status", "job_id", "status"),
    )
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    agency_id: Mapped[str] = mapped_column(ForeignKey("agencies.id", ondelete="CASCADE"), index=True)
    contract_id: Mapped[str] = mapped_column(ForeignKey("client_contracts.id", ondelete="RESTRICT"), index=True)
    shared_by_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    accepted_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="PENDING", server_default="PENDING", index=True)
    permissions: Mapped[dict] = mapped_column(JSON, default=dict)
    max_submissions: Mapped[int | None] = mapped_column(Integer)
    submission_deadline: Mapped[datetime | None] = mapped_column(Timestamp, index=True)
    accepted_at: Mapped[datetime | None] = mapped_column(Timestamp)
    revoked_at: Mapped[datetime | None] = mapped_column(Timestamp)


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
    visibility: Mapped[str] = mapped_column(String(30), default="COMPANY", server_default="COMPANY")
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
    match_score: Mapped[float | None] = mapped_column(Float)
    match_decision: Mapped[str | None] = mapped_column(String(40), index=True)
    match_snapshot: Mapped[dict] = mapped_column(JSON, default=dict)
    matched_job_version: Mapped[int | None] = mapped_column(Integer)
    review_due_at: Mapped[datetime | None] = mapped_column(Timestamp, index=True)
    applied_at: Mapped[datetime | None] = mapped_column(Timestamp)
    source_type: Mapped[str] = mapped_column(String(20), default="DIRECT", index=True)
    submitted_by: Mapped[str] = mapped_column(String(30), default="candidate")
    current_owner: Mapped[str] = mapped_column(String(20), default="candidate", index=True)
    candidate_consent: Mapped[str] = mapped_column(String(20), default="NOT_REQUIRED")


class ApplicationEvent(Owned, Base):
    __tablename__ = "application_events"
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(40))
    note: Mapped[str] = mapped_column(Text)


class CandidateShareConsent(Record, Base):
    """Explicit candidate authorization for an agency/company share."""

    __tablename__ = "candidate_share_consents"
    __table_args__ = (
        UniqueConstraint("candidate_user_id", "application_id", "target_type", "target_id"),
        Index("ix_candidate_share_candidate_status", "candidate_user_id", "status"),
    )
    candidate_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), index=True)
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    target_type: Mapped[str] = mapped_column(String(20))
    target_id: Mapped[str] = mapped_column(String(36))
    organization_id: Mapped[str | None] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    agency_id: Mapped[str | None] = mapped_column(ForeignKey("agencies.id", ondelete="CASCADE"), index=True)
    recruiter_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    resume_id: Mapped[str | None] = mapped_column(ForeignKey("resumes.id", ondelete="SET NULL"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="GRANTED", index=True)
    scope: Mapped[dict] = mapped_column(JSON, default=dict)
    consent_types: Mapped[list] = mapped_column(JSON, default=list)
    consent_method: Mapped[str] = mapped_column(String(40), default="candidate_portal")
    consent_version: Mapped[str] = mapped_column(String(30), default="v1")
    expires_at: Mapped[datetime | None] = mapped_column(Timestamp, index=True)
    granted_at: Mapped[datetime | None] = mapped_column(Timestamp)
    revoked_at: Mapped[datetime | None] = mapped_column(Timestamp)
    revoked_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class ApplicationDecision(Record, Base):
    __tablename__ = "application_decisions"
    __table_args__ = (Index("ix_application_decisions_application_created", "application_id", "created_at"),)
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"))
    actor_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    from_status: Mapped[str] = mapped_column(String(40))
    to_status: Mapped[str] = mapped_column(String(40))
    reason: Mapped[str] = mapped_column(Text, default="")


class Offer(Record, Base):
    __tablename__ = "application_offers"
    __table_args__ = (UniqueConstraint("application_id"),)
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), index=True)
    # Company-owned jobs do not have an agency; the migration makes this FK nullable.
    agency_id: Mapped[str | None] = mapped_column(
        ForeignKey("agencies.id", ondelete="CASCADE"), nullable=True, index=True
    )
    created_by_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    title: Mapped[str] = mapped_column(String(160))
    salary: Mapped[float | None] = mapped_column(Float)
    currency: Mapped[str] = mapped_column(String(3), default="INR")
    start_date: Mapped[datetime | None] = mapped_column(Timestamp)
    expires_at: Mapped[datetime | None] = mapped_column(Timestamp)
    terms: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(30), default="SENT", index=True)
    response_note: Mapped[str] = mapped_column(Text, default="")
    approval_status: Mapped[str] = mapped_column(String(30), default="APPROVED", index=True)
    approval_history: Mapped[list] = mapped_column(JSON, default=list)
    sent_at: Mapped[datetime | None] = mapped_column(Timestamp)


class OfferApproval(Record, Base):
    """Organization-scoped approval evidence for a company-owned offer."""

    __tablename__ = "offer_approvals"
    __table_args__ = (
        UniqueConstraint("offer_id", "stage"),
        Index("ix_offer_approvals_org_status", "organization_id", "status"),
    )
    offer_id: Mapped[str] = mapped_column(ForeignKey("application_offers.id", ondelete="CASCADE"), index=True)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    stage: Mapped[str] = mapped_column(String(40), index=True)
    status: Mapped[str] = mapped_column(String(30), default="PENDING", index=True)
    requested_by: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    approver_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    note: Mapped[str] = mapped_column(Text, default="")
    decided_at: Mapped[datetime | None] = mapped_column(Timestamp)


class CandidateTag(Record, Base):
    """Tags for categorizing candidates."""

    __tablename__ = "candidate_tags"
    __table_args__ = (UniqueConstraint("candidate_user_id", "tag"),)
    candidate_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    tag: Mapped[str] = mapped_column(String(50), index=True)
    color: Mapped[str] = mapped_column(String(20), default="#3b82f6")
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class CandidateRating(Record, Base):
    """Ratings for candidates by recruiters/agencies."""

    __tablename__ = "candidate_ratings"
    __table_args__ = (UniqueConstraint("candidate_user_id", "rater_user_id", "application_id"),)
    candidate_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    rater_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    application_id: Mapped[str | None] = mapped_column(ForeignKey("applications.id", ondelete="SET NULL"), index=True)
    rating: Mapped[int] = mapped_column(Integer)  # 1-5 stars
    feedback: Mapped[str] = mapped_column(Text, default="")
    strengths: Mapped[str] = mapped_column(Text, default="")
    weaknesses: Mapped[str] = mapped_column(Text, default="")


class CandidateDocument(Record, Base):
    """Documents attached to candidates (certificates, portfolios, etc.)."""

    __tablename__ = "candidate_documents"
    candidate_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    file_type: Mapped[str] = mapped_column(String(50))
    storage_key: Mapped[str] = mapped_column(String(64))
    uploaded_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class ClientContract(Record, Base):
    """Contracts with client companies."""

    __tablename__ = "client_contracts"
    client_organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    agency_id: Mapped[str] = mapped_column(ForeignKey("agencies.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    contract_type: Mapped[str] = mapped_column(String(50))  # retainer, contingency, exclusive, etc.
    status: Mapped[str] = mapped_column(String(30), default="DRAFT", index=True)  # DRAFT, ACTIVE, EXPIRED, TERMINATED
    start_date: Mapped[datetime] = mapped_column(Timestamp)
    end_date: Mapped[datetime | None] = mapped_column(Timestamp)
    value: Mapped[float | None] = mapped_column(Float)
    currency: Mapped[str] = mapped_column(String(3), default="INR")
    terms: Mapped[str] = mapped_column(Text, default="")
    storage_key: Mapped[str | None] = mapped_column(String(64))
    contract_number: Mapped[str] = mapped_column(String(80), default="")
    fee_type: Mapped[str] = mapped_column(String(30), default="PERCENTAGE")
    fee_percentage: Mapped[float | None] = mapped_column(Float)
    fixed_placement_fee: Mapped[float | None] = mapped_column(Float)
    replacement_period_days: Mapped[int] = mapped_column(Integer, default=90)
    payment_terms: Mapped[str] = mapped_column(String(120), default="30 days")
    candidate_ownership_days: Mapped[int] = mapped_column(Integer, default=180)
    submission_limit: Mapped[int | None] = mapped_column(Integer)
    covered_industries: Mapped[list] = mapped_column(JSON, default=list)
    covered_locations: Mapped[list] = mapped_column(JSON, default=list)
    covered_job_types: Mapped[list] = mapped_column(JSON, default=list)
    confidentiality_terms: Mapped[str] = mapped_column(Text, default="")
    data_processing_terms: Mapped[str] = mapped_column(Text, default="")
    contact_persons: Mapped[list] = mapped_column(JSON, default=list)
    approval_history: Mapped[list] = mapped_column(JSON, default=list)
    current_version: Mapped[int] = mapped_column(Integer, default=1)


class ClientContractVersion(Record, Base):
    """Immutable commercial snapshot requiring explicit counterparty approval."""

    __tablename__ = "client_contract_versions"
    __table_args__ = (
        UniqueConstraint("contract_id", "version_number"),
        Index("ix_client_contract_versions_contract_status", "contract_id", "status"),
    )
    contract_id: Mapped[str] = mapped_column(ForeignKey("client_contracts.id", ondelete="CASCADE"), index=True)
    version_number: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(30), default="DRAFT", index=True)
    snapshot: Mapped[dict] = mapped_column(JSON, default=dict)
    change_note: Mapped[str] = mapped_column(Text, default="")
    created_by_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    approved_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    approved_at: Mapped[datetime | None] = mapped_column(Timestamp)
    effective_at: Mapped[datetime | None] = mapped_column(Timestamp)
    superseded_at: Mapped[datetime | None] = mapped_column(Timestamp)


class AgencyCandidate(Record, Base):
    """Agency-owned sourcing record, separate from a company application."""

    __tablename__ = "agency_candidates"
    __table_args__ = (
        UniqueConstraint("agency_id", "candidate_user_id"),
        Index("ix_agency_candidates_agency_stage", "agency_id", "stage"),
    )
    agency_id: Mapped[str] = mapped_column(ForeignKey("agencies.id", ondelete="CASCADE"), index=True)
    candidate_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    recruiter_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    source_type: Mapped[str] = mapped_column(String(40), default="REFERRAL")
    source_detail: Mapped[str] = mapped_column(String(500), default="")
    stage: Mapped[str] = mapped_column(String(40), default="PROSPECT", index=True)
    interest_status: Mapped[str] = mapped_column(String(30), default="UNKNOWN")
    consent_status: Mapped[str] = mapped_column(String(30), default="NOT_REQUESTED")
    discovered_at: Mapped[datetime] = mapped_column(Timestamp, default=utcnow)
    contacted_at: Mapped[datetime | None] = mapped_column(Timestamp)
    contact_method: Mapped[str] = mapped_column(String(40), default="PLATFORM")
    jobs_discussed: Mapped[list] = mapped_column(JSON, default=list)
    resume_id: Mapped[str | None] = mapped_column(ForeignKey("resumes.id", ondelete="SET NULL"), index=True)
    skills: Mapped[list] = mapped_column(JSON, default=list)
    availability: Mapped[str] = mapped_column(String(120), default="")
    salary_expectation: Mapped[float | None] = mapped_column(Float)
    notice_period: Mapped[str] = mapped_column(String(80), default="")
    location: Mapped[str] = mapped_column(String(160), default="")
    work_authorization: Mapped[str] = mapped_column(String(120), default="")
    communication_history: Mapped[list] = mapped_column(JSON, default=list)
    notes: Mapped[str] = mapped_column(Text, default="")


class AgencyConsentRequest(Record, Base):
    """A candidate-facing request to authorize agency representation for one job."""

    __tablename__ = "agency_consent_requests"
    __table_args__ = (Index("ix_agency_consent_requests_candidate_status", "candidate_user_id", "status"),)
    agency_id: Mapped[str] = mapped_column(ForeignKey("agencies.id", ondelete="CASCADE"), index=True)
    recruiter_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    candidate_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    company_organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    role_id: Mapped[str] = mapped_column(ForeignKey("job_roles.id", ondelete="CASCADE"), index=True)
    resume_id: Mapped[str | None] = mapped_column(ForeignKey("resumes.id", ondelete="SET NULL"), index=True)
    status: Mapped[str] = mapped_column(String(30), default="REQUESTED", index=True)
    requested_message: Mapped[str] = mapped_column(Text, default="")
    response_note: Mapped[str] = mapped_column(Text, default="")
    consent_types: Mapped[list] = mapped_column(JSON, default=list)
    scope: Mapped[dict] = mapped_column(JSON, default=dict)
    consent_id: Mapped[str | None] = mapped_column(ForeignKey("candidate_share_consents.id", ondelete="SET NULL"))
    responded_at: Mapped[datetime | None] = mapped_column(Timestamp)


class AgencyCandidateSubmission(Record, Base):
    """Formal, immutable-ish submission envelope around an application."""

    __tablename__ = "agency_candidate_submissions"
    __table_args__ = (
        UniqueConstraint("application_id"),
        Index("ix_agency_submissions_agency_status", "agency_id", "status"),
    )
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), index=True)
    candidate_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    agency_id: Mapped[str] = mapped_column(ForeignKey("agencies.id", ondelete="CASCADE"), index=True)
    recruiter_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    company_organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    resume_id: Mapped[str | None] = mapped_column(ForeignKey("resumes.id", ondelete="SET NULL"), index=True)
    consent_id: Mapped[str | None] = mapped_column(ForeignKey("candidate_share_consents.id", ondelete="SET NULL"))
    candidate_summary: Mapped[str] = mapped_column(Text, default="")
    salary_expectation: Mapped[float | None] = mapped_column(Float)
    notice_period: Mapped[str] = mapped_column(String(80), default="")
    availability: Mapped[str] = mapped_column(String(120), default="")
    recruiter_notes: Mapped[str] = mapped_column(Text, default="")
    company_visibility: Mapped[dict] = mapped_column(JSON, default=dict)
    fee_terms: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(40), default="SUBMITTED", index=True)
    duplicate_status: Mapped[str] = mapped_column(String(40), default="NEW_CANDIDATE")
    duplicate_note: Mapped[str] = mapped_column(Text, default="")
    submitted_at: Mapped[datetime | None] = mapped_column(Timestamp, index=True)
    company_received_at: Mapped[datetime | None] = mapped_column(Timestamp)
    company_decision_at: Mapped[datetime | None] = mapped_column(Timestamp)
    handover_state: Mapped[str] = mapped_column(String(40), default="CANDIDATE_SUBMITTED", index=True)


class AgencyPlacement(Record, Base):
    """Placement, handover, fee, replacement-period and dispute record."""

    __tablename__ = "agency_placements"
    __table_args__ = (
        UniqueConstraint("submission_id"),
        Index("ix_agency_placements_agency_status", "agency_id", "status"),
    )
    submission_id: Mapped[str] = mapped_column(
        ForeignKey("agency_candidate_submissions.id", ondelete="CASCADE"), index=True
    )
    agency_id: Mapped[str] = mapped_column(ForeignKey("agencies.id", ondelete="CASCADE"), index=True)
    company_organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    candidate_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(40), default="HANDOVER_PENDING", index=True)
    joining_date: Mapped[datetime | None] = mapped_column(Timestamp)
    placement_confirmed_at: Mapped[datetime | None] = mapped_column(Timestamp)
    replacement_period_days: Mapped[int] = mapped_column(Integer, default=90)
    replacement_period_end: Mapped[datetime | None] = mapped_column(Timestamp, index=True)
    fee_status: Mapped[str] = mapped_column(String(30), default="NOT_ELIGIBLE", index=True)
    fee_amount: Mapped[float | None] = mapped_column(Float)
    fee_currency: Mapped[str] = mapped_column(String(3), default="INR")
    invoice_status: Mapped[str] = mapped_column(String(30), default="NOT_INVOICED")
    dispute_status: Mapped[str] = mapped_column(String(30), default="NONE")
    dispute_note: Mapped[str] = mapped_column(Text, default="")
    credit_amount: Mapped[float | None] = mapped_column(Float)
    handover_checklist: Mapped[dict] = mapped_column(JSON, default=dict)


class AgencyInvoice(Record, Base):
    """Local agency placement invoice with provider-neutral payment evidence."""

    __tablename__ = "agency_invoices"
    __table_args__ = (
        UniqueConstraint("placement_id"),
        UniqueConstraint("invoice_number"),
        Index("ix_agency_invoices_agency_status", "agency_id", "status"),
        Index("ix_agency_invoices_company_status", "company_organization_id", "status"),
    )
    placement_id: Mapped[str] = mapped_column(ForeignKey("agency_placements.id", ondelete="CASCADE"), index=True)
    contract_id: Mapped[str] = mapped_column(ForeignKey("client_contracts.id", ondelete="RESTRICT"), index=True)
    agency_id: Mapped[str] = mapped_column(ForeignKey("agencies.id", ondelete="CASCADE"), index=True)
    company_organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    invoice_number: Mapped[str] = mapped_column(String(80), unique=True)
    status: Mapped[str] = mapped_column(String(30), default="DRAFT", index=True)
    subtotal: Mapped[float] = mapped_column(Float, default=0)
    tax_rate: Mapped[float] = mapped_column(Float, default=0)
    tax_amount: Mapped[float] = mapped_column(Float, default=0)
    total_amount: Mapped[float] = mapped_column(Float, default=0)
    currency: Mapped[str] = mapped_column(String(3), default="INR")
    issue_date: Mapped[datetime] = mapped_column(Timestamp, default=utcnow)
    due_date: Mapped[datetime] = mapped_column(Timestamp)
    line_items: Mapped[list] = mapped_column(JSON, default=list)
    provider: Mapped[str] = mapped_column(String(40), default="local")
    provider_invoice_id: Mapped[str | None] = mapped_column(String(160))
    payment_events: Mapped[list] = mapped_column(JSON, default=list)
    credit_amount: Mapped[float] = mapped_column(Float, default=0)
    refund_amount: Mapped[float] = mapped_column(Float, default=0)
    notes: Mapped[str] = mapped_column(Text, default="")


class AgencyAssignment(Record, Base):
    """Scoped recruiter assignment awaiting manager approval."""

    __tablename__ = "agency_assignments"
    __table_args__ = (
        UniqueConstraint("agency_id", "recruiter_user_id", "job_id", "candidate_user_id"),
        Index("ix_agency_assignments_recruiter_status", "recruiter_user_id", "status"),
        Index("ix_agency_assignments_job_status", "job_id", "status"),
    )
    agency_id: Mapped[str] = mapped_column(ForeignKey("agencies.id", ondelete="CASCADE"), index=True)
    recruiter_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    client_organization_id: Mapped[str | None] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    job_id: Mapped[str | None] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    candidate_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    scope_type: Mapped[str] = mapped_column(String(30), default="JOB")
    scope_ids: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(30), default="PENDING", index=True)
    assigned_by_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    approved_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    note: Mapped[str] = mapped_column(Text, default="")
    approved_at: Mapped[datetime | None] = mapped_column(Timestamp)
    revoked_at: Mapped[datetime | None] = mapped_column(Timestamp)


class EntityRelationship(Record, Base):
    """Auditable, scoped edge between two Candidora domain entities.

    Domain records keep their typed foreign keys for referential integrity. This
    ledger is the cross-module projection used when a relationship spans more
    than one bounded context (for example candidate -> agency -> company).
    Endpoint identifiers stay scalar because the supported entity types are
    intentionally extensible; the owning tenant, agency, actor and consent
    references remain typed foreign keys.
    """

    __tablename__ = "entity_relationships"
    __table_args__ = (
        UniqueConstraint("dedupe_key"),
        Index("ix_entity_relationships_subject", "subject_type", "subject_id", "status"),
        Index("ix_entity_relationships_target", "target_type", "target_id", "status"),
        Index("ix_entity_relationships_scope", "scope_type", "scope_id", "status"),
        Index("ix_entity_relationships_tenant_status", "organization_id", "agency_id", "status"),
    )
    organization_id: Mapped[str | None] = mapped_column(ForeignKey("organizations.id", ondelete="SET NULL"), index=True)
    agency_id: Mapped[str | None] = mapped_column(ForeignKey("agencies.id", ondelete="SET NULL"), index=True)
    subject_type: Mapped[str] = mapped_column(String(40), index=True)
    subject_id: Mapped[str] = mapped_column(String(36), index=True)
    relationship_type: Mapped[str] = mapped_column(String(60), index=True)
    target_type: Mapped[str] = mapped_column(String(40), index=True)
    target_id: Mapped[str] = mapped_column(String(36), index=True)
    scope_type: Mapped[str | None] = mapped_column(String(40), index=True)
    scope_id: Mapped[str | None] = mapped_column(String(36), index=True)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", index=True)
    source_type: Mapped[str] = mapped_column(String(40), default="USER_ACTION")
    source_id: Mapped[str | None] = mapped_column(String(36), index=True)
    consent_id: Mapped[str | None] = mapped_column(
        ForeignKey("candidate_share_consents.id", ondelete="SET NULL"), index=True
    )
    created_by_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    revoked_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    valid_from: Mapped[datetime] = mapped_column(Timestamp, default=utcnow, index=True)
    valid_until: Mapped[datetime | None] = mapped_column(Timestamp, index=True)
    revoked_at: Mapped[datetime | None] = mapped_column(Timestamp)
    reason: Mapped[str] = mapped_column(String(1000), default="")
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)
    dedupe_key: Mapped[str | None] = mapped_column(String(128), index=True)


class AgencyScorecard(Record, Base):
    """Structured recruiter/client quality review for an agency submission."""

    __tablename__ = "agency_scorecards"
    __table_args__ = (
        UniqueConstraint("submission_id", "reviewer_user_id"),
        Index("ix_agency_scorecards_agency_created", "agency_id", "created_at"),
    )
    submission_id: Mapped[str] = mapped_column(
        ForeignKey("agency_candidate_submissions.id", ondelete="CASCADE"), index=True
    )
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), index=True)
    agency_id: Mapped[str] = mapped_column(ForeignKey("agencies.id", ondelete="CASCADE"), index=True)
    company_organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    candidate_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    reviewer_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    reviewer_role: Mapped[str] = mapped_column(String(30), default="COMPANY")
    score: Mapped[float] = mapped_column(Float)
    dimensions: Mapped[dict] = mapped_column(JSON, default=dict)
    feedback: Mapped[str] = mapped_column(Text, default="")
    response_due_at: Mapped[datetime | None] = mapped_column(Timestamp)
    responded_at: Mapped[datetime | None] = mapped_column(Timestamp)


class ClientContact(Record, Base):
    """Additional contacts for client organizations."""

    __tablename__ = "client_contacts"
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    email: Mapped[str] = mapped_column(String(254))
    phone: Mapped[str] = mapped_column(String(40), default="")
    title: Mapped[str] = mapped_column(String(100), default="")
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)
    department: Mapped[str] = mapped_column(String(100), default="")


class ClientBilling(Record, Base):
    """Billing records for client contracts."""

    __tablename__ = "client_billing"
    contract_id: Mapped[str] = mapped_column(ForeignKey("client_contracts.id", ondelete="CASCADE"), index=True)
    invoice_number: Mapped[str] = mapped_column(String(50))
    amount: Mapped[float] = mapped_column(Float)
    currency: Mapped[str] = mapped_column(String(3), default="INR")
    status: Mapped[str] = mapped_column(String(30), default="PENDING", index=True)  # PENDING, PAID, OVERDUE, CANCELLED
    issue_date: Mapped[datetime] = mapped_column(Timestamp)
    due_date: Mapped[datetime] = mapped_column(Timestamp)
    paid_date: Mapped[datetime | None] = mapped_column(Timestamp)
    description: Mapped[str] = mapped_column(Text, default="")


class ClientSLA(Record, Base):
    """Service Level Agreements for client contracts."""

    __tablename__ = "client_slas"
    contract_id: Mapped[str] = mapped_column(ForeignKey("client_contracts.id", ondelete="CASCADE"), index=True)
    metric: Mapped[str] = mapped_column(String(100))  # time_to_submit, time_to_feedback, placement_rate, etc.
    target_value: Mapped[float] = mapped_column(Float)
    unit: Mapped[str] = mapped_column(String(20))  # days, percentage, count
    measurement_period: Mapped[str] = mapped_column(String(30))  # weekly, monthly, quarterly
    penalty: Mapped[str] = mapped_column(Text, default="")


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
    __table_args__ = (
        UniqueConstraint("application_id", "round_id", "attempt", name="uq_interview_sessions_attempt"),
        UniqueConstraint("session_key"),
    )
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


class AssessmentTemplate(Record, Base):
    __tablename__ = "assessment_templates"
    __table_args__ = (UniqueConstraint("code", "version"),)
    code: Mapped[str] = mapped_column(String(80), index=True)
    name: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text, default="")
    version: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(30), default="DRAFT", index=True)
    default_config: Mapped[dict] = mapped_column(JSON, default=dict)
    created_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)


class AssessmentSection(Record, Base):
    __tablename__ = "assessment_sections"
    __table_args__ = (UniqueConstraint("template_id", "section_key"),)
    template_id: Mapped[str] = mapped_column(ForeignKey("assessment_templates.id", ondelete="CASCADE"), index=True)
    section_key: Mapped[str] = mapped_column(String(60))
    name: Mapped[str] = mapped_column(String(160))
    section_type: Mapped[str] = mapped_column(String(40))
    position: Mapped[int] = mapped_column(Integer)
    weight: Mapped[float] = mapped_column(Float, default=0)
    required: Mapped[bool] = mapped_column(Boolean, default=True)
    config: Mapped[dict] = mapped_column(JSON, default=dict)


class AssessmentRoleMapping(Record, Base):
    __tablename__ = "assessment_role_mappings"
    __table_args__ = (UniqueConstraint("template_id", "role_id"),)
    template_id: Mapped[str] = mapped_column(ForeignKey("assessment_templates.id", ondelete="CASCADE"), index=True)
    role_id: Mapped[str] = mapped_column(ForeignKey("universal_job_roles.id", ondelete="CASCADE"), index=True)
    config: Mapped[dict] = mapped_column(JSON, default=dict)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)


class AssessmentDifficultyMapping(Record, Base):
    __tablename__ = "assessment_difficulty_mappings"
    __table_args__ = (UniqueConstraint("template_id", "difficulty_code"),)
    template_id: Mapped[str] = mapped_column(ForeignKey("assessment_templates.id", ondelete="CASCADE"), index=True)
    difficulty_code: Mapped[str] = mapped_column(String(30))
    config: Mapped[dict] = mapped_column(JSON, default=dict)


class AssessmentExperienceMapping(Record, Base):
    __tablename__ = "assessment_experience_mappings"
    __table_args__ = (UniqueConstraint("template_id", "experience_level_id"),)
    template_id: Mapped[str] = mapped_column(ForeignKey("assessment_templates.id", ondelete="CASCADE"), index=True)
    experience_level_id: Mapped[str] = mapped_column(
        ForeignKey("universal_experience_levels.id", ondelete="CASCADE"), index=True
    )
    config: Mapped[dict] = mapped_column(JSON, default=dict)


class AssessmentScoringRule(Record, Base):
    __tablename__ = "assessment_scoring_rules"
    __table_args__ = (UniqueConstraint("template_id", "rule_key"),)
    template_id: Mapped[str] = mapped_column(ForeignKey("assessment_templates.id", ondelete="CASCADE"), index=True)
    section_id: Mapped[str | None] = mapped_column(ForeignKey("assessment_sections.id", ondelete="CASCADE"), index=True)
    rule_key: Mapped[str] = mapped_column(String(80))
    passing_score: Mapped[float] = mapped_column(Float, default=0)
    config: Mapped[dict] = mapped_column(JSON, default=dict)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)


class QuestionType(Record, Base):
    __tablename__ = "question_types"
    __table_args__ = (UniqueConstraint("code"),)
    code: Mapped[str] = mapped_column(String(50))
    name: Mapped[str] = mapped_column(String(120))
    response_mode: Mapped[str] = mapped_column(String(30), default="TEXT")
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)


class QuestionBank(Record, Base):
    __tablename__ = "question_bank"
    __table_args__ = (
        Index(
            "ix_question_bank_rotation", "role_id", "subject_id", "difficulty_code", "experience_level_code", "status"
        ),
        UniqueConstraint("fingerprint"),
        UniqueConstraint("semantic_fingerprint", name="uq_question_bank_semantic_fingerprint"),
    )
    role_id: Mapped[str] = mapped_column(ForeignKey("universal_job_roles.id", ondelete="CASCADE"), index=True)
    subject_id: Mapped[str] = mapped_column(ForeignKey("universal_subjects.id", ondelete="CASCADE"), index=True)
    topic_id: Mapped[str | None] = mapped_column(
        ForeignKey("universal_subject_topics.id", ondelete="SET NULL"), index=True
    )
    question_type_id: Mapped[str] = mapped_column(ForeignKey("question_types.id", ondelete="RESTRICT"), index=True)
    difficulty_code: Mapped[str] = mapped_column(String(30), index=True)
    experience_level_code: Mapped[str] = mapped_column(String(40), index=True)
    prompt: Mapped[str] = mapped_column(Text)
    reference_answer: Mapped[str] = mapped_column(Text, default="")
    explanation: Mapped[str] = mapped_column(Text, default="")
    evaluation_criteria: Mapped[dict] = mapped_column(JSON, default=dict)
    expected_keywords: Mapped[list] = mapped_column(JSON, default=list)
    common_incorrect_answers: Mapped[list] = mapped_column(JSON, default=list)
    scoring_criteria: Mapped[dict] = mapped_column(JSON, default=dict)
    practical_scenario: Mapped[str] = mapped_column(Text, default="")
    time_limit_seconds: Mapped[int] = mapped_column(Integer, default=300)
    marks: Mapped[float] = mapped_column(Float, default=1)
    fingerprint: Mapped[str] = mapped_column(String(64))
    semantic_fingerprint: Mapped[str] = mapped_column(String(128), default="", index=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(30), default="PENDING_VALIDATION", index=True)
    source: Mapped[str] = mapped_column(String(40), default="generated")
    secure_solution: Mapped[dict] = mapped_column(JSON, default=dict)


class QuestionVersion(Record, Base):
    __tablename__ = "question_versions"
    __table_args__ = (UniqueConstraint("question_id", "version"),)
    question_id: Mapped[str] = mapped_column(ForeignKey("question_bank.id", ondelete="CASCADE"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    snapshot: Mapped[dict] = mapped_column(JSON, default=dict)
    change_reason: Mapped[str] = mapped_column(Text, default="")
    created_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)


class QuestionOption(Record, Base):
    __tablename__ = "question_options"
    __table_args__ = (UniqueConstraint("question_id", "position"),)
    question_id: Mapped[str] = mapped_column(ForeignKey("question_bank.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    option_text: Mapped[str] = mapped_column(Text)
    is_correct: Mapped[bool] = mapped_column(Boolean, default=False)


class QuestionFingerprint(Record, Base):
    __tablename__ = "question_fingerprints"
    __table_args__ = (
        UniqueConstraint("fingerprint"),
        UniqueConstraint("question_id"),
        UniqueConstraint("semantic_fingerprint", name="uq_question_fingerprints_semantic_fingerprint"),
    )
    question_id: Mapped[str] = mapped_column(ForeignKey("question_bank.id", ondelete="CASCADE"), index=True)
    fingerprint: Mapped[str] = mapped_column(String(64))
    semantic_fingerprint: Mapped[str] = mapped_column(String(128), default="", index=True)
    similarity_method: Mapped[str] = mapped_column(String(40), default="normalized-sha256")


class QuestionRubric(Record, Base):
    __tablename__ = "question_rubrics"
    __table_args__ = (UniqueConstraint("question_id", "version"),)
    question_id: Mapped[str] = mapped_column(ForeignKey("question_bank.id", ondelete="CASCADE"), index=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    criteria: Mapped[dict] = mapped_column(JSON, default=dict)
    expected_elements: Mapped[list] = mapped_column(JSON, default=list)
    scoring_bands: Mapped[dict] = mapped_column(JSON, default=dict)


class QuestionValidationRecord(Record, Base):
    __tablename__ = "question_validation_records"
    question_id: Mapped[str] = mapped_column(ForeignKey("question_bank.id", ondelete="CASCADE"), index=True)
    validator_type: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(30), index=True)
    score: Mapped[float | None] = mapped_column(Float)
    notes: Mapped[str] = mapped_column(Text, default="")
    validation_data: Mapped[dict] = mapped_column(JSON, default=dict)
    validated_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)


class QuestionApprovalRecord(Record, Base):
    __tablename__ = "question_approval_records"
    question_id: Mapped[str] = mapped_column(ForeignKey("question_bank.id", ondelete="CASCADE"), index=True)
    decision: Mapped[str] = mapped_column(String(30), index=True)
    reason: Mapped[str] = mapped_column(Text, default="")
    approved_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)


class QuestionUsageHistory(Record, Base):
    __tablename__ = "question_usage_history"
    __table_args__ = (Index("ix_question_usage_rotation", "question_id", "role_id", "used_at"),)
    question_id: Mapped[str] = mapped_column(ForeignKey("question_bank.id", ondelete="CASCADE"), index=True)
    role_id: Mapped[str] = mapped_column(ForeignKey("universal_job_roles.id", ondelete="CASCADE"), index=True)
    subject_id: Mapped[str] = mapped_column(ForeignKey("universal_subjects.id", ondelete="CASCADE"), index=True)
    session_id: Mapped[str | None] = mapped_column(ForeignKey("interview_sessions.id", ondelete="SET NULL"), index=True)
    candidate_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    organization_id: Mapped[str | None] = mapped_column(ForeignKey("organizations.id", ondelete="SET NULL"), index=True)
    used_at: Mapped[datetime] = mapped_column(Timestamp, default=utcnow, index=True)
    outcome: Mapped[str] = mapped_column(String(30), default="ASSIGNED")


class QuestionInventoryTarget(Record, Base):
    __tablename__ = "question_inventory_targets"
    __table_args__ = (
        UniqueConstraint("role_id", "subject_id", "difficulty_code"),
        Index("ix_question_inventory_targets_gap", "validated_count", "target_count"),
    )
    role_id: Mapped[str] = mapped_column(ForeignKey("universal_job_roles.id", ondelete="CASCADE"), index=True)
    subject_id: Mapped[str] = mapped_column(ForeignKey("universal_subjects.id", ondelete="CASCADE"), index=True)
    difficulty_code: Mapped[str] = mapped_column(String(30), index=True)
    target_count: Mapped[int] = mapped_column(Integer, default=1000)
    validated_count: Mapped[int] = mapped_column(Integer, default=0)
    reserve_threshold: Mapped[int] = mapped_column(Integer, default=100)
    status: Mapped[str] = mapped_column(String(30), default="DEPLETED", index=True)
    last_replenished_at: Mapped[datetime | None] = mapped_column(Timestamp)


class QuestionGenerationJob(Record, Base):
    __tablename__ = "question_generation_jobs"
    __table_args__ = (Index("ix_question_generation_jobs_status_priority", "status", "priority"),)
    role_id: Mapped[str] = mapped_column(ForeignKey("universal_job_roles.id", ondelete="CASCADE"), index=True)
    subject_id: Mapped[str] = mapped_column(ForeignKey("universal_subjects.id", ondelete="CASCADE"), index=True)
    difficulty_code: Mapped[str] = mapped_column(String(30))
    experience_level_code: Mapped[str] = mapped_column(String(40))
    target_count: Mapped[int] = mapped_column(Integer)
    generated_count: Mapped[int] = mapped_column(Integer, default=0)
    validated_count: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(30), default="QUEUED", index=True)
    priority: Mapped[int] = mapped_column(Integer, default=50)
    provider: Mapped[str] = mapped_column(String(60), default="not-configured")
    error: Mapped[str | None] = mapped_column(Text)


class QuestionGenerationLog(Record, Base):
    __tablename__ = "question_generation_logs"
    generation_job_id: Mapped[str] = mapped_column(
        ForeignKey("question_generation_jobs.id", ondelete="CASCADE"), index=True
    )
    event: Mapped[str] = mapped_column(String(40))
    detail: Mapped[dict] = mapped_column(JSON, default=dict)


class CodingProblem(Record, Base):
    __tablename__ = "coding_problems"
    question_id: Mapped[str] = mapped_column(
        ForeignKey("question_bank.id", ondelete="CASCADE"), unique=True, index=True
    )
    language_options: Mapped[list] = mapped_column(JSON, default=list)
    starter_code: Mapped[dict] = mapped_column(JSON, default=dict)
    reference_solution: Mapped[dict] = mapped_column(JSON, default=dict)
    complexity_expectation: Mapped[dict] = mapped_column(JSON, default=dict)
    sandbox_policy: Mapped[dict] = mapped_column(JSON, default=dict)


class CodingTestCase(Record, Base):
    __tablename__ = "coding_test_cases"
    __table_args__ = (UniqueConstraint("problem_id", "position"),)
    problem_id: Mapped[str] = mapped_column(ForeignKey("coding_problems.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    input_payload: Mapped[dict] = mapped_column(JSON, default=dict)
    expected_output: Mapped[dict] = mapped_column(JSON, default=dict)
    is_hidden: Mapped[bool] = mapped_column(Boolean, default=True)
    time_limit_ms: Mapped[int] = mapped_column(Integer, default=2000)
    memory_limit_mb: Mapped[int] = mapped_column(Integer, default=256)


class PracticalAssessmentTemplate(Record, Base):
    __tablename__ = "practical_assessment_templates"
    __table_args__ = (UniqueConstraint("role_id", "subject_id", "template_key"),)
    role_id: Mapped[str] = mapped_column(ForeignKey("universal_job_roles.id", ondelete="CASCADE"), index=True)
    subject_id: Mapped[str] = mapped_column(ForeignKey("universal_subjects.id", ondelete="CASCADE"), index=True)
    template_key: Mapped[str] = mapped_column(String(80))
    name: Mapped[str] = mapped_column(String(160))
    instructions: Mapped[str] = mapped_column(Text, default="")
    deliverable_schema: Mapped[dict] = mapped_column(JSON, default=dict)
    rubric: Mapped[dict] = mapped_column(JSON, default=dict)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)


class InterviewQuestion(Record, Base):
    __tablename__ = "interview_questions"
    __table_args__ = (
        UniqueConstraint("session_id", "sequence"),
        Index("ix_interview_questions_session_status", "session_id", "status"),
    )
    session_id: Mapped[str] = mapped_column(ForeignKey("interview_sessions.id", ondelete="CASCADE"), index=True)
    question_id: Mapped[str | None] = mapped_column(ForeignKey("question_bank.id", ondelete="SET NULL"), index=True)
    sequence: Mapped[int] = mapped_column(Integer)
    prompt_snapshot: Mapped[str] = mapped_column(Text)
    section_key: Mapped[str] = mapped_column(String(60), default="technical")
    subject_id: Mapped[str | None] = mapped_column(ForeignKey("universal_subjects.id", ondelete="SET NULL"), index=True)
    difficulty_code: Mapped[str] = mapped_column(String(30), default="MODERATE")
    required: Mapped[bool] = mapped_column(Boolean, default=True)
    status: Mapped[str] = mapped_column(String(30), default="ASSIGNED", index=True)
    served_at: Mapped[datetime | None] = mapped_column(Timestamp)
    responded_at: Mapped[datetime | None] = mapped_column(Timestamp)


class CandidateResponse(Record, Base):
    __tablename__ = "candidate_responses"
    __table_args__ = (UniqueConstraint("interview_question_id"), Index("ix_candidate_responses_session", "session_id"))
    interview_question_id: Mapped[str] = mapped_column(
        ForeignKey("interview_questions.id", ondelete="CASCADE"), index=True
    )
    session_id: Mapped[str] = mapped_column(ForeignKey("interview_sessions.id", ondelete="CASCADE"), index=True)
    answer_text: Mapped[str] = mapped_column(Text, default="")
    answer_payload: Mapped[dict] = mapped_column(JSON, default=dict)
    submitted_at: Mapped[datetime | None] = mapped_column(Timestamp)
    evaluation_status: Mapped[str] = mapped_column(String(30), default="PENDING", index=True)
    evaluation: Mapped[dict] = mapped_column(JSON, default=dict)
    score: Mapped[float | None] = mapped_column(Float)


class CandidateScore(Record, Base):
    __tablename__ = "candidate_scores"
    __table_args__ = (UniqueConstraint("session_id", "section_key", "subject_id"),)
    session_id: Mapped[str] = mapped_column(ForeignKey("interview_sessions.id", ondelete="CASCADE"), index=True)
    section_key: Mapped[str] = mapped_column(String(60))
    subject_id: Mapped[str | None] = mapped_column(ForeignKey("universal_subjects.id", ondelete="SET NULL"), index=True)
    score: Mapped[float] = mapped_column(Float, default=0)
    max_score: Mapped[float] = mapped_column(Float, default=100)
    percentage: Mapped[float] = mapped_column(Float, default=0)
    evaluator: Mapped[str] = mapped_column(String(40), default="pending")
    details: Mapped[dict] = mapped_column(JSON, default=dict)


class CommunicationAssessment(Record, Base):
    __tablename__ = "communication_assessments"
    __table_args__ = (UniqueConstraint("session_id"),)
    session_id: Mapped[str] = mapped_column(ForeignKey("interview_sessions.id", ondelete="CASCADE"), index=True)
    language: Mapped[str] = mapped_column(String(80), default="en")
    transcript: Mapped[str] = mapped_column(Text, default="")
    scores: Mapped[dict] = mapped_column(JSON, default=dict)
    accommodation: Mapped[str] = mapped_column(Text, default="")
    evaluator: Mapped[str] = mapped_column(String(40), default="pending")


class PracticalAssessment(Record, Base):
    __tablename__ = "practical_assessments"
    __table_args__ = (UniqueConstraint("session_id", "sequence"),)
    session_id: Mapped[str] = mapped_column(ForeignKey("interview_sessions.id", ondelete="CASCADE"), index=True)
    problem_id: Mapped[str | None] = mapped_column(ForeignKey("coding_problems.id", ondelete="SET NULL"), index=True)
    sequence: Mapped[int] = mapped_column(Integer)
    submitted_solution: Mapped[dict] = mapped_column(JSON, default=dict)
    execution_results: Mapped[dict] = mapped_column(JSON, default=dict)
    score: Mapped[float | None] = mapped_column(Float)
    evaluation: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(30), default="PENDING", index=True)


class ProctoringSession(Record, Base):
    __tablename__ = "proctoring_sessions"
    __table_args__ = (UniqueConstraint("interview_session_id"),)
    interview_session_id: Mapped[str] = mapped_column(
        ForeignKey("interview_sessions.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[str] = mapped_column(String(30), default="PENDING", index=True)
    consent: Mapped[bool] = mapped_column(Boolean, default=False)
    policy: Mapped[dict] = mapped_column(JSON, default=dict)
    started_at: Mapped[datetime | None] = mapped_column(Timestamp)
    ended_at: Mapped[datetime | None] = mapped_column(Timestamp)
    summary: Mapped[dict] = mapped_column(JSON, default=dict)


class ProctoringIncident(Record, Base):
    __tablename__ = "proctoring_incidents"
    __table_args__ = (Index("ix_proctoring_incidents_session_severity", "proctoring_session_id", "severity"),)
    proctoring_session_id: Mapped[str] = mapped_column(
        ForeignKey("proctoring_sessions.id", ondelete="CASCADE"), index=True
    )
    incident_type: Mapped[str] = mapped_column(String(60))
    severity: Mapped[str] = mapped_column(String(30), index=True)
    observed_at: Mapped[datetime] = mapped_column(Timestamp, default=utcnow, index=True)
    evidence_reference: Mapped[str | None] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text, default="")
    candidate_explanation: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(30), default="OPEN", index=True)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)


class CandidateConsentRecord(Record, Base):
    __tablename__ = "candidate_consent_records"
    __table_args__ = (Index("ix_candidate_consents_session_type", "session_id", "consent_type"),)
    session_id: Mapped[str] = mapped_column(ForeignKey("interview_sessions.id", ondelete="CASCADE"), index=True)
    candidate_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    consent_type: Mapped[str] = mapped_column(String(50))
    granted: Mapped[bool] = mapped_column(Boolean, default=False)
    policy_version: Mapped[str] = mapped_column(String(40), default="v1")
    withdrawn_at: Mapped[datetime | None] = mapped_column(Timestamp)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)


class IdentityVerificationRecord(Record, Base):
    __tablename__ = "identity_verification_records"
    __table_args__ = (Index("ix_identity_verification_session_status", "session_id", "status"),)
    session_id: Mapped[str] = mapped_column(ForeignKey("interview_sessions.id", ondelete="CASCADE"), index=True)
    candidate_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    method: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(30), default="PENDING", index=True)
    provider_reference: Mapped[str | None] = mapped_column(String(200))
    evidence: Mapped[dict] = mapped_column(JSON, default=dict)
    verified_at: Mapped[datetime | None] = mapped_column(Timestamp)


class HRInterviewReview(Record, Base):
    __tablename__ = "hr_interview_reviews"
    __table_args__ = (UniqueConstraint("session_id", "reviewer_user_id", "review_type"),)
    session_id: Mapped[str] = mapped_column(ForeignKey("interview_sessions.id", ondelete="CASCADE"), index=True)
    reviewer_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    review_type: Mapped[str] = mapped_column(String(30), default="FINAL")
    decision: Mapped[str] = mapped_column(String(40), index=True)
    reason: Mapped[str] = mapped_column(Text, default="")
    score: Mapped[float | None] = mapped_column(Float)
    feedback: Mapped[str] = mapped_column(Text, default="")
    appeal_status: Mapped[str] = mapped_column(String(30), default="NOT_REQUESTED")
    evidence: Mapped[dict] = mapped_column(JSON, default=dict)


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
    __table_args__ = (UniqueConstraint("session_id", "reviewer_user_id"),)
    session_id: Mapped[str] = mapped_column(ForeignKey("interview_sessions.id", ondelete="CASCADE"), index=True)
    reviewer_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    decision: Mapped[str] = mapped_column(String(40))
    reason: Mapped[str] = mapped_column(Text)
    feedback: Mapped[str] = mapped_column(Text, default="")
    score: Mapped[float | None] = mapped_column(Float)
    scorecard: Mapped[dict] = mapped_column(JSON, default=dict)
    conflict_declared: Mapped[bool] = mapped_column(Boolean, default=False)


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
    job_type: Mapped[str | None] = mapped_column(String(80), index=True)
    correlation_id: Mapped[str | None] = mapped_column(String(80), index=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(180), index=True)
    started_at: Mapped[datetime | None] = mapped_column(Timestamp)
    completed_at: Mapped[datetime | None] = mapped_column(Timestamp)
    last_heartbeat_at: Mapped[datetime | None] = mapped_column(Timestamp, index=True)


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


class StorageManifest(Record, Base):
    """Authoritative ownership and accounting record for an object."""

    __tablename__ = "storage_manifests"
    __table_args__ = (
        Index("ix_storage_manifests_org_category", "organization_id", "document_category"),
        Index("ix_storage_manifests_user_category", "user_id", "document_category"),
        Index("ix_storage_manifests_status", "status"),
    )
    storage_key: Mapped[str] = mapped_column(String(500), unique=True)
    organization_id: Mapped[str | None] = mapped_column(ForeignKey("organizations.id", ondelete="SET NULL"), index=True)
    agency_id: Mapped[str | None] = mapped_column(ForeignKey("agencies.id", ondelete="SET NULL"), index=True)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    owner_type: Mapped[str] = mapped_column(String(40), default="USER")
    owner_id: Mapped[str | None] = mapped_column(String(36), index=True)
    source_type: Mapped[str] = mapped_column(String(80), default="UNKNOWN")
    source_id: Mapped[str | None] = mapped_column(String(36), index=True)
    document_category: Mapped[str] = mapped_column(String(80), default="uncategorized", index=True)
    retention_category: Mapped[str] = mapped_column(String(80), default="documents", index=True)
    byte_size: Mapped[int] = mapped_column(Integer, default=0)
    content_sha256: Mapped[str | None] = mapped_column(String(64))
    # The table-level index below provides the named status index; avoid
    # generating a second index with SQLAlchemy's default name.
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE")
    deleted_at: Mapped[datetime | None] = mapped_column(Timestamp)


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
    __table_args__ = (
        UniqueConstraint("notification_id", "channel"),
        Index("ix_notification_deliveries_status", "status", "available_at"),
    )
    notification_id: Mapped[str] = mapped_column(ForeignKey("notifications.id", ondelete="CASCADE"), index=True)
    channel: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(30), default="PENDING")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    available_at: Mapped[datetime] = mapped_column(Timestamp, default=utcnow, index=True)
    error: Mapped[str | None] = mapped_column(String(400))
    provider_id: Mapped[str | None] = mapped_column(String(200))
    response_code: Mapped[int | None] = mapped_column(Integer)
    delivered_at: Mapped[datetime | None] = mapped_column(Timestamp)
    delivery_metadata: Mapped[dict | None] = mapped_column("metadata", JSON, default=dict, nullable=True)


class NotificationEndpoint(Record, Base):
    """Verified destination for SMS or push notification delivery."""

    __tablename__ = "notification_endpoints"
    __table_args__ = (
        UniqueConstraint("user_id", "channel", "address"),
        Index("ix_notification_endpoints_user_channel", "user_id", "channel", "active"),
    )
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    channel: Mapped[str] = mapped_column(String(20))
    address: Mapped[str] = mapped_column(String(500))
    provider: Mapped[str] = mapped_column(String(40), default="generic")
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    verified_at: Mapped[datetime | None] = mapped_column(Timestamp)
    endpoint_metadata: Mapped[dict | None] = mapped_column("metadata", JSON, default=dict, nullable=True)


class InternalMessage(Record, Base):
    """Internal messaging between users (candidate, recruiter, agency, admin)."""

    __tablename__ = "internal_messages"
    __table_args__ = (
        Index("ix_internal_messages_sender_created", "sender_id", "created_at"),
        Index("ix_internal_messages_recipient_created", "recipient_id", "created_at"),
        Index("ix_internal_messages_thread", "thread_id", "created_at"),
    )
    sender_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    recipient_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    thread_id: Mapped[str | None] = mapped_column(String(36), index=True)
    subject: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    read: Mapped[bool] = mapped_column(Boolean, default=False)
    archived_by_sender: Mapped[bool] = mapped_column(Boolean, default=False)
    archived_by_recipient: Mapped[bool] = mapped_column(Boolean, default=False)
    related_job_id: Mapped[str | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"), index=True)
    related_application_id: Mapped[str | None] = mapped_column(
        ForeignKey("applications.id", ondelete="SET NULL"), index=True
    )
    context_type: Mapped[str] = mapped_column(String(30), default="WORKSPACE", index=True)
    context_id: Mapped[str | None] = mapped_column(String(36), index=True)
    attachments: Mapped[list | None] = mapped_column(JSON, default=list, nullable=True)
    retention_until: Mapped[datetime | None] = mapped_column(Timestamp, index=True)


class MessageRelationshipControl(Record, Base):
    """Per-user controls for muting, blocking, or reporting a participant."""

    __tablename__ = "message_relationship_controls"
    __table_args__ = (UniqueConstraint("user_id", "other_user_id"),)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    other_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    muted: Mapped[bool] = mapped_column(Boolean, default=False)
    blocked: Mapped[bool] = mapped_column(Boolean, default=False)
    reported: Mapped[bool] = mapped_column(Boolean, default=False)
    report_reason: Mapped[str] = mapped_column(String(1000), default="")
    reported_at: Mapped[datetime | None] = mapped_column(Timestamp)


class DataSubjectRequest(Record, Base):
    """GDPR Data Subject Access Requests (DSAR) - right to access, delete, portability."""

    __tablename__ = "data_subject_requests"
    __table_args__ = (Index("ix_dsr_user_status", "user_id", "status"),)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    request_type: Mapped[str] = mapped_column(
        String(30)
    )  # ACCESS, DELETE, PORTABILITY, RECTIFICATION, RESTRICTION, OBJECTION
    status: Mapped[str] = mapped_column(
        String(30), default="PENDING", index=True
    )  # PENDING, IN_PROGRESS, COMPLETED, REJECTED, EXPIRED
    request_details: Mapped[str] = mapped_column(Text, default="")
    response_data: Mapped[str | None] = mapped_column(Text)  # JSON for portability
    verified_at: Mapped[datetime | None] = mapped_column(Timestamp)
    completed_at: Mapped[datetime | None] = mapped_column(Timestamp)
    rejected_reason: Mapped[str | None] = mapped_column(String(500))
    assigned_to: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class PrivacyImpactAssessment(Record, Base):
    """Data Protection Impact Assessment (DPIA) for high-risk processing."""

    __tablename__ = "privacy_impact_assessments"
    __table_args__ = (Index("ix_pia_status", "status"),)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    processing_purpose: Mapped[str] = mapped_column(Text)
    data_categories: Mapped[list] = mapped_column(JSON, default=list)
    data_subjects: Mapped[list] = mapped_column(JSON, default=list)
    recipients: Mapped[list] = mapped_column(JSON, default=list)
    transfers: Mapped[list] = mapped_column(JSON, default=list)  # international transfers
    retention_period: Mapped[str] = mapped_column(String(100))
    risk_assessment: Mapped[dict] = mapped_column(JSON, default=dict)  # likelihood, severity, mitigations
    status: Mapped[str] = mapped_column(String(30), default="DRAFT", index=True)  # DRAFT, IN_REVIEW, APPROVED, REJECTED
    approved_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    approved_at: Mapped[datetime | None] = mapped_column(Timestamp)
    review_date: Mapped[datetime | None] = mapped_column(Timestamp)
    pia_metadata: Mapped[dict] = mapped_column("metadata", JSON, default=dict)


class DataProcessingAgreement(Record, Base):
    """Data Processing Agreement (DPA) with third-party processors."""

    __tablename__ = "data_processing_agreements"
    __table_args__ = (UniqueConstraint("processor_name", "organization_id"),)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    processor_name: Mapped[str] = mapped_column(String(200))
    processor_contact: Mapped[str] = mapped_column(String(500))  # email, phone, address
    processing_purpose: Mapped[str] = mapped_column(Text)
    data_categories: Mapped[list] = mapped_column(JSON, default=list)
    data_subjects: Mapped[list] = mapped_column(JSON, default=list)
    technical_measures: Mapped[str] = mapped_column(Text, default="")
    organizational_measures: Mapped[str] = mapped_column(Text, default="")
    sub_processors: Mapped[list] = mapped_column(JSON, default=list)
    international_transfers: Mapped[bool] = mapped_column(Boolean, default=False)
    transfer_mechanism: Mapped[str | None] = mapped_column(String(100))  # SCC, BCR, adequacy decision
    status: Mapped[str] = mapped_column(String(30), default="DRAFT", index=True)  # DRAFT, SIGNED, EXPIRED, TERMINATED
    signed_at: Mapped[datetime | None] = mapped_column(Timestamp)
    expires_at: Mapped[datetime | None] = mapped_column(Timestamp)
    storage_key: Mapped[str | None] = mapped_column(String(64))  # signed document
    dpa_metadata: Mapped[dict] = mapped_column("metadata", JSON, default=dict)


class BreachNotification(Record, Base):
    """Personal data breach notifications (GDPR Article 33/34)."""

    __tablename__ = "breach_notifications"
    __table_args__ = (Index("ix_breach_status", "status"),)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    breach_type: Mapped[str] = mapped_column(String(50))  # confidentiality, integrity, availability
    severity: Mapped[str] = mapped_column(String(20))  # LOW, MEDIUM, HIGH, CRITICAL
    affected_records: Mapped[int] = mapped_column(Integer, default=0)
    data_categories: Mapped[list] = mapped_column(JSON, default=list)
    detected_at: Mapped[datetime] = mapped_column(Timestamp)
    reported_at: Mapped[datetime | None] = mapped_column(Timestamp)
    reported_to_authority: Mapped[bool] = mapped_column(Boolean, default=False)
    authority_notified_at: Mapped[datetime | None] = mapped_column(Timestamp)
    affected_notified: Mapped[bool] = mapped_column(Boolean, default=False)
    affected_notified_at: Mapped[datetime | None] = mapped_column(Timestamp)
    containment_measures: Mapped[str] = mapped_column(Text, default="")
    mitigation_measures: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(
        String(30), default="OPEN", index=True
    )  # OPEN, INVESTIGATING, CONTAINED, RESOLVED
    resolved_at: Mapped[datetime | None] = mapped_column(Timestamp)
    assigned_to: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    breach_metadata: Mapped[dict] = mapped_column("metadata", JSON, default=dict)


class RetentionPolicy(Record, Base):
    """Configurable data retention policies."""

    __tablename__ = "retention_policies"
    __table_args__ = (UniqueConstraint("organization_id", "data_category"),)
    organization_id: Mapped[str | None] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    data_category: Mapped[str] = mapped_column(
        String(50), index=True
    )  # applications, resumes, messages, audit_logs, etc.
    retention_days: Mapped[int] = mapped_column(Integer)
    auto_delete: Mapped[bool] = mapped_column(Boolean, default=True)
    legal_hold_exempt: Mapped[bool] = mapped_column(Boolean, default=False)
    description: Mapped[str] = mapped_column(Text, default="")
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)


class Audit(Owned, Base):
    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_logs_action_created", "action", "created_at"),)
    action: Mapped[str] = mapped_column(String(100))
    target_id: Mapped[str] = mapped_column(String(100))
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    organization_id: Mapped[str | None] = mapped_column(ForeignKey("organizations.id", ondelete="SET NULL"), index=True)
    agency_id: Mapped[str | None] = mapped_column(ForeignKey("agencies.id", ondelete="SET NULL"), index=True)
    ip_address: Mapped[str | None] = mapped_column(String(64))
    user_agent: Mapped[str | None] = mapped_column(String(300))
    request_id: Mapped[str | None] = mapped_column(String(80), index=True)
    reason: Mapped[str | None] = mapped_column(String(500))
    approval_reference: Mapped[str | None] = mapped_column(String(120))
    previous_value: Mapped[dict | None] = mapped_column(JSON)
    new_value: Mapped[dict | None] = mapped_column(JSON)
    previous_hash: Mapped[str | None] = mapped_column(String(64), index=True)
    event_hash: Mapped[str | None] = mapped_column(String(64), unique=True, index=True)


class SecurityEvent(Record, Base):
    """Structured security operations event; rows are append-only evidence."""

    __tablename__ = "security_events"
    __table_args__ = (
        Index("ix_security_events_severity_created", "severity", "created_at"),
        Index("ix_security_events_status_created", "resolution_status", "created_at"),
        Index("ix_security_events_org_created", "organization_id", "created_at"),
    )
    event_type: Mapped[str] = mapped_column(String(80), index=True)
    severity: Mapped[str] = mapped_column(String(20), default="INFO", index=True)
    actor_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    target_type: Mapped[str | None] = mapped_column(String(40))
    target_id: Mapped[str | None] = mapped_column(String(100), index=True)
    organization_id: Mapped[str | None] = mapped_column(ForeignKey("organizations.id", ondelete="SET NULL"), index=True)
    agency_id: Mapped[str | None] = mapped_column(ForeignKey("agencies.id", ondelete="SET NULL"), index=True)
    ip_address: Mapped[str | None] = mapped_column(String(64))
    user_agent: Mapped[str | None] = mapped_column(String(300))
    request_id: Mapped[str | None] = mapped_column(String(80), index=True)
    action_taken: Mapped[str] = mapped_column(String(500), default="")
    resolution_status: Mapped[str] = mapped_column(String(30), default="OPEN", index=True)
    investigation_notes: Mapped[str] = mapped_column(Text, default="")
    resolved_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    resolved_at: Mapped[datetime | None] = mapped_column(Timestamp)
    previous_hash: Mapped[str | None] = mapped_column(String(64), index=True)
    event_hash: Mapped[str | None] = mapped_column(String(64), unique=True, index=True)


class SecurityEventResolution(Record, Base):
    """Append-only investigation updates for a security event."""

    __tablename__ = "security_event_resolutions"
    __table_args__ = (Index("ix_security_event_resolutions_event_created", "event_id", "created_at"),)
    event_id: Mapped[str] = mapped_column(ForeignKey("security_events.id", ondelete="CASCADE"), index=True)
    actor_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    status: Mapped[str] = mapped_column(String(30), index=True)
    action_taken: Mapped[str] = mapped_column(String(500), default="")
    notes: Mapped[str] = mapped_column(Text, default="")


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
    __table_args__ = (
        UniqueConstraint("scope_type", "scope_id", "name", "version"),
        Index("ix_workflows_active_trigger", "status", "trigger"),
    )
    scope_type: Mapped[str] = mapped_column(String(20))
    scope_id: Mapped[str | None] = mapped_column(String(36), index=True)
    name: Mapped[str] = mapped_column(String(120))
    version: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="DRAFT", index=True)
    trigger: Mapped[str] = mapped_column(String(60), index=True)
    definition: Mapped[dict] = mapped_column(JSON, default=dict)
    policy: Mapped[dict] = mapped_column(JSON, default=dict)
    owner_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    approval_status: Mapped[str] = mapped_column(String(20), default="DRAFT", index=True)
    test_mode: Mapped[bool] = mapped_column(Boolean, default=True)
    error_policy: Mapped[dict] = mapped_column(JSON, default=dict)
    retry_policy: Mapped[dict] = mapped_column(JSON, default=dict)
    timeout_seconds: Mapped[int] = mapped_column(Integer, default=300)
    idempotency_scope: Mapped[str] = mapped_column(String(40), default="event")


class WorkflowExecution(Record, Base):
    __tablename__ = "workflow_executions"
    __table_args__ = (
        UniqueConstraint("idempotency_key"),
        Index("ix_workflow_executions_status_available", "status", "available_at"),
    )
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


class SubscriptionPlan(Record, Base):
    """Available subscription plans for all entity types."""

    __tablename__ = "subscription_plans"
    name: Mapped[str] = mapped_column(
        String(50), unique=True
    )  # free, professional, agency_starter, agency_pro, enterprise
    display_name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(Text, default="")
    target_entity_type: Mapped[str] = mapped_column(String(20))  # organization, agency, user
    price_monthly: Mapped[float] = mapped_column(Float, default=0)
    price_yearly: Mapped[float] = mapped_column(Float, default=0)
    currency: Mapped[str] = mapped_column(String(3), default="INR")
    features: Mapped[dict] = mapped_column(JSON, default=dict)
    limits: Mapped[dict] = mapped_column(
        JSON, default=dict
    )  # resumes, jobs, ai_credits, recruiter_seats, team_members, etc.
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    is_default_for_entity: Mapped[bool] = mapped_column(Boolean, default=False)


class Subscription(Record, Base):
    """Unified subscription for organizations, agencies, and users."""

    __tablename__ = "subscriptions"
    __table_args__ = (
        UniqueConstraint("subscriber_type", "subscriber_id", name="uq_subscription_subscriber"),
        Index("ix_subscriptions_subscriber", "subscriber_type", "subscriber_id"),
    )
    subscriber_type: Mapped[str] = mapped_column(String(20), index=True)  # organization, agency, user
    subscriber_id: Mapped[str] = mapped_column(String(36), index=True)
    plan_id: Mapped[str | None] = mapped_column(
        ForeignKey("subscription_plans.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    status: Mapped[str] = mapped_column(
        String(30), default="ACTIVE", index=True
    )  # ACTIVE, PAST_DUE, CANCELLED, TRIAL, EXPIRED
    billing_cycle: Mapped[str] = mapped_column(String(20), default="monthly")  # monthly, yearly
    current_period_start: Mapped[datetime] = mapped_column(Timestamp)
    current_period_end: Mapped[datetime] = mapped_column(Timestamp)
    cancel_at_period_end: Mapped[bool] = mapped_column(Boolean, default=False)
    cancelled_at: Mapped[datetime | None] = mapped_column(Timestamp)
    trial_end: Mapped[datetime | None] = mapped_column(Timestamp)
    payment_method_id: Mapped[str | None] = mapped_column(String(100))
    sub_metadata: Mapped[dict] = mapped_column("metadata", JSON, default=dict)
    # Allotments/usage limits for current period
    allotments: Mapped[dict] = mapped_column(JSON, default=dict)  # current period allotments from plan


class Invoice(Record, Base):
    """Billing invoices."""

    __tablename__ = "invoices"
    subscription_id: Mapped[str] = mapped_column(ForeignKey("subscriptions.id", ondelete="CASCADE"), index=True)
    subscriber_type: Mapped[str] = mapped_column(String(20), index=True)  # organization, agency, user
    subscriber_id: Mapped[str] = mapped_column(String(36), index=True)
    invoice_number: Mapped[str] = mapped_column(String(50), unique=True)
    status: Mapped[str] = mapped_column(String(30), default="DRAFT", index=True)  # DRAFT, SENT, PAID, OVERDUE, VOID
    amount: Mapped[float] = mapped_column(Float)
    currency: Mapped[str] = mapped_column(String(3), default="INR")
    tax_amount: Mapped[float] = mapped_column(Float, default=0)
    total_amount: Mapped[float] = mapped_column(Float)
    issue_date: Mapped[datetime] = mapped_column(Timestamp)
    due_date: Mapped[datetime] = mapped_column(Timestamp)
    paid_date: Mapped[datetime | None] = mapped_column(Timestamp)
    period_start: Mapped[datetime] = mapped_column(Timestamp)
    period_end: Mapped[datetime] = mapped_column(Timestamp)
    line_items: Mapped[list] = mapped_column(JSON, default=list)
    pdf_storage_key: Mapped[str | None] = mapped_column(String(64))


class Payment(Record, Base):
    """Payment records."""

    __tablename__ = "payments"
    invoice_id: Mapped[str | None] = mapped_column(ForeignKey("invoices.id", ondelete="SET NULL"), index=True)
    subscription_id: Mapped[str] = mapped_column(ForeignKey("subscriptions.id", ondelete="CASCADE"), index=True)
    subscriber_type: Mapped[str] = mapped_column(String(20), index=True)  # organization, agency, user
    subscriber_id: Mapped[str] = mapped_column(String(36), index=True)
    amount: Mapped[float] = mapped_column(Float)
    currency: Mapped[str] = mapped_column(String(3), default="INR")
    status: Mapped[str] = mapped_column(
        String(30), default="PENDING", index=True
    )  # PENDING, SUCCEEDED, FAILED, REFUNDED
    payment_method: Mapped[str] = mapped_column(String(50))  # stripe, razorpay, manual, etc.
    transaction_id: Mapped[str | None] = mapped_column(String(100))
    paid_at: Mapped[datetime | None] = mapped_column(Timestamp)
    failure_reason: Mapped[str | None] = mapped_column(String(500))
    payment_metadata: Mapped[dict] = mapped_column("metadata", JSON, default=dict)


class UsageRecord(Record, Base):
    """Usage tracking for subscription limits."""

    __tablename__ = "usage_records"
    __table_args__ = (UniqueConstraint("subscription_id", "metric", "period"),)
    subscription_id: Mapped[str] = mapped_column(ForeignKey("subscriptions.id", ondelete="CASCADE"), index=True)
    subscriber_type: Mapped[str] = mapped_column(String(20), index=True)  # organization, agency, user
    subscriber_id: Mapped[str] = mapped_column(String(36), index=True)
    metric: Mapped[str] = mapped_column(String(50))  # resumes, jobs, ai_credits, recruiter_seats, team_members
    period: Mapped[str] = mapped_column(String(20))  # YYYY-MM for monthly
    used: Mapped[int] = mapped_column(Integer, default=0)
    limit: Mapped[int] = mapped_column(Integer, default=0)


class UsageEvent(Record, Base):
    """Immutable usage fact used to make retries and webhook replays harmless."""

    __tablename__ = "usage_events"
    __table_args__ = (
        UniqueConstraint("subscriber_type", "subscriber_id", "idempotency_key"),
        Index("ix_usage_events_subscriber_period", "subscriber_type", "subscriber_id", "period"),
    )
    subscription_id: Mapped[str | None] = mapped_column(ForeignKey("subscriptions.id", ondelete="SET NULL"), index=True)
    subscriber_type: Mapped[str] = mapped_column(String(20), index=True)
    subscriber_id: Mapped[str] = mapped_column(String(36), index=True)
    feature: Mapped[str] = mapped_column(String(80), index=True)
    quantity: Mapped[int] = mapped_column(Integer)
    period: Mapped[str] = mapped_column(String(20), index=True)
    source_action: Mapped[str] = mapped_column(String(120), default="")
    idempotency_key: Mapped[str] = mapped_column(String(180))


class TenantBranding(Record, Base):
    """White-labeling configuration for organizations/agencies."""

    __tablename__ = "tenant_branding"
    __table_args__ = (UniqueConstraint("organization_id"),)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    logo_storage_key: Mapped[str | None] = mapped_column(String(64))
    favicon_storage_key: Mapped[str | None] = mapped_column(String(64))
    primary_color: Mapped[str] = mapped_column(String(20), default="#3b82f6")
    secondary_color: Mapped[str] = mapped_column(String(20), default="#64748b")
    font_family: Mapped[str] = mapped_column(String(100), default="Inter")
    custom_domain: Mapped[str | None] = mapped_column(String(200), index=True)
    custom_domain_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    email_template_header: Mapped[str | None] = mapped_column(Text)
    email_template_footer: Mapped[str | None] = mapped_column(Text)
    login_page_message: Mapped[str | None] = mapped_column(Text)
    platform_name: Mapped[str] = mapped_column(String(100), default="Candidora")
    hide_powered_by: Mapped[bool] = mapped_column(Boolean, default=False)
    custom_css: Mapped[str | None] = mapped_column(Text)
    branding_metadata: Mapped[dict] = mapped_column("metadata", JSON, default=dict)


class TenantConfiguration(Record, Base):
    """Multi-tenant configuration settings."""

    __tablename__ = "tenant_configurations"
    __table_args__ = (UniqueConstraint("organization_id"),)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    data_residency: Mapped[str] = mapped_column(String(50), default="default")  # region identifier
    isolation_level: Mapped[str] = mapped_column(String(30), default="shared")  # shared, dedicated
    allowed_domains: Mapped[list] = mapped_column(JSON, default=list)  # email domains allowed
    sso_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    sso_provider: Mapped[str | None] = mapped_column(String(50))
    sso_config: Mapped[dict] = mapped_column(JSON, default=dict)
    feature_flags: Mapped[dict] = mapped_column(JSON, default=dict)
    rate_limits: Mapped[dict] = mapped_column(JSON, default=dict)
    tenant_config_metadata: Mapped[dict] = mapped_column("metadata", JSON, default=dict)


class SystemMetric(Record, Base):
    """Time-series system metrics for monitoring."""

    __tablename__ = "system_metrics"
    __table_args__ = (Index("ix_metrics_name_time", "name", "created_at"),)
    name: Mapped[str] = mapped_column(
        String(100), index=True
    )  # cpu_usage, memory_usage, disk_usage, api_latency, queue_size, etc.
    value: Mapped[float] = mapped_column(Float)
    unit: Mapped[str] = mapped_column(String(20))  # percent, bytes, milliseconds, count
    tags: Mapped[dict] = mapped_column(JSON, default=dict)  # host, service, environment


class HealthCheck(Record, Base):
    """Service health check records."""

    __tablename__ = "health_checks"
    __table_args__ = (Index("ix_health_service_time", "service", "created_at"),)
    service: Mapped[str] = mapped_column(String(50), index=True)  # api, worker, scheduler, database, redis, email
    status: Mapped[str] = mapped_column(String(20), index=True)  # HEALTHY, DEGRADED, DOWN
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    checked_at: Mapped[datetime] = mapped_column(Timestamp, default=utcnow)


class AlertRule(Record, Base):
    """Alerting rules for system monitoring."""

    __tablename__ = "alert_rules"
    name: Mapped[str] = mapped_column(String(100))
    metric_name: Mapped[str] = mapped_column(String(100))
    condition: Mapped[str] = mapped_column(String(20))  # gt, lt, eq, gte, lte
    threshold: Mapped[float] = mapped_column(Float)
    duration_seconds: Mapped[int] = mapped_column(Integer, default=300)  # how long condition must persist
    severity: Mapped[str] = mapped_column(String(20))  # INFO, WARNING, CRITICAL
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    notification_channels: Mapped[list] = mapped_column(JSON, default=list)  # email, slack, webhook
    cooldown_minutes: Mapped[int] = mapped_column(Integer, default=60)
    alert_metadata: Mapped[dict] = mapped_column("metadata", JSON, default=dict)


class WebhookConfig(Record, Base):
    """Webhook subscription configuration."""

    __tablename__ = "webhook_configs"
    url: Mapped[str] = mapped_column(String(500))
    events: Mapped[list] = mapped_column(JSON, default=list)  # List of event type strings
    secret: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    timeout_seconds: Mapped[int] = mapped_column(Integer, default=30)
    max_retries: Mapped[int] = mapped_column(Integer, default=5)
    retry_delay_seconds: Mapped[int] = mapped_column(Integer, default=60)
    headers: Mapped[dict] = mapped_column(JSON, default=dict)
    organization_id: Mapped[str | None] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    agency_id: Mapped[str | None] = mapped_column(ForeignKey("agencies.id", ondelete="CASCADE"), index=True)
    created_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    event_version: Mapped[str] = mapped_column(String(20), default="1")
    version: Mapped[int] = mapped_column(Integer, default=1)


class WebhookDelivery(Record, Base):
    """Webhook delivery attempt record."""

    __tablename__ = "webhook_deliveries"
    __table_args__ = (
        Index("ix_webhook_deliveries_webhook_status", "webhook_id", "status"),
        Index("ix_webhook_deliveries_next_retry", "next_retry_at"),
    )
    webhook_id: Mapped[str] = mapped_column(ForeignKey("webhook_configs.id", ondelete="CASCADE"), index=True)
    event_type: Mapped[str] = mapped_column(String(60), index=True)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(30), default="PENDING", index=True)
    attempt: Mapped[int] = mapped_column(Integer, default=0)
    last_attempt_at: Mapped[datetime | None] = mapped_column(Timestamp)
    next_retry_at: Mapped[datetime | None] = mapped_column(Timestamp, index=True)
    response_status: Mapped[int | None] = mapped_column(Integer)
    response_body: Mapped[str | None] = mapped_column(Text)
    error_message: Mapped[str | None] = mapped_column(String(500))
    completed_at: Mapped[datetime | None] = mapped_column(Timestamp)
    organization_id: Mapped[str | None] = mapped_column(ForeignKey("organizations.id", ondelete="SET NULL"), index=True)
    agency_id: Mapped[str | None] = mapped_column(ForeignKey("agencies.id", ondelete="SET NULL"), index=True)
    event_version: Mapped[str] = mapped_column(String(20), default="1")


class Alert(Record, Base):
    """Fired alerts from monitoring rules."""

    __tablename__ = "alerts"
    __table_args__ = (Index("ix_alerts_rule_status", "rule_id", "status"),)
    rule_id: Mapped[str] = mapped_column(ForeignKey("alert_rules.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="FIRING", index=True)  # FIRING, ACKNOWLEDGED, RESOLVED
    value: Mapped[float] = mapped_column(Float)
    message: Mapped[str] = mapped_column(Text)
    fired_at: Mapped[datetime] = mapped_column(Timestamp, default=utcnow)
    acknowledged_at: Mapped[datetime | None] = mapped_column(Timestamp)
    acknowledged_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    resolved_at: Mapped[datetime | None] = mapped_column(Timestamp)


Index("ix_tasks_claim", Task.status, Task.available_at)

# Register the isolated support tables for metadata and migration discovery.
from backend.support import models as support_models  # noqa: E402, F401
