"""GraphQL API layer with real-time subscriptions for future-proof API."""

import strawberry
from strawberry.fastapi import GraphQLRouter
from strawberry.subscriptions import GRAPHQL_TRANSPORT_WS_PROTOCOL, GRAPHQL_WS_PROTOCOL
from typing import List, Optional, AsyncGenerator
from datetime import datetime
from dataclasses import dataclass
import asyncio
import json

from backend import models as m
from backend.db import SessionLocal
from backend.rbac import require_permission, require_role
from backend.security import current_user, get_db
from backend.events import event_bus, DomainEvent, EventPriority


# ============================================
# GraphQL Types
# ============================================

@strawberry.type
class User:
    id: str
    email: str
    name: str
    primary_role: Optional[str]
    organization_id: Optional[str]
    active: bool
    created_at: datetime

    @strawberry.field
    async def profile(self) -> Optional["Profile"]:
        with SessionLocal() as db:
            profile = db.query(m.Profile).filter(m.Profile.user_id == self.id).first()
            return Profile.from_model(profile) if profile else None

    @strawberry.field
    async def applications(self, status: Optional[str] = None) -> List["Application"]:
        with SessionLocal() as db:
            query = db.query(m.Application).filter(m.Application.user_id == self.id)
            if status:
                query = query.filter(m.Application.status == status)
            return [Application.from_model(app) for app in query.all()]


@strawberry.type
class Profile:
    id: str
    user_id: str
    full_name: Optional[str]
    email: Optional[str]
    phone: Optional[str]
    location: Optional[str]
    current_company: Optional[str]
    designation: Optional[str]
    experience: Optional[float]
    skills: List[str]
    preferred_locations: List[str]
    work_mode: Optional[str]
    expected_salary: Optional[float]
    currency: Optional[str]
    education: Optional[str]
    certifications: List[str]
    summary: Optional[str]

    @classmethod
    def from_model(cls, model) -> Optional["Profile"]:
        if not model:
            return None
        data = model.data or {}
        return cls(
            id=model.id,
            user_id=model.user_id,
            full_name=data.get("full_name"),
            email=data.get("email"),
            phone=data.get("phone"),
            location=data.get("location"),
            current_company=data.get("current_company"),
            designation=data.get("designation"),
            experience=data.get("experience"),
            skills=data.get("skills", []),
            preferred_locations=data.get("preferred_locations", []),
            work_mode=data.get("work_mode"),
            expected_salary=data.get("expected_salary"),
            currency=data.get("currency", "INR"),
            education=data.get("education"),
            certifications=data.get("certifications", []),
            summary=data.get("summary"),
        )


@strawberry.type
class Job:
    id: str
    title: str
    company: str
    location: Optional[str]
    description: str
    url: str
    skills: List[str]
    lifecycle_status: str
    approval_status: str
    posted_at: Optional[datetime]
    created_at: datetime

    @strawberry.field
    async def matches(self) -> List["JobMatch"]:
        with SessionLocal() as db:
            matches = db.query(m.Match).filter(m.Match.job_id == self.id).all()
            return [JobMatch.from_model(m) for m in matches]


@strawberry.type
class JobMatch:
    id: str
    job_id: str
    role_id: str
    score: float
    matched_skills: List[str]
    missing_skills: List[str]
    evidence: List[str]
    concerns: List[str]

    @classmethod
    def from_model(cls, model) -> "JobMatch":
        explanation = model.explanation or {}
        return cls(
            id=model.id,
            job_id=model.job_id,
            role_id=model.role_id,
            score=model.score,
            matched_skills=explanation.get("matched_skills", []),
            missing_skills=explanation.get("missing_skills", []),
            evidence=explanation.get("evidence", []),
            concerns=explanation.get("concerns", []),
        )


@strawberry.type
class Application:
    id: str
    job_id: str
    role_id: str
    status: str
    stage_id: Optional[str]
    applied_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime

    @strawberry.field
    async def job(self) -> Optional[Job]:
        with SessionLocal() as db:
            job = db.query(m.Job).filter(m.Job.id == self.job_id).first()
            return Job.from_model(job) if job else None

    @strawberry.field
    async def events(self) -> List["ApplicationEvent"]:
        with SessionLocal() as db:
            events = db.query(m.ApplicationEvent).filter(
                m.ApplicationEvent.application_id == self.id
            ).order_by(m.ApplicationEvent.created_at).all()
            return [ApplicationEvent.from_model(e) for e in events]


@strawberry.type
class ApplicationEvent:
    id: str
    application_id: str
    status: str
    note: str
    created_at: datetime

    @classmethod
    def from_model(cls, model) -> "ApplicationEvent":
        return cls(
            id=model.id,
            application_id=model.application_id,
            status=model.status,
            note=model.note,
            created_at=model.created_at,
        )


@strawberry.type
class Organization:
    id: str
    name: str
    industry: Optional[str]
    location: Optional[str]
    status: str
    created_at: datetime

    @strawberry.field
    async def subscription(self) -> Optional["Subscription"]:
        with SessionLocal() as db:
            sub = db.query(m.Subscription).filter(
                m.Subscription.organization_id == self.id
            ).first()
            return Subscription.from_model(sub) if sub else None


@strawberry.type
class Subscription:
    id: str
    organization_id: str
    plan_id: str
    status: str
    billing_cycle: str
    current_period_start: datetime
    current_period_end: datetime

    @classmethod
    def from_model(cls, model) -> Optional["Subscription"]:
        if not model:
            return None
        return cls(
            id=model.id,
            organization_id=model.organization_id,
            plan_id=model.plan_id,
            status=model.status,
            billing_cycle=model.billing_cycle,
            current_period_start=model.current_period_start,
            current_period_end=model.current_period_end,
        )


@strawberry.type
class DashboardMetrics:
    total_users: int
    total_jobs: int
    total_applications: int
    total_agencies: int
    applications_by_status: List["StatusCount"]
    recent_activity: List["ActivityItem"]
    conversion_rate: float


@strawberry.type
class StatusCount:
    status: str
    count: int


@strawberry.type
class ActivityItem:
    action: str
    count: int
    timestamp: datetime


@strawberry.type
class RealTimeUpdate:
    """Real-time event for subscriptions."""
    event_type: str
    aggregate_id: str
    aggregate_type: str
    payload: str  # JSON string
    timestamp: datetime
    user_id: Optional[str]


# ============================================
# Input Types
# ============================================

@strawberry.input
class JobSearchInput:
    query: Optional[str] = None
    role_id: Optional[str] = None
    location: Optional[str] = None
    work_mode: Optional[str] = None
    min_score: Optional[float] = None
    page: int = 1
    page_size: int = 20


@strawberry.input
class CreateJobInput:
    title: str
    company: str
    location: Optional[str] = ""
    description: str
    url: str
    skills: List[str] = strawberry.field(default_factory=list)
    work_mode: str = "Unknown"
    employment_type: str = "Unknown"


@strawberry.input
class UpdateApplicationStatusInput:
    application_id: str
    status: str
    note: str
    evidence: Optional[str] = None


# ============================================
# Queries
# ============================================

@strawberry.type
class Query:
    @strawberry.field
    async def me(self, info) -> Optional[User]:
        """Get current authenticated user."""
        # User is injected via context
        user = info.context.get("user")
        if not user:
            return None
        with SessionLocal() as db:
            db_user = db.query(m.User).filter(m.User.id == user.id).first()
            return User.from_model(db_user) if db_user else None

    @strawberry.field
    async def jobs(self, info, search: Optional[JobSearchInput] = None) -> List[Job]:
        """Search jobs with filters."""
        user = info.context.get("user")
        if not user:
            return []
        
        with SessionLocal() as db:
            query = db.query(m.Job).filter(m.Job.user_id == user.id)
            
            if search:
                if search.query:
                    query = query.filter(
                        m.Job.title.ilike(f"%{search.query}%") |
                        m.Job.company.ilike(f"%{search.query}%")
                    )
                if search.location:
                    query = query.filter(m.Job.location.ilike(f"%{search.location}%"))
                if search.work_mode:
                    query = query.filter(m.Job.details["work_mode"].as_string() == search.work_mode)
                if search.min_score:
                    match_ids = db.query(m.Match.job_id).filter(
                        m.Match.user_id == user.id,
                        m.Match.score >= search.min_score
                    ).subquery()
                    query = query.filter(m.Job.id.in_(match_ids))
            
            if search:
                query = query.offset((search.page - 1) * search.page_size).limit(search.page_size)
            
            return [Job.from_model(j) for j in query.all()]

    @strawberry.field
    async def job(self, info, id: str) -> Optional[Job]:
        """Get single job by ID."""
        user = info.context.get("user")
        if not user:
            return None
        with SessionLocal() as db:
            job = db.query(m.Job).filter(
                m.Job.id == id,
                m.Job.user_id == user.id
            ).first()
            return Job.from_model(job) if job else None

    @strawberry.field
    async def applications(self, info, status: Optional[str] = None) -> List[Application]:
        """Get user's applications."""
        user = info.context.get("user")
        if not user:
            return []
        with SessionLocal() as db:
            query = db.query(m.Application).filter(m.Application.user_id == user.id)
            if status:
                query = query.filter(m.Application.status == status)
            return [Application.from_model(a) for a in query.all()]

    @strawberry.field
    async def dashboard(self, info) -> DashboardMetrics:
        """Get executive dashboard metrics."""
        user = info.context.get("user")
        if not user:
            return DashboardMetrics(
                total_users=0, total_jobs=0, total_applications=0,
                total_agencies=0, applications_by_status=[],
                recent_activity=[], conversion_rate=0.0
            )
        
        with SessionLocal() as db:
            # Check if admin
            is_admin = user.is_admin or any(r.name in ["admin", "super_admin"] for r in user.roles)
            
            if is_admin:
                total_users = db.query(m.User).filter(m.User.active == True).count()
                total_jobs = db.query(m.Job).count()
                total_applications = db.query(m.Application).count()
                total_agencies = db.query(m.Agency).filter(
                    m.Agency.status.in_(["VERIFIED", "APPROVED"])
                ).count()
            else:
                total_users = 1
                total_jobs = db.query(m.Job).filter(m.Job.user_id == user.id).count()
                total_applications = db.query(m.Application).filter(
                    m.Application.user_id == user.id
                ).count()
                total_agencies = 0
            
            # Application funnel
            funnel = db.query(
                m.Application.status, db.func.count(m.Application.id)
            ).filter(m.Application.user_id == user.id).group_by(m.Application.status).all()
            
            applications_by_status = [
                StatusCount(status=s, count=c) for s, c in funnel
            ]
            
            # Conversion rate
            submitted = db.query(m.Application).filter(
                m.Application.user_id == user.id,
                m.Application.status == "SUBMITTED"
            ).count()
            hired = db.query(m.Application).filter(
                m.Application.user_id == user.id,
                m.Application.status == "HIRED"
            ).count()
            conversion_rate = round(hired / submitted * 100, 2) if submitted > 0 else 0
            
            return DashboardMetrics(
                total_users=total_users,
                total_jobs=total_jobs,
                total_applications=total_applications,
                total_agencies=total_agencies,
                applications_by_status=applications_by_status,
                recent_activity=[],
                conversion_rate=conversion_rate,
            )


# ============================================
# Mutations
# ============================================

@strawberry.type
class Mutation:
    @strawberry.mutation
    async def create_job(self, info, input: CreateJobInput) -> Job:
        """Create a new job."""
        user = info.context.get("user")
        if not user:
            raise Exception("Authentication required")
        
        with SessionLocal() as db:
            job = m.Job(
                user_id=user.id,
                title=input.title,
                company=input.company,
                location=input.location,
                description=input.description,
                url=input.url,
                skills=input.skills,
                details={"work_mode": input.work_mode, "employment_type": input.employment_type},
                lifecycle_status="DRAFT",
                approval_status="DRAFT",
            )
            db.add(job)
            db.commit()
            db.refresh(job)
            
            # Publish event
            from backend.events import create_event, JobEvents, event_bus
            event = create_event(
                JobEvents.CREATED, job.id, "Job",
                {"title": job.title, "company": job.company},
                user_id=user.id
            )
            await event_bus.publish(event)
            
            return Job.from_model(job)

    @strawberry.mutation
    async def update_application_status(self, info, input: UpdateApplicationStatusInput) -> Application:
        """Update application status."""
        user = info.context.get("user")
        if not user:
            raise Exception("Authentication required")
        
        with SessionLocal() as db:
            app = db.query(m.Application).filter(
                m.Application.id == input.application_id,
                m.Application.user_id == user.id
            ).first()
            if not app:
                raise Exception("Application not found")
            
            app.status = input.status
            app.evidence = input.evidence or app.evidence
            
            # Add event
            db.add(m.ApplicationEvent(
                user_id=user.id,
                application_id=app.id,
                status=input.status,
                note=input.note,
            ))
            db.commit()
            db.refresh(app)
            
            # Publish event
            from backend.events import create_event, ApplicationEvents, event_bus
            event = create_event(
                ApplicationEvents.STATUS_CHANGED, app.id, "Application",
                {"status": input.status, "note": input.note},
                user_id=user.id
            )
            await event_bus.publish(event)
            
            return Application.from_model(app)

    @strawberry.mutation
    async def submit_application(self, info, application_id: str) -> Application:
        """Submit application to employer."""
        user = info.context.get("user")
        if not user:
            raise Exception("Authentication required")
        
        with SessionLocal() as db:
            app = db.query(m.Application).filter(
                m.Application.id == application_id,
                m.Application.user_id == user.id
            ).first()
            if not app:
                raise Exception("Application not found")
            
            if app.status not in {"SHORTLISTED", "INFO_REQUESTED"}:
                raise Exception("Application cannot be submitted from current state")
            
            app.status = "SUBMITTED"
            app.applied_at = datetime.utcnow()
            db.add(m.ApplicationEvent(
                user_id=user.id,
                application_id=app.id,
                status="SUBMITTED",
                note="Candidate explicitly submitted this application.",
            ))
            db.commit()
            db.refresh(app)
            
            # Publish event
            from backend.events import create_event, ApplicationEvents, event_bus
            event = create_event(
                ApplicationEvents.SUBMITTED, app.id, "Application",
                {"status": "SUBMITTED"},
                user_id=user.id
            )
            await event_bus.publish(event)
            
            return Application.from_model(app)


# ============================================
# Subscriptions (Real-time)
# ============================================

@strawberry.type
class Subscription:
    @strawberry.subscription
    async def job_updates(self, info, job_id: Optional[str] = None) -> AsyncGenerator[RealTimeUpdate, None]:
        """Subscribe to job updates."""
        user = info.context.get("user")
        if not user:
            return
        
        queue = asyncio.Queue()
        
        async def handler(event: DomainEvent):
            if job_id and event.aggregate_id != job_id:
                return
            if event.aggregate_type != "Job":
                return
            await queue.put(RealTimeUpdate(
                event_type=event.event_type,
                aggregate_id=event.aggregate_id,
                aggregate_type=event.aggregate_type,
                payload=json.dumps(event.payload),
                timestamp=event.timestamp,
                user_id=event.metadata.get("user_id"),
            ))
        
        # Subscribe to job events
        event_types = [
            JobEvents.CREATED, JobEvents.UPDATED, JobEvents.PUBLISHED,
            JobEvents.CLOSED, JobEvents.EXPIRED, JobEvents.APPROVED, JobEvents.REJECTED
        ]
        
        for et in event_types:
            event_bus.subscribe(et, handler)
        
        try:
            while True:
                update = await queue.get()
                yield update
        finally:
            for et in event_types:
                # Note: In production, need proper unsubscription
                pass

    @strawberry.subscription
    async def application_updates(self, info, application_id: Optional[str] = None) -> AsyncGenerator[RealTimeUpdate, None]:
        """Subscribe to application updates."""
        user = info.context.get("user")
        if not user:
            return
        
        queue = asyncio.Queue()
        
        async def handler(event: DomainEvent):
            if application_id and event.aggregate_id != application_id:
                return
            if event.aggregate_type != "Application":
                return
            await queue.put(RealTimeUpdate(
                event_type=event.event_type,
                aggregate_id=event.aggregate_id,
                aggregate_type=event.aggregate_type,
                payload=json.dumps(event.payload),
                timestamp=event.timestamp,
                user_id=event.metadata.get("user_id"),
            ))
        
        event_types = [
            ApplicationEvents.CREATED, ApplicationEvents.SUBMITTED,
            ApplicationEvents.STATUS_CHANGED, ApplicationEvents.WITHDRAWN,
            ApplicationEvents.INTERVIEW_SCHEDULED, ApplicationEvents.OFFER_EXTENDED,
            ApplicationEvents.OFFER_ACCEPTED, ApplicationEvents.OFFER_DECLINED,
            ApplicationEvents.HIRED, ApplicationEvents.REJECTED,
        ]
        
        for et in event_types:
            event_bus.subscribe(et, handler)
        
        try:
            while True:
                update = await queue.get()
                yield update
        finally:
            pass

    @strawberry.subscription
    async def notifications(self, info) -> AsyncGenerator[RealTimeUpdate, None]:
        """Subscribe to user notifications."""
        user = info.context.get("user")
        if not user:
            return
        
        queue = asyncio.Queue()
        
        async def handler(event: DomainEvent):
            if event.metadata.get("user_id") != user.id:
                return
            if event.aggregate_type != "Notification":
                return
            await queue.put(RealTimeUpdate(
                event_type=event.event_type,
                aggregate_id=event.aggregate_id,
                aggregate_type=event.aggregate_type,
                payload=json.dumps(event.payload),
                timestamp=event.timestamp,
                user_id=event.metadata.get("user_id"),
            ))
        
        event_bus.subscribe(NotificationEvents.CREATED, handler)
        event_bus.subscribe(NotificationEvents.DELIVERED, handler)
        
        try:
            while True:
                update = await queue.get()
                yield update
        finally:
            pass

    @strawberry.subscription
    async def system_alerts(self, info) -> AsyncGenerator[RealTimeUpdate, None]:
        """Subscribe to system alerts (admin only)."""
        user = info.context.get("user")
        if not user or not (user.is_admin or user.primary_role in ["admin", "super_admin"]):
            return
        
        queue = asyncio.Queue()
        
        async def handler(event: DomainEvent):
            await queue.put(RealTimeUpdate(
                event_type=event.event_type,
                aggregate_id=event.aggregate_id,
                aggregate_type=event.aggregate_type,
                payload=json.dumps(event.payload),
                timestamp=event.timestamp,
                user_id=event.metadata.get("user_id"),
            ))
        
        event_bus.subscribe(SystemEvents.ALERT_FIRED, handler)
        event_bus.subscribe(SystemEvents.ALERT_RESOLVED, handler)
        event_bus.subscribe(SystemEvents.HEALTH_CHECK_FAILED, handler)
        
        try:
            while True:
                update = await queue.get()
                yield update
        finally:
            pass


# ============================================
# Schema & Router
# ============================================

schema = strawberry.Schema(
    query=Query,
    mutation=Mutation,
    subscription=Subscription,
)

graphql_app = GraphQLRouter(
    schema,
    path="/graphql",
    graphql_ide="apollo-sandbox",
)