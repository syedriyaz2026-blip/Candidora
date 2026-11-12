from datetime import timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import func, select

from backend import models as m
from backend import schemas as s
from backend.assessment_engine import (
    assessment_session_payload,
    close_proctoring,
    record_consent,
    record_response,
    score_session,
    start_proctoring,
    validate_round_config,
)
from backend.candidate_lifecycle import ensure_onboarding_case, record_candidate_status
from backend.db import get_db
from backend.interviews import add_event, build_report, candidate_session, completion_is_valid, require_latest_attempt
from backend.rbac import can_access_agency, can_access_organization, user_has_role
from backend.recruiting_views import agency_job_view
from backend.recruitment_policy import PUBLIC_JOB_STATES
from backend.security import agency_membership, audit, current_user, owned, public
from backend.security import workspace_user as company_user
from backend.services import (
    create_application,
    event,
    import_job,
    match_job,
    notify,
    prepare_application,
    quota,
    record_application_decision,
)

router = APIRouter(prefix="/api", tags=["Jobs and applications"])


def job_views(db, jobs, role_id=None):
    """Build job cards with batched enrichment queries for list endpoints."""
    if not jobs:
        return []
    job_ids = [job.id for job in jobs]
    user_id = jobs[0].user_id
    match_query = select(m.Match).where(m.Match.user_id == user_id, m.Match.job_id.in_(job_ids))
    if role_id:
        match_query = match_query.where(m.Match.role_id == role_id)
    matches_by_job = {}
    for match in db.scalars(match_query.order_by(m.Match.score.desc())).all():
        matches_by_job.setdefault(match.job_id, []).append(match)
    sources_by_job = {}
    for row in db.execute(
        select(m.JobSource.job_id, m.Source.name, m.Source.adapter, m.JobSource.url)
        .join(m.Source, m.Source.id == m.JobSource.source_id)
        .where(m.JobSource.job_id.in_(job_ids), m.Source.user_id == user_id)
    ).all():
        sources_by_job.setdefault(row.job_id, []).append({"name": row.name, "adapter": row.adapter, "url": row.url})
    applications_by_job = {
        application.job_id: application
        for application in db.scalars(
            select(m.Application).where(m.Application.user_id == user_id, m.Application.job_id.in_(job_ids))
        ).all()
    }
    result = []
    for job in jobs:
        data = public(job)
        matches = matches_by_job.get(job.id, [])
        data["matches"] = [public(match) for match in matches]
        data["score"] = matches[0].score if matches else None
        data["sources"] = sources_by_job.get(job.id, [])
        application = applications_by_job.get(job.id)
        data["application_id"] = application.id if application else None
        data["status"] = application.status if application else "DISCOVERED"
        result.append(data)
    return result


def job_view(db, job, role_id=None):
    return job_views(db, [job], role_id)[0]


def public_agency_job_view(db, job, user_id):
    result = agency_job_view(db, job)
    application = db.scalar(
        select(m.Application).where(m.Application.user_id == user_id, m.Application.job_id == job.id)
    )
    result["application_id"] = application.id if application else None
    result["status"] = application.status if application else "DISCOVERED"
    result["score"] = None
    result["matches"] = []
    result["sources"] = []
    return result


def _interview_actor_session(db, application_id, session_id, user, *, allow_candidate=True):
    """Authorize candidate self-service and hiring-side scheduling safely.

    The legacy candidate endpoint remains compatible for candidate-owned
    sessions, while company HR users may schedule/no-show sessions belonging
    to jobs in their organization.  Neither path exposes another tenant's
    application.
    """

    session = db.get(m.InterviewSession, session_id)
    application = db.get(m.Application, application_id)
    if not session or not application or session.application_id != application.id:
        raise HTTPException(404, "Interview session not found")
    if allow_candidate and application.user_id == user.id:
        return session, application, db.get(m.InterviewRound, session.round_id)
    job = db.get(m.Job, application.job_id)
    is_platform_admin = user_has_role(db, user.id, "admin") or user_has_role(db, user.id, "super_admin")
    is_company_member = bool(
        user.account_type == "company" and user.organization_id and job and job.organization_id == user.organization_id
    )
    if not (is_platform_admin or is_company_member):
        raise HTTPException(404, "Interview session not found")
    return session, application, db.get(m.InterviewRound, session.round_id)


@router.get("/jobs")
def jobs(
    q: str = "",
    role_id: str | None = None,
    source_id: str | None = None,
    min_score: float = Query(default=0, ge=0, le=100),
    work_mode: str = "",
    saved_only: bool = False,
    show_ignored: bool = False,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    user=Depends(company_user),
    db=Depends(get_db),
):
    statement = select(m.Job).where(m.Job.user_id == user.id)
    saved_ids = None
    if saved_only:
        saved_setting = db.scalar(
            select(m.SystemSetting).where(m.SystemSetting.user_id == user.id, m.SystemSetting.key == "saved_jobs")
        )
        saved_ids = saved_setting.value.get("items", []) if saved_setting else []
        statement = (
            statement.where(m.Job.id.in_(saved_ids)) if saved_ids else statement.where(m.Job.id == "__no_saved_jobs__")
        )
    if not show_ignored:
        statement = statement.where(m.Job.ignored.is_(False))
    if q:
        text = "%" + q.replace("%", "\\%").replace("_", "\\_") + "%"
        statement = statement.where(
            m.Job.title.ilike(text, escape="\\")
            | m.Job.company.ilike(text, escape="\\")
            | m.Job.location.ilike(text, escape="\\")
        )
    if role_id or min_score:
        match_ids = select(m.Match.job_id).where(m.Match.user_id == user.id, m.Match.score >= min_score)
        if role_id:
            owned(db, m.Role, role_id, user.id)
            match_ids = match_ids.where(m.Match.role_id == role_id)
        statement = statement.where(m.Job.id.in_(match_ids))
    if source_id:
        statement = statement.where(m.Job.id.in_(select(m.JobSource.job_id).where(m.JobSource.source_id == source_id)))
    if work_mode:
        statement = statement.where(m.Job.details["work_mode"].as_string() == work_mode)
    personal_total = db.scalar(select(func.count()).select_from(statement.subquery()))
    personal_rows = db.scalars(
        statement.order_by(m.Job.created_at.desc(), m.Job.id.desc()).limit(page * page_size)
    ).all()
    public_rows = []
    public_total = 0
    if not role_id and min_score == 0 and not source_id:
        public_statement = select(m.Job).where(
            m.Job.user_id != user.id,
            m.Job.posting_type.in_(["AGENCY", "COMPANY"]),
            m.Job.hiring_mode.in_(["DIRECT_ONLY", "DIRECT_AND_AGENCY"]),
            m.Job.lifecycle_status.in_(PUBLIC_JOB_STATES),
            m.Job.approval_status == "APPROVED",
            m.Job.ignored.is_(False),
            (m.Job.expires_at.is_(None) | (m.Job.expires_at > m.utcnow())),
            (m.Job.application_deadline.is_(None) | (m.Job.application_deadline > m.utcnow())),
        )
        if saved_only:
            public_statement = public_statement.where(m.Job.id.in_(saved_ids or ["__no_saved_jobs__"]))
        if q:
            text = "%" + q.replace("%", "\\%").replace("_", "\\_") + "%"
            public_statement = public_statement.where(
                m.Job.title.ilike(text, escape="\\")
                | m.Job.company.ilike(text, escape="\\")
                | m.Job.location.ilike(text, escape="\\")
            )
        if work_mode:
            public_statement = public_statement.where(m.Job.details["work_mode"].as_string() == work_mode)
        public_total = db.scalar(select(func.count()).select_from(public_statement.subquery()))
        public_rows = db.scalars(
            public_statement.order_by(m.Job.published_at.desc(), m.Job.created_at.desc(), m.Job.id.desc()).limit(
                page * page_size
            )
        ).all()
    combined = [(row.created_at, job_views(db, [row], role_id)[0]) for row in personal_rows]
    combined += [
        ((row.published_at or row.created_at), public_agency_job_view(db, row, user.id)) for row in public_rows
    ]
    combined.sort(key=lambda item: (item[0], item[1]["id"]), reverse=True)
    items = [item[1] for item in combined[(page - 1) * page_size : page * page_size]]
    return {"items": items, "total": personal_total + public_total, "page": page, "page_size": page_size}


@router.post("/jobs/import", status_code=201)
def add_job(data: s.JobInput, user=Depends(company_user), db=Depends(get_db)):
    job, created = import_job(db, user.id, data)
    for role in db.scalars(select(m.Role).where(m.Role.user_id == user.id, m.Role.enabled.is_(True))).all():
        match_job(db, user.id, job, role)
    audit(db, user.id, "job.imported" if created else "job.deduplicated", job.id)
    db.commit()
    return {**job_view(db, job), "created": created}


@router.get("/jobs/{job_id}")
def get_job(job_id: str, user=Depends(company_user), db=Depends(get_db)):
    job = db.scalar(select(m.Job).where(m.Job.id == job_id, m.Job.user_id == user.id))
    if job:
        return job_view(db, job)
    public_job = db.scalar(
        select(m.Job).where(
            m.Job.id == job_id,
            m.Job.posting_type.in_(["AGENCY", "COMPANY"]),
            m.Job.lifecycle_status.in_(PUBLIC_JOB_STATES),
            m.Job.approval_status == "APPROVED",
            m.Job.ignored.is_(False),
            (m.Job.expires_at.is_(None) | (m.Job.expires_at > m.utcnow())),
            (m.Job.application_deadline.is_(None) | (m.Job.application_deadline > m.utcnow())),
        )
    )
    if not public_job:
        raise HTTPException(404, "Record not found")
    return public_agency_job_view(db, public_job, user.id)


@router.get("/jobs/{job_id}/contacts")
def contact_suggestions(job_id: str, user=Depends(company_user), db=Depends(get_db)):
    from backend.contact_finder import business_contacts

    return business_contacts(owned(db, m.Job, job_id, user.id))


@router.get("/jobs/{job_id}/similar")
def similar_jobs(job_id: str, user=Depends(company_user), db=Depends(get_db)):
    job = db.scalar(select(m.Job).where(m.Job.id == job_id, m.Job.user_id == user.id))
    if not job:
        job = db.scalar(
            select(m.Job).where(
                m.Job.id == job_id,
                m.Job.posting_type.in_(["AGENCY", "COMPANY"]),
                m.Job.lifecycle_status.in_(PUBLIC_JOB_STATES),
                m.Job.approval_status == "APPROVED",
                m.Job.ignored.is_(False),
                (m.Job.expires_at.is_(None) | (m.Job.expires_at > m.utcnow())),
                (m.Job.application_deadline.is_(None) | (m.Job.application_deadline > m.utcnow())),
            )
        )
    if not job:
        raise HTTPException(404, "Record not found")
    terms = [term for term in job.title.split() if len(term) > 3][:4]
    statement = select(m.Job).where(
        m.Job.id != job.id,
        m.Job.ignored.is_(False),
        (m.Job.user_id == user.id)
        | (
            (m.Job.posting_type.in_(["AGENCY", "COMPANY"]))
            & (m.Job.hiring_mode.in_(["DIRECT_ONLY", "DIRECT_AND_AGENCY"]))
            & (m.Job.lifecycle_status.in_(PUBLIC_JOB_STATES))
            & (m.Job.approval_status == "APPROVED")
            & (m.Job.expires_at.is_(None) | (m.Job.expires_at > m.utcnow()))
            & (m.Job.application_deadline.is_(None) | (m.Job.application_deadline > m.utcnow()))
        ),
    )
    if job.details.get("work_mode"):
        statement = statement.where(m.Job.details["work_mode"].as_string() == job.details["work_mode"])
    if terms:
        text_term = "%" + terms[0].replace("%", "\\%").replace("_", "\\_") + "%"
        statement = statement.where(
            m.Job.title.ilike(text_term, escape="\\") | m.Job.company.ilike(text_term, escape="\\")
        )
    rows = db.scalars(statement.order_by(m.Job.created_at.desc(), m.Job.id.desc()).limit(6)).all()
    return [job_view(db, row) if row.user_id == user.id else public_agency_job_view(db, row, user.id) for row in rows]


@router.post("/jobs/{job_id}/ignore")
def ignore_job(job_id: str, user=Depends(company_user), db=Depends(get_db)):
    job = owned(db, m.Job, job_id, user.id)
    job.ignored = not job.ignored
    db.commit()
    return public(job)


@router.post("/matches/{role_id}/recalculate")
def recalculate(role_id: str, user=Depends(company_user), db=Depends(get_db)):
    role = owned(db, m.Role, role_id, user.id)
    jobs = db.scalars(select(m.Job).where(m.Job.user_id == user.id)).all()
    for job in jobs:
        match_job(db, user.id, job, role)
    db.commit()
    return {"matched": len(jobs)}


def application_view(db, row, detailed=False):
    result = public(row)
    result["job"] = public(db.get(m.Job, row.job_id))
    result["role"] = public(db.get(m.Role, row.role_id))
    match = db.scalar(select(m.Match).where(m.Match.job_id == row.job_id, m.Match.role_id == row.role_id))
    snapshot = row.match_snapshot if row.match_snapshot else (match.explanation if match else None)
    result["score"] = row.match_score if row.match_score is not None else (match.score if match else None)
    result["match"] = {**public(match), "score": row.match_score, "explanation": snapshot} if match else None
    if isinstance(snapshot, dict):
        result["eligibility_decision"] = row.match_decision or snapshot.get("eligibility_decision", "MANUAL_REVIEW")
    else:
        result["eligibility_decision"] = "MANUAL_REVIEW"
    stage = db.get(m.RecruitmentStage, row.stage_id) if row.stage_id else None
    result["stage"] = public(stage) if stage else None
    result["workflow"] = [
        public(item)
        for item in db.scalars(
            select(m.RecruitmentStage)
            .where(m.RecruitmentStage.job_id == row.job_id, m.RecruitmentStage.active.is_(True))
            .order_by(m.RecruitmentStage.position)
        ).all()
    ]
    offer = db.scalar(select(m.Offer).where(m.Offer.application_id == row.id))
    result["offer"] = public(offer) if offer else None
    if detailed:
        result["events"] = [
            public(e)
            for e in db.scalars(
                select(m.ApplicationEvent)
                .where(m.ApplicationEvent.application_id == row.id)
                .order_by(m.ApplicationEvent.created_at)
            ).all()
        ]
        result["decisions"] = [
            {**public(decision), "actor": public(db.get(m.User, decision.actor_user_id))}
            for decision in db.scalars(
                select(m.ApplicationDecision)
                .where(m.ApplicationDecision.application_id == row.id)
                .order_by(m.ApplicationDecision.created_at)
            ).all()
        ]
    return result


def _admin_application_access(db, user, job):
    """An admin role is not a platform-wide application-data grant."""
    if not job:
        return False
    grants = db.scalars(
        select(m.UserRole)
        .join(m.SystemRole, m.SystemRole.id == m.UserRole.role_id)
        .join(m.RolePermission, m.RolePermission.role_id == m.UserRole.role_id)
        .join(m.Permission, m.Permission.id == m.RolePermission.permission_id)
        .where(m.UserRole.user_id == user.id, m.SystemRole.name == "admin", m.Permission.name == "applications.read")
    ).all()
    resource_scopes = {("job", job.id), ("assigned_job", job.id)}
    if job.organization_id:
        resource_scopes.add(("organization", job.organization_id))
    if job.agency_id:
        resource_scopes.add(("agency", job.agency_id))
    for grant in grants:
        if (grant.scope_type, grant.scope_id) in resource_scopes:
            return True
        if (
            grant.scope_type is None
            and grant.scope_id is None
            and (
                (job.organization_id and can_access_organization(db, user.id, job.organization_id))
                or (job.agency_id and can_access_agency(db, user.id, job.agency_id))
            )
        ):
            return True
    return False


def accessible_application(db, application_id, user):
    row = db.get(m.Application, application_id)
    if not row:
        raise HTTPException(404, "Application not found")
    if row.user_id == user.id:
        return row
    job = db.get(m.Job, row.job_id)
    if user_has_role(db, user.id, "super_admin"):
        return row
    if user_has_role(db, user.id, "admin"):
        if _admin_application_access(db, user, job):
            return row
        raise HTTPException(404, "Application not found")
    if job and user.account_type == "agency" and job.agency_id:
        agency_membership(db, user, job.agency_id)
        if job.organization_id and not db.scalar(
            select(m.ClientContract).where(
                m.ClientContract.client_organization_id == job.organization_id,
                m.ClientContract.agency_id == job.agency_id,
                m.ClientContract.status == "ACTIVE",
                (m.ClientContract.end_date.is_(None) | (m.ClientContract.end_date > m.utcnow())),
            )
        ):
            raise HTTPException(404, "Application not found")
        return row
    if job and user.account_type == "agency" and not job.agency_id:
        share = db.scalar(
            select(m.AgencyJobShare).where(
                m.AgencyJobShare.job_id == job.id,
                m.AgencyJobShare.status == "ACTIVE",
            )
        )
        if not share:
            raise HTTPException(404, "Application not found")
        agency_membership(db, user, share.agency_id)
        if not db.scalar(
            select(m.ClientContract).where(
                m.ClientContract.id == share.contract_id,
                m.ClientContract.client_organization_id == job.organization_id,
                m.ClientContract.agency_id == share.agency_id,
                m.ClientContract.status == "ACTIVE",
                (m.ClientContract.end_date.is_(None) | (m.ClientContract.end_date > m.utcnow())),
            )
        ):
            raise HTTPException(404, "Application not found")
        return row
    if job and user.account_type == "company" and job.organization_id == user.organization_id:
        return row
    if job and user.account_type == "agency" and job.user_id == user.id:
        return row
    raise HTTPException(404, "Application not found")


@router.get("/applications")
def applications(role_id: str | None = None, status: str | None = None, user=Depends(company_user), db=Depends(get_db)):
    statement = select(m.Application).where(m.Application.user_id == user.id)
    if role_id:
        statement = statement.where(m.Application.role_id == role_id)
    if status:
        statement = statement.where(m.Application.status == status)
    return [application_view(db, row) for row in db.scalars(statement.order_by(m.Application.updated_at.desc())).all()]


@router.post("/applications", status_code=201)
def shortlist(data: s.ApplicationInput, user=Depends(company_user), db=Depends(get_db)):
    row = create_application(db, user.id, data.job_id, data.role_id)
    if user.account_type == "candidate" and user.candidate_status not in {"EMPLOYEE", "ONBOARDING"}:
        record_candidate_status(
            db,
            user,
            "APPLICANT",
            note="Candidate added an opportunity to the application workflow.",
            application_id=row.id,
            validate=False,
        )
    db.commit()
    return application_view(db, row, True)


@router.post("/jobs/{job_id}/agency-consent", status_code=201)
def grant_agency_consent(
    job_id: str,
    data: s.AgencyConsentInput,
    user=Depends(current_user),
    db=Depends(get_db),
):
    """Let a candidate authorize one accepted agency to represent one application."""
    if user.account_type != "candidate" and not user_has_role(db, user.id, "candidate"):
        raise HTTPException(403, "Only candidate accounts can grant agency representation consent")
    job = db.scalar(
        select(m.Job).where(
            m.Job.id == job_id,
            m.Job.posting_type == "COMPANY",
            m.Job.hiring_mode.in_(["AGENCY_ONLY", "DIRECT_AND_AGENCY"]),
        )
    )
    if not job:
        raise HTTPException(404, "Company job not found")
    share = db.scalar(
        select(m.AgencyJobShare).where(
            m.AgencyJobShare.job_id == job.id,
            m.AgencyJobShare.agency_id == data.agency_id,
            m.AgencyJobShare.status == "ACTIVE",
        )
    )
    if not share or (share.submission_deadline and share.submission_deadline <= m.utcnow()):
        raise HTTPException(404, "This agency is not currently accepting candidates for the job")
    application = create_application(db, user.id, job.id, data.role_id, allow_agency_only=True)
    if application.applied_at and application.source_type != "AGENCY":
        raise HTTPException(409, "A direct application was already submitted for this job")
    application.source_type = "AGENCY"
    application.submitted_by = "candidate"
    application.current_owner = "candidate"
    application.candidate_consent = "GRANTED"
    consent = db.scalar(
        select(m.CandidateShareConsent).where(
            m.CandidateShareConsent.candidate_user_id == user.id,
            m.CandidateShareConsent.application_id == application.id,
            m.CandidateShareConsent.target_type == "AGENCY",
            m.CandidateShareConsent.target_id == data.agency_id,
        )
    )
    if not consent:
        consent = m.CandidateShareConsent(
            candidate_user_id=user.id,
            application_id=application.id,
            job_id=job.id,
            target_type="AGENCY",
            target_id=data.agency_id,
            organization_id=job.organization_id,
            agency_id=data.agency_id,
            resume_id=application.resume_id,
        )
    consent.status = "GRANTED"
    consent.scope = data.scope
    consent.consent_types = data.consent_types or [
        "CONTACT_CANDIDATE",
        "STORE_PROFILE",
        "REPRESENT_CANDIDATE",
        "SHARE_PROFILE",
        "SHARE_RESUME",
        "SHARE_CONTACT_DETAILS",
        "SCHEDULE_INTERVIEWS",
    ]
    consent.consent_method = "candidate_portal"
    consent.consent_version = "v1"
    consent.granted_at = m.utcnow()
    consent.revoked_at = None
    consent.revoked_by = None
    db.add(consent)
    audit(db, user.id, "candidate.agency_representation.granted", consent.id, job_id=job.id, agency_id=data.agency_id)
    db.commit()
    db.refresh(consent)
    return {
        "id": consent.id,
        "application_id": application.id,
        "job_id": job.id,
        "agency_id": data.agency_id,
        "status": consent.status,
        "scope": consent.scope,
    }


@router.delete("/jobs/{job_id}/agency-consent/{agency_id}")
def revoke_agency_consent(
    job_id: str,
    agency_id: str,
    user=Depends(current_user),
    db=Depends(get_db),
):
    if user.account_type != "candidate" and not user_has_role(db, user.id, "candidate"):
        raise HTTPException(403, "Only candidate accounts can revoke agency representation consent")
    consent = db.scalar(
        select(m.CandidateShareConsent)
        .join(m.Application, m.Application.id == m.CandidateShareConsent.application_id)
        .where(
            m.CandidateShareConsent.candidate_user_id == user.id,
            m.CandidateShareConsent.job_id == job_id,
            m.CandidateShareConsent.agency_id == agency_id,
            m.CandidateShareConsent.status == "GRANTED",
        )
    )
    if not consent:
        raise HTTPException(404, "Agency consent not found")
    application = db.get(m.Application, consent.application_id)
    if application and application.status not in {"SHORTLISTED", "SUBMITTED", "ON_HOLD"}:
        raise HTTPException(409, "Agency consent cannot be revoked after this application advances")
    consent.status = "REVOKED"
    consent.revoked_at = m.utcnow()
    consent.revoked_by = user.id
    if application:
        previous = application.status
        application.candidate_consent = "REVOKED"
        if application.source_type == "AGENCY" and application.status in {"SHORTLISTED", "SUBMITTED", "ON_HOLD"}:
            event(db, application, "WITHDRAWN", "Candidate revoked agency representation consent.")
            db.add(
                m.ApplicationDecision(
                    application_id=application.id,
                    actor_user_id=user.id,
                    from_status=previous,
                    to_status="WITHDRAWN",
                    reason="Candidate revoked agency representation consent.",
                )
            )
    audit(db, user.id, "candidate.agency_representation.revoked", consent.id, job_id=job_id, agency_id=agency_id)
    db.commit()
    return {"id": consent.id, "status": consent.status, "application_id": consent.application_id}


@router.post("/applications/{application_id}/submit")
def submit_application(application_id: str, user=Depends(company_user), db=Depends(get_db)):
    row = owned(db, m.Application, application_id, user.id)
    if row.status not in {"SHORTLISTED", "INFO_REQUESTED"}:
        raise HTTPException(409, "This application cannot be submitted from its current state")
    if row.match_decision == "NOT_ELIGIBLE":
        raise HTTPException(409, "The current match is below the eligibility threshold; request manual review first")
    job = db.get(m.Job, row.job_id)
    if (
        not job
        or job.lifecycle_status in {"CLOSED", "ARCHIVED", "EXPIRED"}
        or (job.posting_type in {"AGENCY", "COMPANY"} and job.lifecycle_status not in PUBLIC_JOB_STATES)
        or (job.expires_at and job.expires_at <= m.utcnow())
        or (job.application_deadline and job.application_deadline <= m.utcnow())
    ):
        raise HTTPException(409, "This job is no longer accepting applications")
    event(db, row, "SUBMITTED", "Candidate explicitly submitted this application.")
    row.applied_at = row.applied_at or m.utcnow()
    db.add(
        m.Notification(
            user_id=row.user_id,
            title="Application submitted",
            body="Your application was submitted for recruiter review.",
            href=f"/applications/{row.id}",
            category="application",
        )
    )
    db.commit()
    return application_view(db, row, True)


@router.get("/applications/{application_id}")
def get_application(application_id: str, user=Depends(current_user), db=Depends(get_db)):
    return application_view(db, accessible_application(db, application_id, user), True)


@router.post("/applications/{application_id}/manual-review", status_code=202)
def request_manual_review(
    application_id: str, data: s.ManualReviewRequest, user=Depends(company_user), db=Depends(get_db)
):
    row = owned(db, m.Application, application_id, user.id)
    if row.status in {"HIRED", "WITHDRAWN"}:
        raise HTTPException(409, "This application can no longer request review")
    previous = row.status
    row.status = "MANUAL_REVIEW"
    db.add(
        m.ApplicationDecision(
            application_id=row.id,
            actor_user_id=user.id,
            from_status=previous,
            to_status="MANUAL_REVIEW",
            reason=data.reason,
        )
    )
    event(db, row, "MANUAL_REVIEW", "Candidate requested a human review of the matching decision.")
    job = db.get(m.Job, row.job_id)
    if job and job.user_id != user.id:
        notify(
            db,
            job.user_id,
            "Manual review requested",
            f"A candidate requested a human review for {job.title}.",
            "/agency",
            "application",
        )
    if job and job.organization_id and job.organization_id != getattr(user, "organization_id", None):
        org_members = db.scalars(
            select(m.User).where(m.User.organization_id == job.organization_id, m.User.id != user.id)
        ).all()
        for member in org_members:
            notify(
                db,
                member.id,
                "Manual review requested",
                f"A candidate requested a human review for {job.title}.",
                "/company",
                "application",
            )
    db.commit()
    return application_view(db, row, True)


@router.post("/applications/{application_id}/offer/decision")
def decide_offer(application_id: str, data: s.OfferDecisionInput, user=Depends(company_user), db=Depends(get_db)):
    application = owned(db, m.Application, application_id, user.id)
    offer = db.scalar(select(m.Offer).where(m.Offer.application_id == application.id))
    if not offer or offer.status != "SENT":
        raise HTTPException(409, "There is no offer awaiting your response")
    if offer.agency_id is None and offer.approval_status != "APPROVED":
        raise HTTPException(409, "Offer approvals are not complete")
    if offer.expires_at and offer.expires_at <= m.utcnow():
        raise HTTPException(409, "This offer has expired")
    job = db.get(m.Job, application.job_id)
    target_status = "OFFER_ACCEPTED" if data.decision == "ACCEPT" else "OFFER_DECLINED"
    record_application_decision(db, application, user, target_status, data.note)
    offer.status = "ACCEPTED" if data.decision == "ACCEPT" else "DECLINED"
    offer.response_note = data.note
    if data.decision == "ACCEPT":
        job = job or db.get(m.Job, application.job_id)
        if job and job.organization_id:
            ensure_onboarding_case(db, offer, application, job)
            for hr_user in db.scalars(
                select(m.User).where(m.User.organization_id == job.organization_id, m.User.id != user.id)
            ).all():
                notify(
                    db,
                    hr_user.id,
                    "Offer accepted",
                    f"The candidate accepted the offer for {job.title}. Start onboarding when ready.",
                    "/hr",
                    "onboarding",
                )
        if user.account_type == "candidate" and user.candidate_status != "EMPLOYEE":
            record_candidate_status(
                db,
                user,
                "OFFER_ACCEPTED",
                note="Candidate accepted an offer.",
                application_id=application.id,
                offer_id=offer.id,
                validate=False,
            )
    if job and job.agency_id:
        notify(
            db,
            job.user_id,
            "Candidate responded to offer",
            f"A candidate {offer.status.lower()} the offer for {offer.title}.",
            "/agency",
            "application",
        )
    audit(db, user.id, "candidate.offer." + offer.status.lower(), offer.id, application_id=application.id)
    db.commit()
    result = application_view(db, application, True)
    return result


@router.get("/applications/{application_id}/interviews")
def application_interviews(application_id: str, user=Depends(company_user), db=Depends(get_db)):
    row = owned(db, m.Application, application_id, user.id)
    sessions = db.scalars(
        select(m.InterviewSession)
        .where(m.InterviewSession.application_id == row.id)
        .order_by(m.InterviewSession.created_at, m.InterviewSession.attempt)
    ).all()
    result = []
    for session in sessions:
        report = db.scalar(select(m.InterviewReport).where(m.InterviewReport.session_id == session.id))
        reviews = db.scalars(
            select(m.InterviewReview)
            .where(m.InterviewReview.session_id == session.id)
            .order_by(m.InterviewReview.created_at)
        ).all()
        result.append(
            {
                **public(session),
                "is_latest_attempt": not any(
                    other.round_id == session.round_id and other.attempt > session.attempt for other in sessions
                ),
                "round": _candidate_round(db.get(m.InterviewRound, session.round_id)),
                "report": public(report) if report else None,
                "reviews": [
                    {
                        "decision": review.decision,
                        "reason": review.reason,
                        "feedback": review.feedback,
                        "score": review.score,
                        "created_at": review.created_at,
                    }
                    for review in reviews
                ],
            }
        )
    return result


@router.post("/applications/{application_id}/interviews/{session_id}/schedule")
def schedule_interview(
    application_id: str, session_id: str, data: s.InterviewScheduleInput, user=Depends(company_user), db=Depends(get_db)
):
    session, application, _ = _interview_actor_session(db, application_id, session_id, user)
    if application.user_id == user.id and session.status == "SCHEDULED":
        raise HTTPException(403, "Candidates cannot reschedule a confirmed interview")
    if session.status not in {"AUTHORIZED", "SCHEDULED"}:
        raise HTTPException(409, "This interview cannot be scheduled")
    had_calendar_sync = bool((session.evidence or {}).get("calendar_sync"))
    session.scheduled_for = data.scheduled_for.astimezone(timezone.utc).replace(tzinfo=None)
    session.status = "SCHEDULED"
    if had_calendar_sync:
        session.evidence = {key: value for key, value in session.evidence.items() if key != "calendar_sync"}
        add_event(db, session, "CALENDAR_SYNC_INVALIDATED", user.id, {"reason": "interview_rescheduled"})
    add_event(
        db,
        session,
        "SCHEDULED",
        user.id,
        {"scheduled_for": data.scheduled_for.isoformat(), "scheduled_by": user.id},
    )
    if application.user_id != user.id:
        db.add(
            m.Notification(
                user_id=application.user_id,
                title="Interview scheduled",
                body="Your hiring team scheduled the next interview round.",
                href=f"/applications/{application.id}",
                category="interview",
            )
        )
    db.commit()
    return public(session)


@router.get("/applications/{application_id}/interviews/{session_id}/calendar.ics")
def interview_calendar(application_id: str, session_id: str, user=Depends(company_user), db=Depends(get_db)):
    session, application, round_row = candidate_session(db, application_id, user.id, session_id)
    if session.status != "SCHEDULED" or not session.scheduled_for:
        raise HTTPException(409, "Only scheduled interviews can be added to a calendar")
    job = db.get(m.Job, application.job_id)
    start = session.scheduled_for.replace(tzinfo=timezone.utc)
    duration = int(round_row.config.get("duration_minutes") or 60)
    end = start + timedelta(minutes=max(15, min(duration, 480)))
    stamp = m.utcnow().replace(tzinfo=timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    def escape(value):
        return str(value or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")

    title = f"Candidora interview · {job.title if job else 'Interview'}"
    body = escape(round_row.config.get("instructions") or "Review your interview instructions before joining.")
    content = "\r\n".join(
        [
            "BEGIN:VCALENDAR",
            "VERSION:2.0",
            "PRODID:-//Candidora//Interview//EN",
            "BEGIN:VEVENT",
            f"UID:{session.id}@candidora",
            f"DTSTAMP:{stamp}",
            f"DTSTART:{start.strftime('%Y%m%dT%H%M%SZ')}",
            f"DTEND:{end.strftime('%Y%m%dT%H%M%SZ')}",
            f"SUMMARY:{escape(title)}",
            f"DESCRIPTION:{body}",
            "END:VEVENT",
            "END:VCALENDAR",
            "",
        ]
    )
    return Response(
        content,
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="candidora-interview-{session.id}.ics"'},
    )


@router.post("/applications/{application_id}/interviews/{session_id}/calendar-sync")
def sync_interview_calendar(
    application_id: str, session_id: str, data: s.CalendarSyncInput, user=Depends(company_user), db=Depends(get_db)
):
    session, application, round_row = candidate_session(db, application_id, user.id, session_id)
    if session.status != "SCHEDULED" or not session.scheduled_for:
        raise HTTPException(409, "Only scheduled interviews can be synced")
    existing_sync = (session.evidence or {}).get("calendar_sync", {})
    if existing_sync.get("provider") == data.provider and existing_sync.get("event_id"):
        return {
            "synced": True,
            "already_synced": True,
            "provider": data.provider,
            "event_id": existing_sync["event_id"],
        }
    connection = db.scalar(
        select(m.Connection).where(
            m.Connection.user_id == user.id, m.Connection.provider == data.provider, m.Connection.status == "CONNECTED"
        )
    )
    if not connection:
        raise HTTPException(409, "Connect the selected calendar provider before syncing")
    job = db.get(m.Job, application.job_id)
    start = session.scheduled_for.replace(tzinfo=timezone.utc)
    duration = int(round_row.config.get("duration_minutes") or 60)
    end = start + timedelta(minutes=max(15, min(duration, 480)))
    try:
        from backend.calendar_sync import create_event

        result = create_event(
            db,
            connection,
            f"Candidora interview · {job.title if job else 'Interview'}",
            round_row.config.get("instructions") or "Review your interview instructions.",
            start,
            end,
        )
    except Exception:
        raise HTTPException(502, "Calendar provider could not accept this event") from None
    if not isinstance(result, dict) or not result.get("id"):
        raise HTTPException(502, "Calendar provider did not confirm an event identifier")
    session.evidence = {
        **session.evidence,
        "calendar_sync": {"provider": data.provider, "event_id": result.get("id", "")},
    }
    add_event(db, session, "CALENDAR_SYNCED", user.id, {"provider": data.provider, "event_id": result.get("id", "")})
    db.commit()
    return {"synced": True, "provider": data.provider, "event_id": result.get("id", "")}


def _candidate_round(round_row):
    """Expose interview instructions without private question banks or keys."""
    payload = public(round_row)
    allowed = {
        "difficulty",
        "experience_level",
        "question_count",
        "duration_minutes",
        "subjects",
        "sections",
        "human_review",
        "proctoring",
        "camera",
        "microphone",
        "screen_share",
        "instructions",
    }
    payload["config"] = {key: value for key, value in (round_row.config or {}).items() if key in allowed}
    return payload


def _require_unexpired_interview(db, session, user):
    if session.expires_at and session.expires_at <= m.utcnow():
        session.status = "EXPIRED"
        close_proctoring(db, session)
        add_event(db, session, "EXPIRED", user.id, {"reason": "Session duration elapsed"})
        db.commit()
        raise HTTPException(409, "This interview session has expired")


@router.post("/applications/{application_id}/interviews/{session_id}/start")
def start_interview(
    application_id: str,
    session_id: str,
    data: s.InterviewStartInput = s.InterviewStartInput(),
    user=Depends(company_user),
    db=Depends(get_db),
):
    session, _, round_row = candidate_session(db, application_id, user.id, session_id)
    if session.status not in {"AUTHORIZED", "SCHEDULED", "IN_PROGRESS"}:
        raise HTTPException(409, "This interview session is not available")
    _require_unexpired_interview(db, session, user)
    proctoring_policy = round_row.config.get("proctoring") or {}
    requires_media = bool(
        round_row.config.get("camera")
        or round_row.config.get("microphone")
        or round_row.config.get("screen_share")
        or proctoring_policy.get("camera")
        or proctoring_policy.get("microphone")
        or proctoring_policy.get("screen_share")
    )
    if requires_media and not data.consent:
        raise HTTPException(422, "Explicit interview consent is required before requesting device access")
    if round_row.interview_type == "AI":
        if not data.consent:
            raise HTTPException(422, "Explicit consent is required before starting an AI screening")
        if not data.ai_disclosure_consent:
            raise HTTPException(422, "AI screening disclosure consent is required before starting this interview")
    if requires_media and not data.readiness.get("ready"):
        raise HTTPException(422, "Browser and device readiness must be confirmed before starting")
    config = validate_round_config(round_row.config, round_row.interview_type)
    # Preserve legacy top-level media flags while moving new sessions to the
    # explicit proctoring policy object.
    config["proctoring"] = {
        **config.get("proctoring", {}),
        **{
            key: bool(round_row.config.get(key))
            for key in ("camera", "microphone", "screen_share")
            if key in round_row.config
        },
    }
    round_row.config = config
    media_policy = {**round_row.config, **(round_row.config.get("proctoring") or {})}
    session.status = "IN_PROGRESS"
    session.started_at = session.started_at or m.utcnow()
    duration_minutes = round_row.config.get("duration_minutes")
    if duration_minutes and session.expires_at is None:
        from datetime import timedelta

        session.expires_at = m.utcnow() + timedelta(minutes=duration_minutes)
    session.evidence = {
        **session.evidence,
        "consent": data.consent,
        "ai_disclosure_consent": data.ai_disclosure_consent,
        "accessibility_request": data.accessibility_request,
        "language": data.language,
        "readiness": data.readiness,
    }
    for consent_type, granted in {
        "INTERVIEW": data.consent,
        "AI_DISCLOSURE": data.ai_disclosure_consent,
        "CAMERA": bool(data.readiness.get("camera"))
        if "camera" in data.readiness
        else bool(media_policy.get("camera")),
        "MICROPHONE": bool(data.readiness.get("microphone"))
        if "microphone" in data.readiness
        else bool(media_policy.get("microphone")),
        "SCREEN_SHARE": bool(data.readiness.get("screen_share"))
        if "screen_share" in data.readiness
        else bool(media_policy.get("screen_share")),
    }.items():
        record_consent(db, session, db.get(m.Application, application_id), consent_type, granted, data.readiness)
    start_proctoring(db, session, db.get(m.Application, application_id), config, data.consent)
    assessment_payload = assessment_session_payload(db, session, db.get(m.Application, application_id), round_row)
    add_event(
        db,
        session,
        "STARTED",
        user.id,
        {
            "interview_type": round_row.interview_type,
            "consent": bool(data.consent),
            "ai_disclosure_consent": bool(data.ai_disclosure_consent),
            "accessibility_request": data.accessibility_request,
            "language": data.language,
            "readiness": data.readiness,
        },
    )
    db.commit()
    return public(session) | {
        **assessment_payload,
        "round": _candidate_round(round_row),
        "tasks": round_row.config.get("tasks", []),
    }


@router.post("/applications/{application_id}/interviews/{session_id}/progress")
def update_interview_progress(
    application_id: str, session_id: str, data: s.InterviewProgressInput, user=Depends(company_user), db=Depends(get_db)
):
    session, application, _ = candidate_session(db, application_id, user.id, session_id)
    if session.status != "IN_PROGRESS":
        raise HTTPException(409, "Progress can only be saved for an active interview")
    if session.expires_at and session.expires_at < m.utcnow():
        session.status = "EXPIRED"
        add_event(db, session, "EXPIRED", user.id, {"reason": "Session duration elapsed"})
        db.commit()
        raise HTTPException(409, "This interview session has expired")
    session.evidence = {**session.evidence, "completed_tasks": data.completed_tasks, "responses": data.responses}
    assignments = {
        item.id: item
        for item in db.scalars(select(m.InterviewQuestion).where(m.InterviewQuestion.session_id == session.id)).all()
    }
    for question_id, answer in data.responses.items():
        assignment = assignments.get(str(question_id))
        if assignment:
            if isinstance(answer, dict):
                answer_text, answer_payload = str(answer.get("answer_text") or answer.get("answer") or ""), answer
            else:
                answer_text, answer_payload = str(answer or ""), {"answer": answer}
            record_response(db, session, application, assignment.id, answer_text, answer_payload)
    add_event(db, session, "PROGRESS_SAVED", user.id, {"completed_tasks": data.completed_tasks})
    db.commit()
    return public(session)


@router.get("/applications/{application_id}/interviews/{session_id}/assessment")
def get_interview_assessment(application_id: str, session_id: str, user=Depends(company_user), db=Depends(get_db)):
    """Return the candidate-safe question set for an active interview."""

    session, application, round_row = candidate_session(db, application_id, user.id, session_id)
    if session.status != "IN_PROGRESS":
        raise HTTPException(409, "Start the interview before accessing assessment questions")
    _require_unexpired_interview(db, session, user)
    payload = assessment_session_payload(db, session, application, round_row)
    db.commit()
    return payload


@router.post("/applications/{application_id}/interviews/{session_id}/questions/{question_id}/response")
def submit_interview_response(
    application_id: str,
    session_id: str,
    question_id: str,
    data: s.AssessmentResponseInput,
    user=Depends(company_user),
    db=Depends(get_db),
):
    session, application, _ = candidate_session(db, application_id, user.id, session_id)
    if data.question_id != question_id:
        raise HTTPException(422, "Question identifier does not match the URL")
    if session.status != "IN_PROGRESS":
        raise HTTPException(409, "Responses can only be submitted for an active interview")
    if session.expires_at and session.expires_at < m.utcnow():
        session.status = "EXPIRED"
        add_event(db, session, "EXPIRED", user.id, {"reason": "Session duration elapsed"})
        db.commit()
        raise HTTPException(409, "This interview session has expired")
    response, assignment = record_response(db, session, application, question_id, data.answer_text, data.answer_payload)
    add_event(db, session, "ANSWER_SUBMITTED", user.id, {"question_id": assignment.id})
    db.commit()
    return {
        "question_id": assignment.id,
        "status": assignment.status,
        "evaluation_status": response.evaluation_status,
        "saved": True,
    }


@router.post("/applications/{application_id}/interviews/{session_id}/proctoring/incidents")
def report_proctoring_incident(
    application_id: str,
    session_id: str,
    data: s.ProctoringIncidentInput,
    user=Depends(company_user),
    db=Depends(get_db),
):
    session, _, _ = candidate_session(db, application_id, user.id, session_id)
    if session.status != "IN_PROGRESS":
        raise HTTPException(409, "Proctoring incidents can only be recorded during an active interview")
    from backend.assessment_engine import record_proctoring_incident

    row = record_proctoring_incident(db, session, data.model_dump(), data.candidate_explanation, data.metadata)
    add_event(db, session, "PROCTORING_INCIDENT", user.id, {"incident_id": row.id, "severity": row.severity})
    db.commit()
    return {"id": row.id, "status": row.status, "recorded": True}


@router.post("/applications/{application_id}/interviews/{session_id}/failure")
def report_interview_failure(
    application_id: str, session_id: str, data: s.InterviewFailureInput, user=Depends(company_user), db=Depends(get_db)
):
    session, application, _ = candidate_session(db, application_id, user.id, session_id)
    if session.status not in {"AUTHORIZED", "SCHEDULED", "IN_PROGRESS"}:
        raise HTTPException(409, "This interview cannot accept a technical failure report")
    session.status = "FAILED" if not data.recoverable else "AUTHORIZED"
    add_event(db, session, "TECHNICAL_FAILURE", user.id, {"reason": data.reason, "recoverable": data.recoverable})
    db.add(
        m.Notification(
            user_id=application.user_id,
            title="Interview technical issue",
            body=data.reason,
            href=f"/applications/{application.id}",
            category="interview",
        )
    )
    db.commit()
    return public(session)


@router.post("/applications/{application_id}/interviews/{session_id}/complete")
def complete_interview(
    application_id: str,
    session_id: str,
    data: s.InterviewCompletionInput,
    user=Depends(company_user),
    db=Depends(get_db),
):
    session, application, round_row = candidate_session(db, application_id, user.id, session_id)
    if session.completion_key == data.idempotency_key or session.status == "COMPLETED":
        return public(session)
    if session.status != "IN_PROGRESS":
        raise HTTPException(409, "Start the interview before completing it")
    if session.expires_at and session.expires_at < m.utcnow():
        session.status = "EXPIRED"
        add_event(db, session, "EXPIRED", user.id, {"reason": "Session duration elapsed"})
        db.commit()
        raise HTTPException(409, "This interview session has expired")
    if not completion_is_valid(round_row, data.evidence, data.result):
        raise HTTPException(422, "Explicit completion evidence is required for this interview type")
    assessment_result = score_session(db, session, application, round_row)
    close_proctoring(db, session)
    session.status = (
        "AWAITING_REVIEW"
        if round_row.config.get("human_review", True) or assessment_result["requires_review"]
        else "COMPLETED"
    )
    session.completed_at = m.utcnow()
    session.evidence = {**session.evidence, **data.evidence}
    session.result = {**assessment_result, "submitted_result": data.result}
    session.completion_key = data.idempotency_key
    report = build_report(db, session, application)
    add_event(db, session, "COMPLETED", user.id, {"idempotency_key": data.idempotency_key})
    if session.status == "AWAITING_REVIEW":
        db.add(
            m.Notification(
                user_id=application.user_id,
                title="Interview submitted",
                body="Your interview is awaiting recruiter review.",
                href=f"/applications/{application.id}",
                category="interview",
            )
        )
    db.commit()
    return public(session) | {"report": public(report)}


@router.post("/applications/{application_id}/interviews/{session_id}/cancel")
def cancel_interview(application_id: str, session_id: str, user=Depends(company_user), db=Depends(get_db)):
    session, _, _ = candidate_session(db, application_id, user.id, session_id)
    require_latest_attempt(db, session)
    if session.status not in {"AUTHORIZED", "SCHEDULED", "IN_PROGRESS"}:
        raise HTTPException(409, "This interview cannot be cancelled")
    session.status = "CANCELLED"
    add_event(db, session, "CANCELLED", user.id)
    db.commit()
    return public(session)


@router.post("/applications/{application_id}/interviews/{session_id}/human-review", status_code=202)
def request_interview_human_review(
    application_id: str, session_id: str, data: s.ManualReviewRequest, user=Depends(company_user), db=Depends(get_db)
):
    """Let a candidate challenge an AI screening outcome for human review."""
    session, application, round_row = candidate_session(db, application_id, user.id, session_id, lock=True)
    require_latest_attempt(db, session)
    if round_row.interview_type != "AI":
        raise HTTPException(409, "Human-review requests are only available for AI screening sessions")
    if session.status not in {"FAILED", "COMPLETED", "AWAITING_REVIEW"}:
        raise HTTPException(409, "This screening session has no reviewable outcome")
    session.status = "AWAITING_REVIEW"
    session.evidence = {
        **session.evidence,
        "candidate_human_review_requested": True,
        "candidate_human_review_reason": data.reason,
    }
    add_event(db, session, "HUMAN_REVIEW_REQUESTED", user.id, {"reason": data.reason})
    job = db.get(m.Job, application.job_id)
    recipients = {job.user_id} if job and job.user_id != user.id else set()
    if job and job.organization_id:
        recipients.update(
            member.id
            for member in db.scalars(
                select(m.User).where(m.User.organization_id == job.organization_id, m.User.id != user.id)
            ).all()
        )
    for recipient in recipients:
        db.add(
            m.Notification(
                user_id=recipient,
                title="Human review requested",
                body=f"A candidate requested human review of an AI screening outcome for {job.title if job else 'an application'}.",
                href="/agency/applications" if job and job.agency_id else "/company",
                category="interview",
            )
        )
    db.commit()
    return {"session": public(session), "application_id": application.id, "review_requested": True}


@router.post("/applications/{application_id}/interviews/{session_id}/no-show")
def mark_interview_no_show(application_id: str, session_id: str, user=Depends(company_user), db=Depends(get_db)):
    """Allow the authorized hiring side to record a missed scheduled session."""
    session, application, _ = _interview_actor_session(db, application_id, session_id, user, allow_candidate=False)
    if session.status != "SCHEDULED":
        raise HTTPException(409, "Only scheduled interviews can be marked as no-show")
    if not session.scheduled_for or session.scheduled_for > m.utcnow():
        raise HTTPException(409, "An interview can only be marked no-show after its scheduled time")
    session.status = "NO_SHOW"
    add_event(db, session, "NO_SHOW", user.id, {"marked_by": user.id})
    db.add(
        m.Notification(
            user_id=application.user_id,
            title="Interview marked as missed",
            body="The scheduled interview was marked as a no-show. Contact the hiring team if this was a technical or accessibility issue.",
            href=f"/applications/{application.id}",
            category="interview",
        )
    )
    db.commit()
    return public(session)


@router.post("/applications/{application_id}/prepare")
def prepare(application_id: str, user=Depends(company_user), db=Depends(get_db)):
    row = owned(db, m.Application, application_id, user.id)
    if row.applied_at:
        raise HTTPException(409, "This application has already been recorded as submitted")
    prepare_application(db, row)
    db.commit()
    return application_view(db, row, True)


@router.patch("/applications/{application_id}")
def update_application(application_id: str, data: s.ApplicationUpdate, user=Depends(current_user), db=Depends(get_db)):
    row = accessible_application(db, application_id, user)
    if (
        row.user_id != user.id
        and not (user_has_role(db, user.id, "admin") or user_has_role(db, user.id, "super_admin"))
        and user.account_type != "agency"
    ):
        raise HTTPException(403, "You cannot update this application")
    if row.user_id != user.id:
        raise HTTPException(403, "Use the agency decision endpoint for recruiter decisions")
    if data.status in {"INTERVIEW_APPROVED", "HIRED", "INFO_REQUESTED"}:
        raise HTTPException(403, "Only an authorized recruiter can set this application state")
    if data.status == "WITHDRAWN" and row.status in {"HIRED", "REJECTED", "WITHDRAWN"}:
        raise HTTPException(409, "This application cannot be withdrawn from its current state")
    if data.status in {"APPLIED", "INTERVIEW", "SELECTED", "OFFER", "REJECTED"}:
        if not data.evidence and not row.evidence:
            raise HTTPException(422, "Add submission or recruiter confirmation evidence before recording this status")
        if data.status == "APPLIED" and row.applied_at is None:
            role = db.get(m.Role, row.role_id)
            quota(db, row.user_id, "applications:" + role.id, role.config.get("daily_application_limit", 10))
            row.applied_at = m.utcnow()
        row.evidence = data.evidence or row.evidence
    event(db, row, data.status, ("Agency update: " if row.user_id != user.id else "User-reported: ") + data.note)
    db.commit()
    return application_view(db, row, True)


@router.post("/jobs/{job_id}/approval")
def job_approval_action(
    job_id: str,
    data: s.JobApprovalInput,
    user=Depends(company_user),
    db=Depends(get_db),
):
    job = owned(db, m.Job, job_id, user.id)

    if data.action == "SUBMIT_FOR_REVIEW":
        if job.lifecycle_status not in {"DRAFT"}:
            raise HTTPException(409, "Only draft jobs can be submitted for review")
        job.lifecycle_status = "REVIEW"
        job.submitted_for_review_at = m.utcnow()
        job.approval_status = "PENDING"
        audit(db, user.id, "job.submitted_for_review", job.id, note=data.note)

    elif data.action == "APPROVE":
        if job.lifecycle_status not in {"REVIEW"}:
            raise HTTPException(409, "Only jobs in review can be approved")
        job.lifecycle_status = "APPROVED"
        job.reviewed_at = m.utcnow()
        job.reviewed_by = user.id
        job.review_notes = data.note
        job.approval_status = "APPROVED"
        audit(db, user.id, "job.approved", job.id, note=data.note)

    elif data.action == "REJECT":
        if job.lifecycle_status not in {"REVIEW"}:
            raise HTTPException(409, "Only jobs in review can be rejected")
        job.lifecycle_status = "REJECTED"
        job.reviewed_at = m.utcnow()
        job.reviewed_by = user.id
        job.review_notes = data.note
        job.approval_status = "REJECTED"
        audit(db, user.id, "job.rejected", job.id, note=data.note)

    elif data.action == "PUBLISH":
        if job.lifecycle_status not in {"APPROVED"}:
            raise HTTPException(409, "Only approved jobs can be published")
        job.lifecycle_status = "PUBLISHED"
        job.published_at = m.utcnow()
        job.approval_status = "APPROVED"
        audit(db, user.id, "job.published", job.id, note=data.note)

    elif data.action == "PAUSE":
        if job.lifecycle_status not in {"PUBLISHED", "ACTIVE"}:
            raise HTTPException(409, "Only published or active jobs can be paused")
        job.lifecycle_status = "PAUSED"
        audit(db, user.id, "job.paused", job.id, note=data.note)

    elif data.action == "RESUME":
        if job.lifecycle_status != "PAUSED":
            raise HTTPException(409, "Only paused jobs can be resumed")
        job.lifecycle_status = "PUBLISHED"
        job.approval_status = "APPROVED"
        audit(db, user.id, "job.resumed", job.id, note=data.note)

    elif data.action == "CLOSE":
        if job.lifecycle_status not in {"PUBLISHED", "APPROVED"}:
            raise HTTPException(409, "Only published or approved jobs can be closed")
        job.lifecycle_status = "CLOSED"
        job.approval_status = "CLOSED"
        audit(db, user.id, "job.closed", job.id, note=data.note)

    elif data.action == "REOPEN":
        if job.lifecycle_status not in {"CLOSED", "REJECTED"}:
            raise HTTPException(409, "Only closed or rejected jobs can be reopened")
        job.lifecycle_status = "DRAFT"
        job.approval_status = "DRAFT"
        job.review_notes = ""
        audit(db, user.id, "job.reopened", job.id, note=data.note)

    else:
        raise HTTPException(422, "Invalid action")

    db.commit()
    return public(job)


@router.post("/jobs/{job_id}/expiry-config")
def configure_job_expiry(
    job_id: str,
    data: s.JobExpiryConfig,
    user=Depends(company_user),
    db=Depends(get_db),
):
    job = owned(db, m.Job, job_id, user.id)
    job.auto_expire_enabled = data.auto_expire_enabled
    if data.expires_at is not None:
        job.expires_at = data.expires_at
    db.commit()
    return public(job)


@router.get("/jobs/{job_id}/approval-history")
def get_job_approval_history(
    job_id: str,
    user=Depends(company_user),
    db=Depends(get_db),
):
    owned(db, m.Job, job_id, user.id)
    events = db.scalars(
        select(m.Audit)
        .where(m.Audit.target_id == job_id, m.Audit.action.like("job.%"))
        .order_by(m.Audit.created_at.desc())
    ).all()
    return [public(e) for e in events]
