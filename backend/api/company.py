"""Verified company employer job posting and ownership boundaries."""

import hashlib
from datetime import timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select

from backend import models as m
from backend import schemas as s
from backend.agency_operations import (
    activate_contract_version,
    apply_invoice_action,
    company_pipeline_projection,
    create_contract_version,
)
from backend.agency_portal_services import fee_for_submission
from backend.assessment_engine import attach_universal_role, validate_round_config
from backend.candidate_lifecycle import record_candidate_status
from backend.db import get_db
from backend.hr_access import job_scope_predicate
from backend.interviews import (
    add_event,
    advance_after_review,
    authorize_retry,
    build_report,
    interview_write_guard,
    require_latest_attempt,
    require_retry_reviewer,
)
from backend.lifecycle_relationships import record_offer_relationships, record_placement_relationships
from backend.matching import analyze_job_description
from backend.offer_workflow import (
    approval_chain_complete,
    current_offer_approval,
    ensure_offer_approval_chain,
    require_current_stage,
)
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


@router.post("/client-contracts", status_code=201)
def create_company_client_contract(data: s.CompanyClientContractInput, user=Depends(company_user), db=Depends(get_db)):
    organization = current_company(db, user)
    agency = db.get(m.Agency, data.agency_id)
    if not agency or agency.status not in {"APPROVED", "VERIFIED", "ACTIVE"}:
        raise HTTPException(404, "Approved agency not found")
    start = data.start_date.astimezone(timezone.utc).replace(tzinfo=None)
    end = data.end_date.astimezone(timezone.utc).replace(tzinfo=None) if data.end_date else None
    contract = m.ClientContract(
        client_organization_id=organization.id,
        agency_id=agency.id,
        title=data.title,
        contract_type=data.contract_type,
        status="DRAFT",
        start_date=start,
        end_date=end,
        value=data.value,
        currency=data.currency,
        terms=data.terms,
        contract_number=data.contract_number,
        fee_type=data.fee_type,
        fee_percentage=data.fee_percentage,
        fixed_placement_fee=data.fixed_placement_fee,
        replacement_period_days=data.replacement_period_days,
        payment_terms=data.payment_terms,
        candidate_ownership_days=data.candidate_ownership_days,
        submission_limit=data.submission_limit,
        covered_industries=data.covered_industries,
        covered_locations=data.covered_locations,
        covered_job_types=data.covered_job_types,
        confidentiality_terms=data.confidentiality_terms,
        data_processing_terms=data.data_processing_terms,
        contact_persons=data.contact_persons,
        approval_history=[{"status": "DRAFT", "actor_user_id": user.id, "at": m.utcnow().isoformat()}],
    )
    db.add(contract)
    db.flush()
    create_contract_version(
        db, contract, user.id, status="DRAFT", change_note="Initial company contract draft", version_number=1
    )
    audit(db, user.id, "company.client_contract.created", contract.id, agency_id=agency.id)
    db.commit()
    return public_contract(contract)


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
        "contract_number": row.contract_number,
        "fee_type": row.fee_type,
        "fee_percentage": row.fee_percentage,
        "fixed_placement_fee": row.fixed_placement_fee,
        "replacement_period_days": row.replacement_period_days,
        "payment_terms": row.payment_terms,
        "candidate_ownership_days": row.candidate_ownership_days,
        "submission_limit": row.submission_limit,
        "approval_history": row.approval_history or [],
        "current_version": row.current_version,
    }


def public_agency_share(db, row):
    agency = db.get(m.Agency, row.agency_id)
    contract = db.get(m.ClientContract, row.contract_id)
    return {
        "id": row.id,
        "job_id": row.job_id,
        "organization_id": row.organization_id,
        "agency_id": row.agency_id,
        "agency_name": agency.name if agency else None,
        "contract_id": row.contract_id,
        "contract_title": contract.title if contract else None,
        "status": row.status,
        "permissions": row.permissions or {},
        "max_submissions": row.max_submissions,
        "submission_deadline": row.submission_deadline,
        "accepted_by_user_id": row.accepted_by_user_id,
        "accepted_at": row.accepted_at,
        "revoked_at": row.revoked_at,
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
    version = db.scalar(
        select(m.ClientContractVersion)
        .where(m.ClientContractVersion.contract_id == contract.id, m.ClientContractVersion.status == "DRAFT")
        .order_by(m.ClientContractVersion.version_number.desc())
    )
    if not version:
        db.flush()
        version = create_contract_version(
            db, contract, user.id, status="DRAFT", change_note="Backfilled contract version"
        )
    activate_contract_version(db, contract, version, user.id)
    audit(db, user.id, "company.client_contract.approved", contract.id)
    db.commit()
    return public_contract(contract)


@router.post("/client-contracts/{contract_id}/revision")
def revise_company_client_contract(
    contract_id: str,
    data: s.ContractRevisionInput,
    user=Depends(company_user),
    db=Depends(get_db),
):
    current_company(db, user)
    contract = db.scalar(
        select(m.ClientContract).where(
            m.ClientContract.id == contract_id,
            m.ClientContract.client_organization_id == user.organization_id,
        )
    )
    if not contract:
        raise HTTPException(404, "Client contract not found")
    if contract.status == "TERMINATED":
        raise HTTPException(409, "A terminated contract cannot be revised")
    values = data.model_dump(exclude_unset=True)
    change_note = values.pop("change_note", "")
    if values.get("end_date"):
        values["end_date"] = values["end_date"].astimezone(timezone.utc).replace(tzinfo=None)
    allowed = set(values)
    for field in allowed:
        if field in {"start_date", "contract_number"}:
            continue
        setattr(contract, field, values[field])
    if not allowed:
        raise HTTPException(422, "At least one contract field is required for a revision")
    contract.status = "DRAFT"
    db.flush()
    version = create_contract_version(db, contract, user.id, change_note=change_note, status="DRAFT")
    audit(db, user.id, "company.client_contract.revised", contract.id, version=version.version_number)
    db.commit()
    return public_contract(contract)


@router.get("/client-contracts/{contract_id}/versions")
def company_client_contract_versions(contract_id: str, user=Depends(company_user), db=Depends(get_db)):
    current_company(db, user)
    contract = db.scalar(
        select(m.ClientContract).where(
            m.ClientContract.id == contract_id,
            m.ClientContract.client_organization_id == user.organization_id,
        )
    )
    if not contract:
        raise HTTPException(404, "Client contract not found")
    rows = db.scalars(
        select(m.ClientContractVersion)
        .where(m.ClientContractVersion.contract_id == contract.id)
        .order_by(m.ClientContractVersion.version_number.desc())
    ).all()
    return {"items": [public(row) for row in rows]}


@router.get("/agency-invoices")
def company_agency_invoices(user=Depends(company_user), db=Depends(get_db)):
    current_company(db, user)
    rows = db.scalars(
        select(m.AgencyInvoice)
        .where(m.AgencyInvoice.company_organization_id == user.organization_id)
        .order_by(m.AgencyInvoice.issue_date.desc())
    ).all()
    return {"items": [public(row) for row in rows]}


@router.post("/agency-invoices/{invoice_id}/action")
def company_agency_invoice_action(
    invoice_id: str,
    data: s.AgencyInvoiceDecisionInput,
    user=Depends(company_user),
    db=Depends(get_db),
):
    current_company(db, user)
    invoice = db.scalar(
        select(m.AgencyInvoice).where(
            m.AgencyInvoice.id == invoice_id,
            m.AgencyInvoice.company_organization_id == user.organization_id,
        )
    )
    if not invoice:
        raise HTTPException(404, "Invoice not found")
    if data.action == "SEND":
        raise HTTPException(403, "Agency finance must send the invoice")
    try:
        apply_invoice_action(
            invoice,
            data.action,
            user.id,
            amount=data.amount,
            provider=data.provider,
            provider_invoice_id=data.provider_invoice_id,
            note=data.note,
        )
    except ValueError as error:
        raise HTTPException(409, str(error)) from error
    audit(db, user.id, "company.agency_invoice.updated", invoice.id, invoice_action=data.action)
    placement = db.get(m.AgencyPlacement, invoice.placement_id)
    if placement:
        placement.invoice_status = invoice.status
    db.commit()
    return public(invoice)


@router.put("/client-contracts/{contract_id}/sla")
def save_client_sla(
    contract_id: str,
    data: s.ClientSLAInput,
    user=Depends(company_user),
    db=Depends(get_db),
):
    current_company(db, user)
    contract = db.scalar(
        select(m.ClientContract).where(
            m.ClientContract.id == contract_id,
            m.ClientContract.client_organization_id == user.organization_id,
        )
    )
    if not contract:
        raise HTTPException(404, "Client contract not found")
    row = db.scalar(
        select(m.ClientSLA).where(m.ClientSLA.contract_id == contract.id, m.ClientSLA.metric == data.metric)
    )
    if not row:
        row = m.ClientSLA(contract_id=contract.id, **data.model_dump())
        db.add(row)
    else:
        for field, value in data.model_dump().items():
            setattr(row, field, value)
    audit(db, user.id, "company.client_contract.sla_saved", row.id, contract_id=contract.id, metric=data.metric)
    db.commit()
    return public(row)


@router.get("/client-contracts/{contract_id}/sla")
def list_client_slas(contract_id: str, user=Depends(company_user), db=Depends(get_db)):
    current_company(db, user)
    contract = db.scalar(
        select(m.ClientContract).where(
            m.ClientContract.id == contract_id,
            m.ClientContract.client_organization_id == user.organization_id,
        )
    )
    if not contract:
        raise HTTPException(404, "Client contract not found")
    return {
        "items": [
            public(row) for row in db.scalars(select(m.ClientSLA).where(m.ClientSLA.contract_id == contract.id)).all()
        ]
    }


@router.post("/jobs/{job_id}/agency-shares", status_code=201)
def share_company_job_with_agency(
    job_id: str,
    data: s.CompanyAgencyShareInput,
    user=Depends(company_user),
    db=Depends(get_db),
):
    """Create a revocable, contract-bound agency assignment for a company job."""
    organization = current_company(db, user)
    job = db.scalar(
        select(m.Job).where(
            m.Job.id == job_id,
            m.Job.organization_id == organization.id,
            m.Job.posting_type == "COMPANY",
            job_scope_predicate(db, user),
        )
    )
    if not job:
        raise HTTPException(404, "Job not found")
    if job.hiring_mode not in {"AGENCY_ONLY", "DIRECT_AND_AGENCY"}:
        raise HTTPException(409, "This job does not allow agency sourcing")
    agency = db.get(m.Agency, data.agency_id)
    if not agency or agency.status not in {"APPROVED", "VERIFIED", "ACTIVE"}:
        raise HTTPException(422, "An approved agency is required")
    contract = db.scalar(
        select(m.ClientContract).where(
            m.ClientContract.id == data.contract_id,
            m.ClientContract.client_organization_id == organization.id,
            m.ClientContract.agency_id == agency.id,
            m.ClientContract.status == "ACTIVE",
        )
    )
    if not contract or (contract.end_date and contract.end_date <= m.utcnow()):
        raise HTTPException(409, "An active, non-expired agency contract is required")
    deadline = data.submission_deadline
    if deadline:
        deadline = deadline.astimezone(timezone.utc).replace(tzinfo=None)
        if deadline <= m.utcnow():
            raise HTTPException(422, "Submission deadline must be in the future")
    permissions = {
        "view_salary": False,
        "view_hiring_manager": False,
        "contact_candidate": True,
        "schedule_interviews": False,
        "view_company_feedback": False,
    }
    permissions.update(data.permissions)
    share = db.scalar(
        select(m.AgencyJobShare).where(m.AgencyJobShare.job_id == job.id, m.AgencyJobShare.agency_id == agency.id)
    )
    if share and share.status not in {"REVOKED", "EXPIRED"}:
        raise HTTPException(409, "This job is already shared with the agency")
    if not share:
        share = m.AgencyJobShare(job_id=job.id, organization_id=organization.id, agency_id=agency.id)
    share.contract_id = contract.id
    share.shared_by_user_id = user.id
    share.status = "PENDING"
    share.permissions = permissions
    share.max_submissions = data.max_submissions
    share.submission_deadline = deadline
    share.accepted_by_user_id = None
    share.accepted_at = None
    share.revoked_at = None
    db.add(share)
    audit(
        db,
        user.id,
        "company.agency_job_share.created",
        share.id,
        organization_id=organization.id,
        job_id=job.id,
        agency_id=agency.id,
        contract_id=contract.id,
    )
    db.commit()
    db.refresh(share)
    return public_agency_share(db, share)


@router.get("/jobs/{job_id}/agency-shares")
def list_company_job_agency_shares(job_id: str, user=Depends(company_user), db=Depends(get_db)):
    organization = current_company(db, user)
    job = db.scalar(
        select(m.Job).where(
            m.Job.id == job_id,
            m.Job.organization_id == organization.id,
            m.Job.posting_type == "COMPANY",
            job_scope_predicate(db, user),
        )
    )
    if not job:
        raise HTTPException(404, "Job not found")
    rows = db.scalars(
        select(m.AgencyJobShare)
        .where(m.AgencyJobShare.job_id == job.id, m.AgencyJobShare.organization_id == organization.id)
        .order_by(m.AgencyJobShare.created_at.desc())
    ).all()
    return {"items": [public_agency_share(db, row) for row in rows]}


@router.post("/agency-shares/{share_id}/revoke")
def revoke_company_agency_share(share_id: str, user=Depends(company_user), db=Depends(get_db)):
    organization = current_company(db, user)
    share = db.scalar(
        select(m.AgencyJobShare).where(
            m.AgencyJobShare.id == share_id,
            m.AgencyJobShare.organization_id == organization.id,
        )
    )
    if not share:
        raise HTTPException(404, "Agency job share not found")
    if share.status in {"REVOKED", "EXPIRED"}:
        raise HTTPException(409, "Agency job share is already inactive")
    share.status = "REVOKED"
    share.revoked_at = m.utcnow()
    audit(db, user.id, "company.agency_job_share.revoked", share.id, organization_id=organization.id)
    db.commit()
    return public_agency_share(db, share)


def current_company(db, user):
    if user.account_type != "company" or not user.organization_id:
        raise HTTPException(403, "A verified company account is required")
    organization = db.get(m.Organization, user.organization_id)
    if not organization:
        raise HTTPException(403, "Company organization not found")
    return organization


def _configured_reviewers(round_row):
    config = (round_row.config or {}) if round_row else {}
    values = config.get("reviewer_user_ids", []) if isinstance(config, dict) else []
    return list(dict.fromkeys(str(value) for value in values if value))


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
    attach_universal_role(db, job)
    round_type = "AI" if data.round1_mode == "AI" else "HUMAN_INTERVIEW"
    db.add(
        m.InterviewRound(
            job_id=job.id,
            position=1,
            name="AI first-round assessment" if round_type == "AI" else "First interview",
            interview_type=round_type,
            config=validate_round_config(
                {
                    "difficulty": "MODERATE",
                    "experience_level": "MID_LEVEL",
                    "question_count": 10,
                    "duration_minutes": 30 if round_type == "AI" else 60,
                    "passing_score": 60,
                    "sections": ["introduction", "communication", "technical", "practical"]
                    if round_type == "AI"
                    else ["communication", "technical"],
                    "human_review": True,
                    "instructions": "Complete the scheduled interview and follow the hiring team's instructions.",
                },
                round_type,
            ),
            active=True,
        )
    )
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
            job_scope_predicate(db, user),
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
            m.Job.id == job_id,
            m.Job.organization_id == organization.id,
            m.Job.posting_type == "COMPANY",
            job_scope_predicate(db, user),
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
            m.Job.organization_id == user.organization_id,
            m.Job.posting_type.in_(["COMPANY", "AGENCY"]),
            job_scope_predicate(db, user),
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
        .where(m.Job.organization_id == user.organization_id, job_scope_predicate(db, user))
        .order_by(m.Application.updated_at.desc())
    ).all()
    result = []
    for row in rows:
        candidate = db.get(m.User, row.user_id)
        job = db.get(m.Job, row.job_id)
        submission = db.scalar(
            select(m.AgencyCandidateSubmission).where(m.AgencyCandidateSubmission.application_id == row.id)
        )
        placement = (
            db.scalar(select(m.AgencyPlacement).where(m.AgencyPlacement.submission_id == submission.id))
            if submission
            else None
        )
        employee = db.scalar(
            select(m.Employee).where(
                m.Employee.organization_id == user.organization_id, m.Employee.user_id == row.user_id
            )
        )
        offer = db.scalar(select(m.Offer).where(m.Offer.application_id == row.id))
        interview = db.scalar(
            select(m.InterviewSession)
            .where(m.InterviewSession.application_id == row.id)
            .order_by(m.InterviewSession.created_at.desc(), m.InterviewSession.attempt.desc())
        )
        round_row = db.get(m.InterviewRound, interview.round_id) if interview else None
        report = (
            db.scalar(select(m.InterviewReport).where(m.InterviewReport.session_id == interview.id))
            if interview
            else None
        )
        reviews = (
            db.scalars(
                select(m.InterviewReview)
                .where(m.InterviewReview.session_id == interview.id)
                .order_by(m.InterviewReview.created_at)
            ).all()
            if interview
            else []
        )
        configured_reviewers = _configured_reviewers(round_row)
        result.append(
            {
                "id": row.id,
                "job_id": row.job_id,
                "candidate_user_id": row.user_id,
                "candidate_name": candidate.name if candidate else None,
                "job_title": job.title if job else None,
                "submission": {
                    "id": submission.id,
                    "status": submission.status,
                    "handover_state": submission.handover_state,
                }
                if submission
                else None,
                "placement": public(placement) if placement else None,
                "employee_id": employee.id if employee else None,
                "status": row.status,
                "applied_at": row.applied_at,
                "source_type": row.source_type,
                "submitted_by": row.submitted_by,
                "current_owner": row.current_owner,
                "candidate_consent": row.candidate_consent,
                "agency_id": (
                    db.scalar(
                        select(m.CandidateShareConsent.agency_id).where(
                            m.CandidateShareConsent.application_id == row.id,
                            m.CandidateShareConsent.status == "GRANTED",
                            m.CandidateShareConsent.target_type == "AGENCY",
                        )
                    )
                    if row.source_type == "AGENCY"
                    else None
                ),
                "offer": (
                    {
                        "id": offer.id,
                        "status": offer.status,
                        "approval_status": offer.approval_status,
                        "title": offer.title,
                    }
                    if offer
                    else None
                ),
                "interview": (
                    {
                        **public(interview),
                        "round": public(round_row) if round_row else None,
                        "report": public(report) if report else None,
                        "panel": {
                            "required_reviewers": configured_reviewers,
                            "submitted_reviewers": sorted({review.reviewer_user_id for review in reviews}),
                            "pending_reviewers": sorted(
                                set(configured_reviewers) - {review.reviewer_user_id for review in reviews}
                            ),
                            "complete": not configured_reviewers
                            or interview.status in {"COMPLETED", "FAILED", "CANCELLED", "NO_SHOW", "EXPIRED"},
                        },
                    }
                    if interview
                    else None
                ),
            }
        )
    return result


@router.get("/jobs/{job_id}/agency-pipeline")
def company_agency_pipeline(job_id: str, user=Depends(company_user), db=Depends(get_db)):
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
    return company_pipeline_projection(db, job, organization.id)


@router.get("/applications/{application_id}/agency-scorecards")
def list_agency_scorecards(application_id: str, user=Depends(company_user), db=Depends(get_db)):
    organization = current_company(db, user)
    application = db.get(m.Application, application_id)
    job = db.get(m.Job, application.job_id) if application else None
    if not application or not job or job.organization_id != organization.id:
        raise HTTPException(404, "Application not found")
    rows = db.scalars(
        select(m.AgencyScorecard)
        .where(m.AgencyScorecard.application_id == application.id)
        .order_by(m.AgencyScorecard.created_at.desc())
    ).all()
    return {"items": [public(row) for row in rows]}


@router.post("/applications/{application_id}/agency-scorecard", status_code=201)
def save_agency_scorecard(
    application_id: str,
    data: s.AgencyScorecardInput,
    user=Depends(company_user),
    db=Depends(get_db),
):
    organization = current_company(db, user)
    application = db.get(m.Application, application_id)
    job = db.get(m.Job, application.job_id) if application else None
    submission = db.scalar(
        select(m.AgencyCandidateSubmission).where(m.AgencyCandidateSubmission.application_id == application_id)
    )
    if not application or not job or job.organization_id != organization.id or not submission:
        raise HTTPException(404, "Agency submission not found")
    row = db.scalar(
        select(m.AgencyScorecard).where(
            m.AgencyScorecard.submission_id == submission.id,
            m.AgencyScorecard.reviewer_user_id == user.id,
        )
    )
    if not row:
        row = m.AgencyScorecard(
            submission_id=submission.id,
            application_id=application.id,
            agency_id=submission.agency_id,
            company_organization_id=organization.id,
            job_id=job.id,
            candidate_user_id=application.user_id,
            reviewer_user_id=user.id,
            reviewer_role="COMPANY",
        )
        db.add(row)
    row.score = data.score
    row.dimensions = data.dimensions
    row.feedback = data.feedback
    row.responded_at = m.utcnow()
    audit(db, user.id, "company.agency_scorecard.saved", row.id, application_id=application.id, score=data.score)
    db.commit()
    db.refresh(row)
    return public(row)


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
    if (
        not application
        or not job
        or job.organization_id != organization.id
        or not db.scalar(select(m.Job.id).where(m.Job.id == job.id, job_scope_predicate(db, user)))
    ):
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
    if (
        not application
        or not job
        or job.organization_id != organization.id
        or not db.scalar(select(m.Job.id).where(m.Job.id == job.id, job_scope_predicate(db, user)))
    ):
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
    offer.status = "DRAFT"
    offer.approval_status = "PENDING"
    offer.sent_at = None
    db.add(offer)
    db.flush()
    ensure_offer_approval_chain(db, offer, organization.id, user.id)
    record_offer_relationships(db, offer, user)
    if application.status != "OFFER":
        record_application_decision(db, application, user, "OFFER", "Company offer issued after human review.")
    candidate = db.get(m.User, application.user_id)
    if candidate and candidate.candidate_status != "EMPLOYEE":
        record_candidate_status(
            db,
            candidate,
            "OFFERED",
            actor_id=user.id,
            note="Company issued an offer.",
            application_id=application.id,
            offer_id=offer.id,
            validate=False,
        )
    audit(db, user.id, "company.application.offer_issued", application.id, offer_id=offer.id)
    db.commit()
    db.refresh(offer)
    return {"application": public(application), "offer": public(offer)}


@router.get("/applications/{application_id}/offer/approvals")
def company_offer_approvals(application_id: str, user=Depends(company_user), db=Depends(get_db)):
    organization = current_company(db, user)
    application = db.get(m.Application, application_id)
    job = db.get(m.Job, application.job_id) if application else None
    offer = db.scalar(select(m.Offer).where(m.Offer.application_id == application_id)) if application else None
    if not application or not job or job.organization_id != organization.id or not offer:
        raise HTTPException(404, "Offer not found")
    rows = db.scalars(
        select(m.OfferApproval).where(m.OfferApproval.offer_id == offer.id).order_by(m.OfferApproval.created_at)
    ).all()
    return {
        "offer_id": offer.id,
        "approval_status": offer.approval_status,
        "current_stage": current_offer_approval(db, offer).stage if current_offer_approval(db, offer) else None,
        "items": [
            {
                "id": row.id,
                "stage": row.stage,
                "status": row.status,
                "requested_by": row.requested_by,
                "approver_user_id": row.approver_user_id,
                "note": row.note,
                "decided_at": row.decided_at,
            }
            for row in rows
        ],
    }


@router.post("/applications/{application_id}/offer/approvals/{approval_id}")
def decide_company_offer_approval(
    application_id: str,
    approval_id: str,
    data: s.OfferApprovalDecisionInput,
    user=Depends(company_user),
    db=Depends(get_db),
):
    organization = current_company(db, user)
    application = db.get(m.Application, application_id)
    job = db.get(m.Job, application.job_id) if application else None
    offer = db.scalar(select(m.Offer).where(m.Offer.application_id == application_id)) if application else None
    if not application or not job or job.organization_id != organization.id or not offer:
        raise HTTPException(404, "Offer not found")
    approval = db.scalar(
        select(m.OfferApproval).where(m.OfferApproval.id == approval_id, m.OfferApproval.offer_id == offer.id)
    )
    current = require_current_stage(db, offer, user.id)
    if not approval or approval.id != current.id:
        raise HTTPException(409, "Approvals must be completed in order")
    if data.decision == "REJECT" and not data.note.strip():
        raise HTTPException(422, "A rejection reason is required")
    approval.status = "APPROVED" if data.decision == "APPROVE" else "REJECTED"
    approval.approver_user_id = user.id
    approval.note = data.note
    approval.decided_at = m.utcnow()
    history = list(offer.approval_history or [])
    history.append(
        {
            "stage": approval.stage,
            "status": approval.status,
            "actor_user_id": user.id,
            "note": data.note,
            "at": m.utcnow().isoformat(),
        }
    )
    offer.approval_history = history
    if approval.status == "REJECTED":
        offer.approval_status = "REJECTED"
        offer.status = "REJECTED"
    elif approval_chain_complete(db, offer):
        offer.approval_status = "APPROVED"
        offer.status = "SENT"
        offer.sent_at = m.utcnow()
        notify(
            db,
            application.user_id,
            "Offer received",
            f"You received an offer for {offer.title}.",
            f"/applications/{application.id}",
            "application",
        )
    audit(db, user.id, "company.offer.approval_decided", offer.id, stage=approval.stage, status=approval.status)
    db.commit()
    return {
        "offer_id": offer.id,
        "approval_id": approval.id,
        "stage": approval.stage,
        "status": approval.status,
        "offer_status": offer.status,
        "approval_status": offer.approval_status,
    }


@router.post("/applications/{application_id}/placement")
def company_application_placement(
    application_id: str,
    data: s.CompanyPlacementInput,
    user=Depends(company_user),
    db=Depends(get_db),
):
    """Company-owned confirmation of joining, placement and agency handover."""
    organization = current_company(db, user)
    application = db.get(m.Application, application_id)
    job = db.get(m.Job, application.job_id) if application else None
    if not application or not job or job.organization_id != organization.id or application.source_type != "AGENCY":
        raise HTTPException(404, "Agency application not found")
    submission = db.scalar(
        select(m.AgencyCandidateSubmission).where(m.AgencyCandidateSubmission.application_id == application.id)
    )
    if not submission:
        raise HTTPException(409, "The agency submission record is missing")
    agency = db.get(m.Agency, submission.agency_id)
    now = m.utcnow()
    joining = data.joining_date.astimezone(timezone.utc).replace(tzinfo=None) if data.joining_date else now
    placement = db.scalar(select(m.AgencyPlacement).where(m.AgencyPlacement.submission_id == submission.id))
    if data.action in {"JOINING_CONFIRMED", "PLACEMENT_CONFIRMED"} and not placement:
        fee_amount, currency, replacement_days = fee_for_submission(db, submission)
        placement = m.AgencyPlacement(
            submission_id=submission.id,
            agency_id=submission.agency_id,
            company_organization_id=organization.id,
            candidate_user_id=submission.candidate_user_id,
            job_id=job.id,
            replacement_period_days=replacement_days,
            fee_amount=fee_amount,
            fee_currency=currency or "INR",
            fee_status="ELIGIBLE" if fee_amount is not None else "ELIGIBILITY_PENDING",
            handover_checklist={"candidate_identity_confirmed": True, "candidate_consent_confirmed": True},
        )
        db.add(placement)
        db.flush()
    if data.action == "JOINING_CONFIRMED":
        placement.joining_date = joining
        placement.status = "JOINING_CONFIRMED"
        placement.handover_checklist = {**(placement.handover_checklist or {}), "joining_date_confirmed": True}
        submission.status = "HIRED"
        submission.handover_state = "JOINING_CONFIRMED"
    elif data.action == "PLACEMENT_CONFIRMED":
        placement.joining_date = placement.joining_date or joining
        placement.placement_confirmed_at = now
        placement.replacement_period_end = placement.joining_date + timedelta(days=placement.replacement_period_days)
        placement.status = "REPLACEMENT_PERIOD_ACTIVE"
        placement.handover_checklist = {
            **(placement.handover_checklist or {}),
            "company_received_candidate_data": True,
            "joining_date_confirmed": True,
            "placement_confirmed": True,
        }
        submission.status = "HIRED"
        submission.handover_state = "PLACEMENT_CONFIRMED"
    elif data.action == "HANDOVER_COMPLETE":
        if not placement:
            raise HTTPException(409, "Confirm the placement before completing handover")
        placement.status = "HANDOVER_COMPLETE"
        placement.handover_checklist = {**(placement.handover_checklist or {}), "company_handover_confirmed": True}
        submission.handover_state = "HANDOVER_COMPLETE"
        submission.status = "HANDOVER_COMPLETE"
    else:
        if not placement:
            raise HTTPException(409, "There is no placement to dispute")
        placement.status = "DISPUTED"
        placement.dispute_status = "OPEN"
        placement.dispute_note = data.note
        submission.handover_state = "PLACEMENT_DISPUTED"
    submission.company_decision_at = now
    db.flush()
    record_placement_relationships(db, placement, user)
    audit(db, user.id, "company.agency_placement.updated", placement.id, placement_action=data.action, note=data.note)
    if agency:
        for member_id in db.scalars(
            select(m.AgencyMember.user_id).where(
                m.AgencyMember.agency_id == agency.id,
                m.AgencyMember.active.is_(True),
            )
        ).all():
            notify(
                db,
                member_id,
                "Placement updated",
                f"{job.title}: company recorded {data.action.replace('_', ' ').lower()}.",
                "/agency",
                "placement",
            )
    db.commit()
    db.refresh(placement)
    return {
        "placement": public(placement),
        "submission": public(submission),
        "status": placement.status,
        "fee_status": placement.fee_status,
    }


@router.get("/jobs/{job_id}/recruitment-workflow")
def company_recruitment_workflow(job_id: str, user=Depends(company_user), db=Depends(get_db)):
    """Read the full owned workflow, including internal stages, for its editor."""
    organization = current_company(db, user)
    job = db.scalar(
        select(m.Job).where(
            m.Job.id == job_id,
            m.Job.organization_id == organization.id,
            m.Job.posting_type == "COMPANY",
            job_scope_predicate(db, user),
        )
    )
    if not job:
        raise HTTPException(404, "Job not found")
    stages = db.scalars(
        select(m.RecruitmentStage)
        .where(
            m.RecruitmentStage.job_id == job.id,
            m.RecruitmentStage.active.is_(True),
        )
        .order_by(m.RecruitmentStage.position)
    ).all()
    return {"job_id": job.id, "stages": [public(stage) for stage in stages]}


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
            job_scope_predicate(db, user),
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
        stage.stage_type, stage.visibility, stage.config, stage.active = (
            item.stage_type,
            item.visibility,
            item.config,
            True,
        )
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
            job_scope_predicate(db, user),
        )
    )
    if not job:
        raise HTTPException(404, "Job not found")
    active_reviewer_ids = set(
        db.scalars(
            select(m.User.id).where(
                m.User.organization_id == organization.id,
                m.User.active.is_(True),
            )
        ).all()
    )
    for item in data.rounds:
        config = dict(item.config or {})
        config = validate_round_config(config, item.interview_type)
        reviewer_ids = config.get("reviewer_user_ids", [])
        if (
            not isinstance(reviewer_ids, list)
            or len(reviewer_ids) > 20
            or any(not str(value) for value in reviewer_ids)
        ):
            raise HTTPException(422, "reviewer_user_ids must be a list of at most 20 user IDs")
        reviewer_ids = list(dict.fromkeys(str(value) for value in reviewer_ids))
        if set(reviewer_ids) - active_reviewer_ids:
            raise HTTPException(422, "Every interview reviewer must be an active company member")
        config["reviewer_user_ids"] = reviewer_ids
        config["decision_rule"] = str(config.get("decision_rule") or "UNANIMOUS_PASS").upper()
        if config["decision_rule"] not in {"UNANIMOUS_PASS", "MAJORITY_PASS"}:
            raise HTTPException(422, "decision_rule must be UNANIMOUS_PASS or MAJORITY_PASS")
        item.config = config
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


@router.get("/jobs/{job_id}/interview-workflow")
def company_interview_workflow(job_id: str, user=Depends(company_user), db=Depends(get_db)):
    organization = current_company(db, user)
    job = db.scalar(
        select(m.Job).where(
            m.Job.id == job_id,
            m.Job.organization_id == organization.id,
            m.Job.posting_type == "COMPANY",
            job_scope_predicate(db, user),
        )
    )
    if not job:
        raise HTTPException(404, "Job not found")
    rows = db.scalars(
        select(m.InterviewRound)
        .where(m.InterviewRound.job_id == job.id, m.InterviewRound.active.is_(True))
        .order_by(m.InterviewRound.position)
    ).all()
    return {"job_id": job.id, "rounds": [public(row) for row in rows]}


@router.post("/applications/{application_id}/interviews/{session_id}/retry", status_code=201)
@interview_write_guard
def company_retry_interview(
    application_id: str,
    session_id: str,
    data: s.InterviewRetryInput,
    user=Depends(company_user),
    db=Depends(get_db),
):
    current_company(db, user)
    session = db.scalar(select(m.InterviewSession).where(m.InterviewSession.id == session_id).with_for_update())
    application = db.get(m.Application, application_id)
    if not session or not application or session.application_id != application.id:
        raise HTTPException(404, "Interview session not found")
    successor = authorize_retry(db, session, application, user.id, data.reason)
    audit(
        db,
        user.id,
        "company.interview.retry_authorized",
        successor.id,
        previous_session_id=session.id,
        note=data.reason,
    )
    db.commit()
    return {"session": public(successor), "previous_session_id": session.id}


@router.post("/applications/{application_id}/interviews/{session_id}/review")
@interview_write_guard
def company_review_interview(
    application_id: str,
    session_id: str,
    data: s.InterviewReviewInput,
    user=Depends(company_user),
    db=Depends(get_db),
):
    organization = current_company(db, user)
    session = db.scalar(select(m.InterviewSession).where(m.InterviewSession.id == session_id).with_for_update())
    application = db.get(m.Application, application_id)
    job = db.get(m.Job, application.job_id) if application else None
    if (
        not session
        or not application
        or session.application_id != application.id
        or not job
        or job.organization_id != organization.id
        or not db.scalar(select(m.Job.id).where(m.Job.id == job.id, job_scope_predicate(db, user)))
        or session.status != "AWAITING_REVIEW"
    ):
        raise HTTPException(409, "This interview is not available for review")
    round_row = db.get(m.InterviewRound, session.round_id)
    require_latest_attempt(db, session)
    if data.decision == "RETRY":
        require_retry_reviewer(db, session, application, user.id)
    configured_reviewers = _configured_reviewers(round_row)
    if configured_reviewers and user.id not in configured_reviewers:
        raise HTTPException(403, "You are not assigned to review this interview panel")
    if db.scalar(
        select(m.InterviewReview).where(
            m.InterviewReview.session_id == session.id,
            m.InterviewReview.reviewer_user_id == user.id,
        )
    ):
        raise HTTPException(409, "You have already submitted feedback for this interview")
    if data.conflict_declared:
        raise HTTPException(409, "A reviewer with a declared conflict cannot submit an interview decision")
    required_scorecard = (round_row.config or {}).get("scorecard", []) if round_row else []
    missing_scorecard = [str(item) for item in required_scorecard if str(item) not in data.scorecard]
    if missing_scorecard:
        raise HTTPException(422, "Complete the interview scorecard: " + ", ".join(missing_scorecard))
    db.add(
        m.InterviewReview(
            session_id=session.id,
            reviewer_user_id=user.id,
            decision=data.decision,
            reason=data.reason,
            feedback=data.feedback,
            score=data.score,
            scorecard=data.scorecard,
            conflict_declared=data.conflict_declared,
        )
    )
    db.flush()
    required_reviewers = configured_reviewers or [user.id]
    reviews = db.scalars(
        select(m.InterviewReview)
        .where(m.InterviewReview.session_id == session.id)
        .order_by(m.InterviewReview.created_at)
    ).all()
    submitted = {review.reviewer_user_id for review in reviews}
    if len(submitted) < len(required_reviewers):
        add_event(db, session, "PANEL_REVIEW_SUBMITTED", user.id, {"reviewer_count": len(reviews)})
        audit(db, user.id, "company.interview.review_submitted", session.id, note=data.reason)
        db.commit()
        return {
            "session": public(session),
            "report": None,
            "next_session": None,
            "application_status": application.status,
            "panel": {
                "required_reviewers": required_reviewers,
                "submitted_reviewers": sorted(submitted),
                "pending_reviewers": sorted(set(required_reviewers) - submitted),
                "complete": False,
            },
        }
    decisions = [review.decision for review in reviews if review.reviewer_user_id in required_reviewers]
    decision_rule = str((round_row.config or {}).get("decision_rule") or "UNANIMOUS_PASS").upper()
    passes = sum(decision == "PASS" for decision in decisions)
    passed = (
        passes == len(required_reviewers) if decision_rule == "UNANIMOUS_PASS" else passes > len(required_reviewers) / 2
    )
    scored = [review.score for review in reviews if review.score is not None]
    panel_result = {
        "decision_rule": decision_rule,
        "required_reviewers": required_reviewers,
        "submitted_reviewers": sorted(submitted),
        "decision_counts": {decision: decisions.count(decision) for decision in sorted(set(decisions))},
        "average_score": round(sum(scored) / len(scored), 2) if scored else None,
    }
    session.result = {**(session.result or {}), "panel_review": panel_result}
    session.status = "COMPLETED" if passed else "FAILED"
    report = build_report(db, session, application)
    reason = f"Panel review complete: {panel_result['decision_counts']}"
    retry = not passed and "RETRY" in decisions and set(decisions) <= {"PASS", "RETRY"}
    next_session = (
        authorize_retry(db, session, application, user.id, reason)
        if retry
        else advance_after_review(db, session, application, user.id, passed, reason)
    )
    audit(db, user.id, "company.interview.panel_reviewed", session.id, note=reason, panel=panel_result)
    db.commit()
    return {
        "session": public(session),
        "report": public(report),
        "next_session": public(next_session) if next_session else None,
        "application_status": application.status,
        "panel": {**panel_result, "complete": True},
    }
