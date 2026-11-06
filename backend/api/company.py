"""Verified company employer job posting and ownership boundaries."""

import hashlib
from datetime import timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select

from backend import models as m
from backend import schemas as s
from backend.db import get_db
from backend.matching import analyze_job_description
from backend.recruiting_views import agency_job_view, clean_url, job_values
from backend.recruitment_policy import enforce_posting_limit
from backend.security import audit, company_user, public
from backend.services import notify, record_application_decision, rescore_job_applications

router = APIRouter(prefix="/api/company", tags=["Company hiring"])


@router.get("/client-contracts")
def company_client_contracts(user=Depends(company_user), db=Depends(get_db)):
    current_company(db, user)
    rows = db.scalars(
        select(m.ClientContract)
        .where(m.ClientContract.client_organization_id == user.organization_id)
        .order_by(m.ClientContract.created_at.desc())
    ).all()
    return [public_contract(row) for row in rows]


def public_contract(row):
    return {
        "id": row.id,
        "agency_id": row.agency_id,
        "client_organization_id": row.client_organization_id,
        "title": row.title,
        "contract_type": row.contract_type,
        "status": row.status,
        "start_date": row.start_date,
        "end_date": row.end_date,
        "terms": row.terms,
    }


@router.post("/client-contracts/{contract_id}/approve")
def approve_client_contract(contract_id: str, user=Depends(company_user), db=Depends(get_db)):
    current_company(db, user)
    contract = db.scalar(
        select(m.ClientContract).where(
            m.ClientContract.id == contract_id, m.ClientContract.client_organization_id == user.organization_id
        )
    )
    if not contract:
        raise HTTPException(404, "Client contract not found")
    if contract.status != "DRAFT":
        raise HTTPException(409, "Only draft contracts can be approved")
    contract.status = "ACTIVE"
    audit(db, user.id, "company.client_contract.approved", contract.id)
    db.commit()
    return public_contract(contract)


def current_company(db, user):
    if user.account_type != "company" or not user.organization_id:
        raise HTTPException(403, "A verified company account is required")
    organization = db.get(m.Organization, user.organization_id)
    if not organization:
        raise HTTPException(403, "Company organization not found")
    return organization


@router.post("/jobs", status_code=201)
def create_company_job(data: s.AgencyJobInput, user=Depends(company_user), db=Depends(get_db)):
    organization = current_company(db, user)
    if organization.status not in {"APPROVED", "VERIFIED", "ACTIVE"}:
        raise HTTPException(403, "Company verification is required before posting jobs")
    enforce_posting_limit(db, "organization", organization.id)
    values, url = job_values(data), clean_url(data.url)
    fingerprint = hashlib.sha256((organization.id + "|" + url).encode()).hexdigest()
    company = db.scalar(
        select(m.Company).where(m.Company.user_id == user.id, m.Company.normalized_name == organization.normalized_name)
    )
    if not company:
        company = m.Company(
            user_id=user.id,
            name=organization.name,
            normalized_name=organization.normalized_name,
            location=data.location,
        )
        db.add(company)
        db.flush()
    if db.scalar(select(m.Job).where(m.Job.organization_id == organization.id, m.Job.fingerprint == fingerprint)):
        raise HTTPException(409, "Your company already has a job with this URL")
    job = m.Job(
        user_id=user.id,
        company_id=company.id,
        organization_id=organization.id,
        url=url,
        fingerprint=fingerprint,
        posting_type="COMPANY",
        approval_status="PENDING_REVIEW" if data.submit_for_review else "DRAFT",
        lifecycle_status="PENDING_REVIEW" if data.submit_for_review else "DRAFT",
        posted_at=m.utcnow(),
        **{key: value for key, value in values.items() if key != "details"},
        details=values["details"],
    )
    job.requirements = analyze_job_description(job)
    db.add(job)
    db.flush()
    audit(db, user.id, "company.job.created", job.id, organization_id=organization.id)
    db.commit()
    return agency_job_view(db, job)


@router.put("/jobs/{job_id}")
def update_company_job(job_id: str, data: s.AgencyJobInput, user=Depends(company_user), db=Depends(get_db)):
    """Edit a company-owned job and refresh application match snapshots."""
    organization = current_company(db, user)
    job = db.scalar(
        select(m.Job).where(
            m.Job.id == job_id,
            m.Job.organization_id == organization.id,
            m.Job.posting_type == "COMPANY",
        )
    )
    if not job:
        raise HTTPException(404, "Job not found")
    if job.lifecycle_status in {"CLOSED", "EXPIRED", "ARCHIVED"}:
        raise HTTPException(409, "Closed or expired jobs cannot be edited")
    values, url = job_values(data), clean_url(data.url)
    fingerprint = hashlib.sha256((organization.id + "|" + url).encode()).hexdigest()
    if db.scalar(
        select(m.Job).where(
            m.Job.organization_id == organization.id,
            m.Job.fingerprint == fingerprint,
            m.Job.id != job.id,
        )
    ):
        raise HTTPException(409, "Your company already has a job with this URL")
    for key, value in values.items():
        if key != "details":
            setattr(job, key, value)
    job.details = values["details"]
    job.url = url
    job.fingerprint = fingerprint
    job.requirements = analyze_job_description(job)
    job.requirements_version += 1
    rescore_job_applications(db, job)
    if job.lifecycle_status in {"PUBLISHED", "ACTIVE"}:
        job.lifecycle_status = "PENDING_REVIEW"
        job.approval_status = "PENDING_REVIEW"
        job.published_at = None
    audit(db, user.id, "company.job.updated", job.id, organization_id=organization.id)
    db.commit()
    return agency_job_view(db, job)


@router.patch("/jobs/{job_id}/requirements")
def update_company_job_requirements(
    job_id: str, data: s.JobSkillRequirementsInput, user=Depends(company_user), db=Depends(get_db)
):
    organization = current_company(db, user)
    job = db.scalar(
        select(m.Job).where(
            m.Job.id == job_id, m.Job.organization_id == organization.id, m.Job.posting_type == "COMPANY"
        )
    )
    if not job:
        raise HTTPException(404, "Job not found")
    if job.lifecycle_status in {"CLOSED", "EXPIRED", "ARCHIVED"}:
        raise HTTPException(409, "Closed or expired jobs cannot be edited")
    job.mandatory_skills = data.mandatory_skills
    job.preferred_skills = data.preferred_skills
    job.mandatory_skill_proficiency = data.mandatory_skill_proficiency
    job.preferred_skill_proficiency = data.preferred_skill_proficiency
    job.skills = data.mandatory_skills or data.preferred_skills
    job.requirements_version += 1
    rescore_job_applications(db, job)
    if job.lifecycle_status in {"PUBLISHED", "ACTIVE"}:
        job.lifecycle_status = "PENDING_REVIEW"
        job.approval_status = "PENDING_REVIEW"
        job.published_at = None
    audit(
        db,
        user.id,
        "company.job.requirements_updated",
        job.id,
        organization_id=organization.id,
        requirements_version=job.requirements_version,
    )
    db.commit()
    return agency_job_view(db, job)


@router.get("/jobs")
def company_jobs(user=Depends(company_user), db=Depends(get_db)):
    current_company(db, user)
    rows = db.scalars(
        select(m.Job)
        .where(
            (m.Job.user_id == user.id) | (m.Job.organization_id == user.organization_id),
            m.Job.posting_type.in_(["COMPANY", "AGENCY"]),
        )
        .order_by(m.Job.updated_at.desc())
    ).all()
    return {"items": [agency_job_view(db, row) for row in rows], "total": len(rows)}


@router.get("/applications")
def company_applications(user=Depends(company_user), db=Depends(get_db)):
    current_company(db, user)
    rows = db.scalars(
        select(m.Application)
        .join(m.Job, m.Job.id == m.Application.job_id)
        .where(m.Job.organization_id == user.organization_id)
        .order_by(m.Application.updated_at.desc())
    ).all()
    return [
        {
            "id": row.id,
            "job_id": row.job_id,
            "candidate_user_id": row.user_id,
            "status": row.status,
            "applied_at": row.applied_at,
        }
        for row in rows
    ]


@router.post("/applications/{application_id}/decision")
def company_application_decision(
    application_id: str,
    data: s.ApplicationDecisionInput,
    user=Depends(company_user),
    db=Depends(get_db),
):
    """Apply an HR decision only to applications owned by this company."""
    organization = current_company(db, user)
    application = db.scalar(select(m.Application).where(m.Application.id == application_id))
    job = db.get(m.Job, application.job_id) if application else None
    if not application or not job or job.organization_id != organization.id:
        raise HTTPException(404, "Application not found")
    record_application_decision(db, application, user, data.status, data.reason)
    audit(db, user.id, "company.application.decision", application.id, status=data.status)
    db.commit()
    return {"id": application.id, "status": application.status, "job_id": application.job_id}


@router.post("/applications/{application_id}/offer", status_code=201)
def company_application_offer(
    application_id: str,
    data: s.OfferInput,
    user=Depends(company_user),
    db=Depends(get_db),
):
    """Issue a company-owned offer after the human decision is recorded."""
    organization = current_company(db, user)
    application = db.get(m.Application, application_id)
    job = db.get(m.Job, application.job_id) if application else None
    if not application or not job or job.organization_id != organization.id:
        raise HTTPException(404, "Application not found")
    if application.status not in {"INTERVIEW_APPROVED", "OFFER"}:
        raise HTTPException(409, "An offer requires an approved human interview decision")
    offer = db.scalar(select(m.Offer).where(m.Offer.application_id == application.id))
    if offer and offer.status in {"ACCEPTED", "DECLINED"}:
        raise HTTPException(409, "This offer has already received a candidate response")
    pending_round = db.scalar(
        select(m.InterviewSession).where(
            m.InterviewSession.application_id == application.id,
            m.InterviewSession.status.in_({"AUTHORIZED", "SCHEDULED", "IN_PROGRESS", "AWAITING_REVIEW"}),
        )
    )
    if pending_round:
        raise HTTPException(409, "All configured interview rounds must be reviewed before issuing an offer")
    offer = offer or m.Offer(application_id=application.id, agency_id=None, created_by_user_id=user.id)
    values = data.model_dump()
    for field in ("start_date", "expires_at"):
        if values[field]:
            values[field] = values[field].astimezone(timezone.utc).replace(tzinfo=None)
    for key, value in values.items():
        setattr(offer, key, value)
    offer.status = "SENT"
    db.add(offer)
    if application.status != "OFFER":
        record_application_decision(db, application, user, "OFFER", "Company offer issued after human review.")
    notify(
        db,
        application.user_id,
        "Offer received",
        f"You received an offer for {offer.title}.",
        f"/applications/{application.id}",
        "application",
    )
    audit(db, user.id, "company.application.offer_issued", application.id, offer_id=offer.id)
    db.commit()
    db.refresh(offer)
    return {"application": public(application), "offer": public(offer)}


@router.put("/jobs/{job_id}/recruitment-workflow")
def configure_company_recruitment_workflow(
    job_id: str, data: s.RecruitmentWorkflowInput, user=Depends(company_user), db=Depends(get_db)
):
    """Configure the same auditable stage workflow for company-owned jobs."""
    organization = current_company(db, user)
    job = db.scalar(
        select(m.Job).where(
            m.Job.id == job_id,
            m.Job.organization_id == organization.id,
            m.Job.posting_type == "COMPANY",
        )
    )
    if not job:
        raise HTTPException(404, "Job not found")
    existing = db.scalars(select(m.RecruitmentStage).where(m.RecruitmentStage.job_id == job.id)).all()
    by_key = {stage.key.casefold(): stage for stage in existing}
    for stage in existing:
        stage.active = False
    active = []
    for item in data.stages:
        stage = by_key.get(item.key.casefold()) or m.RecruitmentStage(job_id=job.id, key=item.key)
        stage.position, stage.key, stage.name = item.position, item.key, item.name
        stage.stage_type, stage.config, stage.active = item.stage_type, item.config, True
        db.add(stage)
        active.append(stage)
    db.flush()
    first = min(active, key=lambda stage: stage.position)
    for application in db.scalars(select(m.Application).where(m.Application.job_id == job.id)).all():
        current = db.get(m.RecruitmentStage, application.stage_id) if application.stage_id else None
        if not current or not current.active:
            application.stage_id = first.id
    audit(db, user.id, "company.recruitment_workflow.updated", job.id, stages=[stage.key for stage in active])
    db.commit()
    return {"job_id": job.id, "stages": [public(stage) for stage in sorted(active, key=lambda item: item.position)]}


@router.put("/jobs/{job_id}/interview-workflow")
def configure_company_interview_workflow(
    job_id: str, data: s.InterviewWorkflowInput, user=Depends(company_user), db=Depends(get_db)
):
    organization = current_company(db, user)
    job = db.scalar(
        select(m.Job).where(
            m.Job.id == job_id,
            m.Job.organization_id == organization.id,
            m.Job.posting_type == "COMPANY",
        )
    )
    if not job:
        raise HTTPException(404, "Job not found")
    existing = db.scalars(select(m.InterviewRound).where(m.InterviewRound.job_id == job.id)).all()
    for row in existing:
        row.active = False
    for item in data.rounds:
        row = next((candidate for candidate in existing if candidate.position == item.position), None)
        if not row:
            row = m.InterviewRound(job_id=job.id, position=item.position)
            db.add(row)
        row.name, row.interview_type, row.config, row.active = item.name, item.interview_type, item.config, True
    audit(db, user.id, "company.interview_workflow.updated", job.id, note=f"{len(data.rounds)} rounds configured")
    db.commit()
    return {
        "job_id": job.id,
        "rounds": [
            public(row)
            for row in db.scalars(
                select(m.InterviewRound)
                .where(m.InterviewRound.job_id == job.id, m.InterviewRound.active.is_(True))
                .order_by(m.InterviewRound.position)
            ).all()
        ],
    }
