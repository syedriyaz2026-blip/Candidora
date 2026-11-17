"""Agency organizations, moderated job publishing, and public job listings."""

import hashlib
import secrets
from datetime import timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import and_, func, or_, select

from backend import models as m
from backend import schemas as s
from backend.agency_access import APPROVED_AGENCY_STATES, agency_job_has_active_contract, current_agency
from backend.agency_operations import create_contract_version, recruiter_has_assignment
from backend.assessment_engine import attach_universal_role, validate_round_config
from backend.candidate_lifecycle import record_candidate_status
from backend.db import get_db
from backend.interviews import (
    add_event,
    advance_after_review,
    authorize_retry,
    build_report,
    interview_write_guard,
    require_latest_attempt,
    require_retry_reviewer,
)
from backend.lifecycle_relationships import record_offer_relationships
from backend.matching import analyze_job_description
from backend.rbac import user_has_role
from backend.recruiting_views import agency_job_view, clean_url, job_values
from backend.recruitment_policy import PUBLIC_JOB_STATES, enforce_posting_limit
from backend.relationship_engine import create_relationship
from backend.security import (
    agency_membership,
    agency_user,
    audit,
    current_user,
    public,
    super_admin_user,
    verified_agency_user,
)
from backend.services import event, notify, record_application_decision, rematch_candidate, rescore_job_applications
from backend.workflow_engine import validate_definition

router = APIRouter(prefix="/api", tags=["Agency recruitment"])


def _agency_candidate_projection(db, candidate, application_id, agency_id):
    """Keep recruiter responses within the candidate's granted contact scope."""
    if not candidate:
        return None
    consent = db.scalar(
        select(m.CandidateShareConsent).where(
            m.CandidateShareConsent.application_id == application_id,
            m.CandidateShareConsent.agency_id == agency_id,
            m.CandidateShareConsent.target_type == "AGENCY",
            m.CandidateShareConsent.status == "GRANTED",
            (m.CandidateShareConsent.expires_at.is_(None) | (m.CandidateShareConsent.expires_at > m.utcnow())),
        )
    )
    allowed = bool(
        consent and set(consent.consent_types or []).intersection({"CONTACT_CANDIDATE", "SHARE_CONTACT_DETAILS"})
    )
    return {
        "id": candidate.id,
        "name": candidate.name,
        "email": candidate.email if allowed else None,
        "contact_redacted": not allowed,
    }


def _redact_candidate_profile(profile_data, contact_allowed):
    if contact_allowed:
        return profile_data or {}
    return {
        key: value
        for key, value in (profile_data or {}).items()
        if key.lower() not in {"email", "phone", "mobile", "mobile_number", "contact_email", "contact_phone"}
    }


@router.post("/agency/client-contracts", status_code=201)
def create_client_contract(data: s.ClientContractInput, user=Depends(agency_user), db=Depends(get_db)):
    agency, membership = current_agency(db, user)
    if membership.role not in {"OWNER", "MANAGER"}:
        raise HTTPException(403, "Only agency managers can create client contracts")
    organization = db.get(m.Organization, data.client_organization_id)
    if not organization or organization.status in {"DELETED", "INACTIVE"}:
        raise HTTPException(404, "Client organization not found")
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
        db, contract, user.id, status="DRAFT", change_note="Initial contract draft", version_number=1
    )
    audit(db, user.id, "agency.client_contract.created", contract.id, organization_id=organization.id)
    db.commit()
    return public(contract)


@router.post("/agency/client-contracts/{contract_id}/revision")
def revise_client_contract(
    contract_id: str, data: s.ContractRevisionInput, user=Depends(agency_user), db=Depends(get_db)
):
    """Submit a controlled contract revision back through company approval."""
    agency, membership = current_agency(db, user)
    if membership.role not in {"OWNER", "MANAGER"}:
        raise HTTPException(403, "Only agency managers can revise client contracts")
    contract = db.scalar(
        select(m.ClientContract).where(m.ClientContract.id == contract_id, m.ClientContract.agency_id == agency.id)
    )
    if not contract:
        raise HTTPException(404, "Client contract not found")
    if contract.status == "TERMINATED":
        raise HTTPException(409, "A terminated contract cannot be revised")
    allowed = {
        "title",
        "contract_type",
        "end_date",
        "terms",
        "value",
        "currency",
        "fee_type",
        "fee_percentage",
        "fixed_placement_fee",
        "replacement_period_days",
        "payment_terms",
        "candidate_ownership_days",
        "submission_limit",
        "covered_industries",
        "covered_locations",
        "covered_job_types",
        "confidentiality_terms",
        "data_processing_terms",
        "contact_persons",
    }
    values = data.model_dump(exclude_unset=True)
    change_note = values.pop("change_note", "")
    if values.get("end_date"):
        values["end_date"] = values["end_date"].astimezone(timezone.utc).replace(tzinfo=None)
    changed = []
    for field in allowed:
        if field in values:
            setattr(contract, field, values[field])
            changed.append(field)
    if not changed:
        raise HTTPException(422, "At least one contract field is required for a revision")
    contract.status = "DRAFT"
    db.flush()
    version = create_contract_version(db, contract, user.id, change_note=change_note, status="DRAFT")
    history = list(contract.approval_history or [])
    history.append(
        {
            "status": "REVISION_DRAFT",
            "version": version.version_number,
            "actor_user_id": user.id,
            "at": m.utcnow().isoformat(),
            "fields": changed,
        }
    )
    contract.approval_history = history
    audit(db, user.id, "agency.client_contract.revised", contract.id, fields=changed)
    db.commit()
    return public(contract)


def ensure_agency_job_authorized(db, job, agency_id):
    """Enforce client authorization before an agency sees company candidate data."""
    if not agency_job_has_active_contract(db, job, agency_id):
        raise HTTPException(403, "An active agency-company authorization is required for this job")
    return job


def agency_job_query(agency_id, q="", status=None):
    statement = (
        select(m.Job)
        .outerjoin(
            m.AgencyJobShare,
            (m.AgencyJobShare.job_id == m.Job.id) & (m.AgencyJobShare.agency_id == agency_id),
        )
        .where(
            or_(
                and_(m.Job.agency_id == agency_id, m.Job.posting_type == "AGENCY"),
                and_(m.Job.posting_type == "COMPANY", m.AgencyJobShare.status == "ACTIVE"),
            )
        )
    )
    if status:
        statement = statement.where(m.Job.lifecycle_status == status)
    if q:
        text = "%" + q.replace("%", "\\%").replace("_", "\\_") + "%"
        statement = statement.where(
            m.Job.title.ilike(text, escape="\\")
            | m.Job.company.ilike(text, escape="\\")
            | m.Job.description.ilike(text, escape="\\")
        )
    return statement


# The SEO/public router owns ``/api/public/jobs``.  Keep the legacy agency
# projection available under an explicit namespace so it cannot shadow the
# canonical public contract or generate duplicate OpenAPI operation IDs.
@router.get("/agency/public/jobs", include_in_schema=False)
def public_jobs(
    q: str = "",
    location: str = "",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db=Depends(get_db),
):
    statement = select(m.Job).where(
        m.Job.posting_type.in_(["AGENCY", "COMPANY"]),
        m.Job.hiring_mode.in_(["DIRECT_ONLY", "DIRECT_AND_AGENCY"]),
        m.Job.lifecycle_status.in_(PUBLIC_JOB_STATES),
        m.Job.approval_status == "APPROVED",
        m.Job.ignored.is_(False),
        (m.Job.expires_at.is_(None) | (m.Job.expires_at > m.utcnow())),
        (m.Job.application_deadline.is_(None) | (m.Job.application_deadline > m.utcnow())),
    )
    if q:
        text = "%" + q.replace("%", "\\%").replace("_", "\\_") + "%"
        statement = statement.where(
            m.Job.title.ilike(text, escape="\\")
            | m.Job.company.ilike(text, escape="\\")
            | m.Job.description.ilike(text, escape="\\")
        )
    if location:
        location_text = "%" + location.replace("%", "\\%").replace("_", "\\_") + "%"
        statement = statement.where(m.Job.location.ilike(location_text, escape="\\"))
    total = db.scalar(select(func.count()).select_from(statement.subquery()))
    rows = db.scalars(
        statement.order_by(m.Job.published_at.desc(), m.Job.created_at.desc(), m.Job.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return {"items": [agency_job_view(db, row) for row in rows], "total": total, "page": page, "page_size": page_size}


@router.get("/agency/public/jobs/{job_id}", include_in_schema=False)
def public_job(job_id: str, db=Depends(get_db)):
    job = db.scalar(
        select(m.Job).where(
            m.Job.id == job_id,
            m.Job.posting_type.in_(["AGENCY", "COMPANY"]),
            m.Job.hiring_mode.in_(["DIRECT_ONLY", "DIRECT_AND_AGENCY"]),
            m.Job.lifecycle_status.in_(PUBLIC_JOB_STATES),
            m.Job.approval_status == "APPROVED",
            m.Job.ignored.is_(False),
            (m.Job.expires_at.is_(None) | (m.Job.expires_at > m.utcnow())),
            (m.Job.application_deadline.is_(None) | (m.Job.application_deadline > m.utcnow())),
        )
    )
    if not job:
        raise HTTPException(404, "Job not found")
    return agency_job_view(db, job)


@router.get("/agency/profile")
def agency_profile(user=Depends(agency_user), db=Depends(get_db)):
    agency, membership = current_agency(db, user)
    return public(agency) | {"verification_status": agency.status, "membership_role": membership.role}


@router.put("/agency/profile")
def update_agency_profile(data: s.AgencyProfileInput, user=Depends(agency_user), db=Depends(get_db)):
    agency, membership = current_agency(db, user)
    if membership.role not in {"OWNER", "MANAGER"}:
        raise HTTPException(403, "Only agency managers can edit the organization profile")
    agency.name, agency.description = data.name, data.description
    agency.contact_email, agency.contact_phone = str(data.contact_email).lower(), data.contact_phone
    agency.website, agency.verification_info = str(data.website or ""), data.verification_info
    audit(db, user.id, "agency.profile.updated", agency.id)
    db.commit()
    return public(agency) | {"verification_status": agency.status}


@router.get("/agency/members")
def agency_members(user=Depends(agency_user), db=Depends(get_db)):
    agency, _ = current_agency(db, user)
    rows = db.scalars(
        select(m.AgencyMember).where(m.AgencyMember.agency_id == agency.id).order_by(m.AgencyMember.created_at)
    ).all()
    return [{**public(row), "user": public(db.get(m.User, row.user_id))} for row in rows]


@router.post("/agency/members", status_code=201)
def add_agency_member(data: s.AgencyMemberInput, user=Depends(agency_user), db=Depends(get_db)):
    agency, membership = current_agency(db, user)
    if membership.role not in {"OWNER", "MANAGER"}:
        raise HTTPException(403, "Only agency managers can manage recruiters")
    member_user = db.scalar(select(m.User).where(m.User.email == str(data.email).lower()))
    if not member_user or member_user.account_type != "agency":
        raise HTTPException(422, "Recruiter must have an agency account")
    if db.scalar(
        select(m.AgencyMember).where(m.AgencyMember.agency_id == agency.id, m.AgencyMember.user_id == member_user.id)
    ):
        raise HTTPException(409, "This recruiter is already a member of the agency")
    db.add(m.AgencyMember(agency_id=agency.id, user_id=member_user.id, role=data.role, active=True))
    audit(db, user.id, "agency.member.added", member_user.id, agency_id=agency.id, role=data.role)
    db.commit()
    return {"user": public(member_user), "role": data.role, "agency_id": agency.id}


@router.post("/agency/invitations", status_code=201)
def invite_agency_member(data: s.AgencyInvitationInput, user=Depends(agency_user), db=Depends(get_db)):
    agency, membership = current_agency(db, user)
    if membership.role not in {"OWNER", "MANAGER"}:
        raise HTTPException(403, "Only agency managers can invite recruiters")
    token = secrets.token_urlsafe(32)
    invitations = db.scalar(
        select(m.SystemSetting).where(
            m.SystemSetting.user_id == agency.owner_user_id, m.SystemSetting.key == "agency_invitations"
        )
    )
    if not invitations:
        invitations = m.SystemSetting(user_id=agency.owner_user_id, key="agency_invitations")
        db.add(invitations)
    now = m.utcnow()
    existing = (invitations.value or {}).get("items", [])
    existing = [item for item in existing if item.get("expires_at", "") > now.isoformat() and not item.get("accepted")]
    existing.append(
        {
            "token_hash": hashlib.sha256(token.encode()).hexdigest(),
            "email": str(data.email).lower(),
            "role": data.role,
            "agency_id": agency.id,
            "expires_at": (now + timedelta(days=7)).isoformat(),
        }
    )
    invitations.value = {"items": existing[-50:]}
    target = db.scalar(select(m.User).where(m.User.email == str(data.email).lower()))
    if target:
        notify(
            db,
            target.id,
            "Agency invitation",
            f"You have been invited to join {agency.name} as a {data.role.lower()}.",
            "/agency",
            "agency",
        )
    audit(db, user.id, "agency.invitation.created", agency.id, invitee=str(data.email).lower(), role=data.role)
    db.commit()
    return {
        "token": token,
        "expires_at": existing[-1]["expires_at"],
        "email": str(data.email).lower(),
        "role": data.role,
    }


@router.post("/agency/invitations/{token}/accept")
def accept_agency_invitation(token: str, user=Depends(current_user), db=Depends(get_db)):
    digest = hashlib.sha256(token.encode()).hexdigest()
    rows = db.scalars(select(m.SystemSetting).where(m.SystemSetting.key == "agency_invitations")).all()
    for setting in rows:
        items = (setting.value or {}).get("items", [])
        invite = next(
            (
                item
                for item in items
                if item.get("token_hash") == digest
                and item.get("expires_at", "") > m.utcnow().isoformat()
                and not item.get("accepted")
            ),
            None,
        )
        if not invite:
            continue
        if invite["email"] != user.email.lower():
            raise HTTPException(403, "This invitation belongs to a different email address")
        if db.scalar(
            select(m.AgencyMember).where(
                m.AgencyMember.agency_id == invite["agency_id"], m.AgencyMember.user_id == user.id
            )
        ):
            raise HTTPException(409, "You are already a member of this agency")
        db.add(m.AgencyMember(agency_id=invite["agency_id"], user_id=user.id, role=invite["role"], active=True))
        invite["accepted"] = True
        setting.value = {"items": items}
        audit(db, user.id, "agency.invitation.accepted", invite["agency_id"])
        db.commit()
        return {"accepted": True, "agency_id": invite["agency_id"], "role": invite["role"]}
    raise HTTPException(404, "Invitation is invalid or expired")


@router.get("/agency/jobs")
def agency_jobs(
    q: str = "",
    status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user=Depends(agency_user),
    db=Depends(get_db),
):
    agency, _ = current_agency(db, user)
    statement = agency_job_query(agency.id, q, status)
    rows = db.scalars(statement.order_by(m.Job.updated_at.desc(), m.Job.id.desc())).all()
    rows = [row for row in rows if agency_job_has_active_contract(db, row, agency.id)]
    total = len(rows)
    start = (page - 1) * page_size
    rows = rows[start : start + page_size]
    return {"items": [agency_job_view(db, row) for row in rows], "total": total, "page": page, "page_size": page_size}


@router.get("/agency/job-shares")
def agency_job_shares(user=Depends(agency_user), db=Depends(get_db)):
    agency, _ = current_agency(db, user)
    rows = db.scalars(
        select(m.AgencyJobShare)
        .where(m.AgencyJobShare.agency_id == agency.id, m.AgencyJobShare.status.in_(["PENDING", "ACTIVE"]))
        .order_by(m.AgencyJobShare.created_at.desc())
    ).all()
    result = []
    for share in rows:
        job = db.get(m.Job, share.job_id)
        # Pending invitations must be visible before acceptance; the ordinary
        # job-access predicate intentionally requires an ACTIVE share.
        contract = db.get(m.ClientContract, share.contract_id)
        now = m.utcnow()
        if (
            not job
            or not contract
            or contract.status != "ACTIVE"
            or contract.agency_id != agency.id
            or contract.client_organization_id != job.organization_id
            or contract.start_date > now
            or (contract.end_date and contract.end_date <= now)
        ):
            continue
        result.append(
            {
                "id": share.id,
                "job_id": job.id,
                "job_title": job.title,
                "organization_id": share.organization_id,
                "agency_id": share.agency_id,
                "contract_id": share.contract_id,
                "status": share.status,
                "permissions": share.permissions or {},
                "max_submissions": share.max_submissions,
                "submission_deadline": share.submission_deadline,
            }
        )
    return {"items": result}


@router.post("/agency/job-shares/{share_id}/accept")
def accept_agency_job_share(share_id: str, user=Depends(agency_user), db=Depends(get_db)):
    agency, membership = current_agency(db, user)
    if membership.role not in {"OWNER", "MANAGER", "RECRUITER"}:
        raise HTTPException(403, "You cannot accept agency job assignments")
    share = db.scalar(
        select(m.AgencyJobShare)
        .where(m.AgencyJobShare.id == share_id, m.AgencyJobShare.agency_id == agency.id)
        .with_for_update()
    )
    job = db.get(m.Job, share.job_id) if share else None
    contract = (
        db.scalar(
            select(m.ClientContract).where(
                m.ClientContract.id == share.contract_id,
                m.ClientContract.client_organization_id == share.organization_id,
                m.ClientContract.agency_id == agency.id,
                m.ClientContract.status == "ACTIVE",
                m.ClientContract.start_date <= m.utcnow(),
                (m.ClientContract.end_date.is_(None) | (m.ClientContract.end_date > m.utcnow())),
            )
        )
        if share
        else None
    )
    if not share or not job or not contract:
        raise HTTPException(404, "Agency job share not found or no longer authorized")
    if share.status != "PENDING":
        raise HTTPException(409, "Only pending agency job shares can be accepted")
    share.status = "ACTIVE"
    share.accepted_by_user_id = user.id
    share.accepted_at = m.utcnow()
    audit(db, user.id, "agency.job_share.accepted", share.id, job_id=job.id, organization_id=share.organization_id)
    db.commit()
    return {"id": share.id, "job_id": share.job_id, "agency_id": share.agency_id, "status": share.status}


@router.post("/agency/jobs/{job_id}/candidate-submissions", status_code=201)
def submit_company_job_candidate(
    job_id: str,
    data: s.AgencyCandidateSubmissionInput,
    user=Depends(agency_user),
    db=Depends(get_db),
):
    """Hand a consented candidate to a company through an active job share."""
    agency, membership = current_agency(db, user)
    if membership.role not in {"OWNER", "MANAGER", "RECRUITER"}:
        raise HTTPException(403, "You cannot submit candidates")
    job = db.scalar(select(m.Job).where(m.Job.id == job_id, m.Job.posting_type == "COMPANY"))
    if not job:
        raise HTTPException(404, "Company job not found")
    if job.hiring_mode not in {"AGENCY_ONLY", "DIRECT_AND_AGENCY"}:
        raise HTTPException(409, "This job does not allow agency sourcing")
    if not agency_job_has_active_contract(db, job, agency.id):
        raise HTTPException(403, "An active agency job share and contract are required")
    if membership.role == "RECRUITER" and not recruiter_has_assignment(
        db, agency.id, user.id, job_id=job.id, client_organization_id=job.organization_id
    ):
        raise HTTPException(403, "A manager-approved recruiter assignment is required for this job")
    share = db.scalar(
        select(m.AgencyJobShare)
        .where(
            m.AgencyJobShare.job_id == job.id,
            m.AgencyJobShare.agency_id == agency.id,
            m.AgencyJobShare.status == "ACTIVE",
        )
        .with_for_update()
    )
    if share.submission_deadline and share.submission_deadline <= m.utcnow():
        raise HTTPException(409, "The agency submission deadline has passed")
    candidate = db.get(m.User, data.candidate_user_id)
    if not candidate or candidate.account_type != "candidate" or not candidate.active:
        raise HTTPException(404, "Candidate not found")
    role = db.scalar(
        select(m.Role).where(m.Role.id == data.role_id, m.Role.user_id == candidate.id, m.Role.enabled.is_(True))
    )
    if not role:
        raise HTTPException(422, "Candidate role not found or disabled")
    application = db.scalar(
        select(m.Application)
        .where(m.Application.user_id == candidate.id, m.Application.job_id == job.id)
        .with_for_update()
    )
    if not application:
        raise HTTPException(409, "Candidate consent must be granted before agency submission")
    consent = db.scalar(
        select(m.CandidateShareConsent).where(
            m.CandidateShareConsent.application_id == application.id,
            m.CandidateShareConsent.candidate_user_id == candidate.id,
            m.CandidateShareConsent.agency_id == agency.id,
            m.CandidateShareConsent.status == "GRANTED",
            (m.CandidateShareConsent.expires_at.is_(None) | (m.CandidateShareConsent.expires_at > m.utcnow())),
        )
    )
    if not consent or application.candidate_consent != "GRANTED":
        raise HTTPException(409, "Candidate consent must be granted before agency submission")
    other_submission = db.scalar(
        select(m.AgencyCandidateSubmission).where(
            m.AgencyCandidateSubmission.application_id == application.id,
            m.AgencyCandidateSubmission.agency_id != agency.id,
        )
    )
    if other_submission:
        raise HTTPException(409, "This candidate was already submitted by another agency")
    if application.source_type == "AGENCY" and application.current_owner == "company":
        raise HTTPException(409, "This candidate has already been submitted for the job")
    if application.applied_at and application.source_type == "DIRECT":
        raise HTTPException(409, "This candidate already submitted a direct application for the job")
    submissions = (
        db.scalar(
            select(func.count(m.Application.id))
            .join(m.CandidateShareConsent, m.CandidateShareConsent.application_id == m.Application.id)
            .where(
                m.Application.job_id == job.id,
                m.Application.source_type == "AGENCY",
                m.Application.submitted_by == "agency",
                m.CandidateShareConsent.agency_id == agency.id,
                m.CandidateShareConsent.status == "GRANTED",
            )
        )
        or 0
    )
    if share.max_submissions is not None and submissions >= share.max_submissions:
        raise HTTPException(409, "The agency submission limit for this job has been reached")
    previous = application.status
    application.source_type = "AGENCY"
    application.submitted_by = "agency"
    application.current_owner = "company"
    application.candidate_consent = "GRANTED"
    application.applied_at = application.applied_at or m.utcnow()
    event(db, application, "SUBMITTED", data.note or "Candidate submitted by an authorized agency.")
    submission = db.scalar(
        select(m.AgencyCandidateSubmission).where(m.AgencyCandidateSubmission.application_id == application.id)
    )
    if submission:
        raise HTTPException(409, "This candidate has already been submitted for the job")
    submission = m.AgencyCandidateSubmission(
        application_id=application.id,
        candidate_user_id=candidate.id,
        agency_id=agency.id,
        recruiter_user_id=user.id,
        company_organization_id=job.organization_id,
        job_id=job.id,
        resume_id=application.resume_id,
        consent_id=consent.id,
        candidate_summary=data.candidate_summary,
        salary_expectation=data.salary_expectation,
        notice_period=data.notice_period,
        availability=data.availability,
        recruiter_notes=data.note,
        company_visibility=data.company_visibility or {"resume": True, "skills": True, "contact_details": False},
        fee_terms={"contract_id": share.contract_id},
        status="SUBMITTED",
        duplicate_status="NEW_CANDIDATE",
        submitted_at=m.utcnow(),
        company_received_at=m.utcnow(),
        handover_state="CANDIDATE_SUBMITTED",
    )
    db.add(submission)
    sourced = db.scalar(
        select(m.AgencyCandidate).where(
            m.AgencyCandidate.agency_id == agency.id,
            m.AgencyCandidate.candidate_user_id == candidate.id,
        )
    )
    if sourced:
        sourced.stage = "SUBMITTED"
        sourced.consent_status = "GRANTED"
    db.add(
        m.ApplicationDecision(
            application_id=application.id,
            actor_user_id=user.id,
            from_status=previous,
            to_status="SUBMITTED",
            reason=data.note or "Agency candidate submission",
        )
    )
    relationship_edges = [
        s.RelationshipCreateInput(
            subject_type="CANDIDATE",
            subject_id=candidate.id,
            relationship_type="REPRESENTED_BY",
            target_type="AGENCY",
            target_id=agency.id,
            scope_type="JOB",
            scope_id=job.id,
            consent_id=consent.id,
            source_type="AGENCY_SUBMISSION",
            source_id=submission.id,
            reason="Candidate represented for an authorized company job submission.",
        ),
        s.RelationshipCreateInput(
            subject_type="CANDIDATE",
            subject_id=candidate.id,
            relationship_type="SUBMITTED_TO",
            target_type="JOB",
            target_id=job.id,
            scope_type="APPLICATION",
            scope_id=application.id,
            consent_id=consent.id,
            source_type="AGENCY_SUBMISSION",
            source_id=submission.id,
            reason="Agency submitted the consented candidate to the company job.",
        ),
        s.RelationshipCreateInput(
            subject_type="APPLICATION",
            subject_id=application.id,
            relationship_type="RECEIVED_BY",
            target_type="ORGANIZATION",
            target_id=job.organization_id,
            scope_type="JOB",
            scope_id=job.id,
            consent_id=consent.id,
            source_type="AGENCY_SUBMISSION",
            source_id=submission.id,
            reason="Company received the agency submission.",
        ),
        s.RelationshipCreateInput(
            subject_type="AGENCY",
            subject_id=agency.id,
            relationship_type="CONTRACTED_WITH",
            target_type="ORGANIZATION",
            target_id=job.organization_id,
            scope_type="JOB",
            scope_id=job.id,
            source_type="AGENCY_SUBMISSION",
            source_id=share.contract_id,
            reason="Active client contract covers this job submission.",
        ),
    ]
    existing_contract_edge = db.scalar(
        select(m.EntityRelationship).where(
            m.EntityRelationship.subject_type == "AGENCY",
            m.EntityRelationship.subject_id == agency.id,
            m.EntityRelationship.relationship_type == "CONTRACTED_WITH",
            m.EntityRelationship.target_type == "ORGANIZATION",
            m.EntityRelationship.target_id == job.organization_id,
            m.EntityRelationship.scope_type == "JOB",
            m.EntityRelationship.scope_id == job.id,
            m.EntityRelationship.status == "ACTIVE",
        )
    )
    if existing_contract_edge:
        relationship_edges.pop()
    for edge in relationship_edges:
        create_relationship(db, edge, user)
    org_members = db.scalars(
        select(m.User).where(m.User.organization_id == job.organization_id, m.User.active.is_(True))
    ).all()
    for member in org_members:
        notify(
            db,
            member.id,
            "Agency candidate submitted",
            f"{candidate.name} was submitted for {job.title}.",
            "/company",
            "application",
        )
    audit(db, user.id, "agency.candidate_submitted_to_company", application.id, job_id=job.id, agency_id=agency.id)
    db.commit()
    return {
        "id": application.id,
        "job_id": job.id,
        "candidate_user_id": candidate.id,
        "agency_id": agency.id,
        "status": application.status,
        "source_type": application.source_type,
        "current_owner": application.current_owner,
        "candidate_consent": application.candidate_consent,
        "submission_id": submission.id,
        "submission_status": submission.status,
    }


@router.post("/agency/jobs", status_code=201)
def create_agency_job(data: s.AgencyJobInput, user=Depends(agency_user), db=Depends(get_db)):
    agency, membership = current_agency(db, user)
    if membership.role not in {"OWNER", "MANAGER", "RECRUITER"}:
        raise HTTPException(403, "You cannot create jobs for this agency")
    enforce_posting_limit(db, "agency", agency.id)
    values, url = job_values(data), clean_url(data.url)
    client_organization = None
    if data.client_organization_id:
        client_organization = db.get(m.Organization, data.client_organization_id)
        contract = db.scalar(
            select(m.ClientContract).where(
                m.ClientContract.client_organization_id == data.client_organization_id,
                m.ClientContract.agency_id == agency.id,
                m.ClientContract.status == "ACTIVE",
            )
        )
        if not client_organization or not contract:
            raise HTTPException(403, "An active agency-company contract is required to post for this company")
    fingerprint = hashlib.sha256((agency.id + "|" + url).encode()).hexdigest()
    if db.scalar(select(m.Job).where(m.Job.agency_id == agency.id, m.Job.fingerprint == fingerprint)):
        raise HTTPException(409, "Your agency already has a job with this URL")
    normalized = data.company.strip().casefold()
    company = db.scalar(select(m.Company).where(m.Company.user_id == user.id, m.Company.normalized_name == normalized))
    if not company:
        company = m.Company(user_id=user.id, name=data.company, normalized_name=normalized, location=data.location)
        db.add(company)
        db.flush()
    job = m.Job(
        user_id=user.id,
        agency_id=agency.id,
        organization_id=client_organization.id if client_organization else None,
        company_id=company.id,
        url=url,
        fingerprint=fingerprint,
        posting_type="AGENCY",
        approval_status="DRAFT",
        lifecycle_status="DRAFT",
        posted_at=m.utcnow(),
        **{key: value for key, value in values.items() if key != "details"},
        details=values["details"],
    )
    job.requirements = analyze_job_description(job)
    db.add(job)
    db.flush()
    attach_universal_role(db, job)
    audit(db, user.id, "agency.job.created", job.id)
    if data.submit_for_review:
        if agency.status not in APPROVED_AGENCY_STATES:
            raise HTTPException(403, "Agency approval is required before submitting a job for review")
        job.approval_status, job.lifecycle_status = "PENDING_REVIEW", "PENDING_REVIEW"
        audit(db, user.id, "agency.job.submitted", job.id)
    db.commit()
    return agency_job_view(db, job)


@router.put("/agency/jobs/{job_id}")
def update_agency_job(job_id: str, data: s.AgencyJobInput, user=Depends(agency_user), db=Depends(get_db)):
    agency, _ = current_agency(db, user)
    job = db.scalar(
        select(m.Job).where(m.Job.id == job_id, m.Job.agency_id == agency.id, m.Job.posting_type == "AGENCY")
    )
    if not job:
        raise HTTPException(404, "Job not found")
    if job.lifecycle_status in {"CLOSED", "ARCHIVED"}:
        raise HTTPException(409, "Closed or archived jobs cannot be edited")
    values = job_values(data)
    url = clean_url(data.url)
    fingerprint = hashlib.sha256((agency.id + "|" + url).encode()).hexdigest()
    if db.scalar(
        select(m.Job).where(m.Job.agency_id == agency.id, m.Job.fingerprint == fingerprint, m.Job.id != job.id)
    ):
        raise HTTPException(409, "Your agency already has a job with this URL")
    for key, value in values.items():
        setattr(job, key, value)
    job.url = url
    job.fingerprint = fingerprint
    job.requirements = analyze_job_description(job)
    job.requirements_version += 1
    rescore_job_applications(db, job)
    if job.lifecycle_status == "PUBLISHED":
        job.lifecycle_status, job.approval_status, job.published_at = "PENDING_REVIEW", "PENDING_REVIEW", None
    if data.submit_for_review:
        if agency.status not in APPROVED_AGENCY_STATES:
            raise HTTPException(403, "Agency approval is required before submitting a job for review")
        job.lifecycle_status, job.approval_status = "PENDING_REVIEW", "PENDING_REVIEW"
    audit(db, user.id, "agency.job.updated", job.id)
    db.commit()
    return agency_job_view(db, job)


@router.post("/agency/jobs/{job_id}/submit", status_code=202)
def submit_agency_job(job_id: str, user=Depends(verified_agency_user), db=Depends(get_db)):
    return change_job_status(job_id, s.AgencyJobStatusInput(action="SUBMIT"), user, db)


@router.post("/agency/jobs/{job_id}/status")
def change_job_status(
    job_id: str, data: s.AgencyJobStatusInput, user=Depends(verified_agency_user), db=Depends(get_db)
):
    agency, _ = current_agency(db, user, require_approved=True)
    job = db.scalar(
        select(m.Job).where(m.Job.id == job_id, m.Job.agency_id == agency.id, m.Job.posting_type == "AGENCY")
    )
    if not job:
        raise HTTPException(404, "Job not found")
    transitions = {
        "SUBMIT": {"DRAFT", "REJECTED", "PAUSED"},
        "PAUSE": {"PUBLISHED"},
        "CLOSE": {"PUBLISHED", "PAUSED"},
        "REOPEN": {"CLOSED"},
        "ARCHIVE": {"DRAFT", "REJECTED", "PAUSED", "CLOSED"},
    }
    if job.lifecycle_status not in transitions[data.action]:
        raise HTTPException(409, f"Cannot {data.action.lower()} a job in {job.lifecycle_status.lower()} state")
    if data.action == "SUBMIT":
        job.lifecycle_status, job.approval_status = "PENDING_REVIEW", "PENDING_REVIEW"
    elif data.action == "PAUSE":
        job.lifecycle_status = "PAUSED"
    elif data.action == "CLOSE":
        job.lifecycle_status = "CLOSED"
    elif data.action == "REOPEN":
        job.lifecycle_status, job.approval_status = "DRAFT", "DRAFT"
    else:
        job.lifecycle_status = "ARCHIVED"
    audit(db, user.id, "agency.job." + data.action.lower(), job.id, note=data.note)
    db.commit()
    return agency_job_view(db, job)


@router.get("/agency/applications")
def agency_applications(user=Depends(agency_user), db=Depends(get_db)):
    agency, _ = current_agency(db, user)
    rows = db.scalars(
        select(m.Application)
        .join(m.Job, m.Job.id == m.Application.job_id)
        .outerjoin(
            m.AgencyJobShare,
            (m.AgencyJobShare.job_id == m.Job.id) & (m.AgencyJobShare.agency_id == agency.id),
        )
        .where(or_(m.Job.agency_id == agency.id, m.AgencyJobShare.agency_id == agency.id))
        .distinct()
        .order_by(m.Application.updated_at.desc())
    ).all()
    rows = [
        row
        for row in rows
        if agency_job_has_active_contract(db, db.get(m.Job, row.job_id), agency.id)
        and (
            db.get(m.Job, row.job_id).agency_id == agency.id
            or (
                row.source_type == "AGENCY"
                and db.scalar(
                    select(m.CandidateShareConsent.id).where(
                        m.CandidateShareConsent.application_id == row.id,
                        m.CandidateShareConsent.agency_id == agency.id,
                        m.CandidateShareConsent.target_type == "AGENCY",
                        m.CandidateShareConsent.status == "GRANTED",
                        (
                            m.CandidateShareConsent.expires_at.is_(None)
                            | (m.CandidateShareConsent.expires_at > m.utcnow())
                        ),
                    )
                )
            )
        )
    ]
    result = []
    for row in rows:
        match = db.scalar(
            select(m.Match).where(
                m.Match.user_id == row.user_id, m.Match.job_id == row.job_id, m.Match.role_id == row.role_id
            )
        )
        stage = db.get(m.RecruitmentStage, row.stage_id) if row.stage_id else None
        offer = db.scalar(select(m.Offer).where(m.Offer.application_id == row.id))
        submission = db.scalar(
            select(m.AgencyCandidateSubmission).where(m.AgencyCandidateSubmission.application_id == row.id)
        )
        candidate = db.get(m.User, row.user_id)
        profile = db.scalar(select(m.Profile).where(m.Profile.user_id == row.user_id))
        candidate_projection = _agency_candidate_projection(db, candidate, row.id, agency.id)
        resume = db.get(m.Resume, row.resume_id) if row.resume_id else None
        interview = db.scalar(
            select(m.InterviewSession)
            .where(m.InterviewSession.application_id == row.id)
            .order_by(m.InterviewSession.created_at.desc(), m.InterviewSession.attempt.desc())
        )
        interview_round = db.get(m.InterviewRound, interview.round_id) if interview else None
        interview_reviews = (
            db.scalars(select(m.InterviewReview).where(m.InterviewReview.session_id == interview.id)).all()
            if interview
            else []
        )
        configured_reviewers = _configured_reviewers(interview_round)
        result.append(
            {
                **public(row),
                "candidate": candidate_projection,
                "candidate_profile": _redact_candidate_profile(
                    profile.data if profile else {},
                    not (candidate_projection or {}).get("contact_redacted", True),
                ),
                "resume": {"id": resume.id, "filename": resume.filename, "parsed": resume.parsed} if resume else None,
                "job": public(db.get(m.Job, row.job_id)),
                "match": public(match) if match else None,
                "stage": public(stage) if stage else None,
                "offer": public(offer) if offer else None,
                "submission": public(submission) if submission else None,
                "interview": (
                    {
                        **public(interview),
                        "round": public(interview_round) if interview_round else None,
                        "report": public(
                            db.scalar(select(m.InterviewReport).where(m.InterviewReport.session_id == interview.id))
                        ),
                        "panel": {
                            "required_reviewers": configured_reviewers,
                            "submitted_reviewers": sorted({review.reviewer_user_id for review in interview_reviews}),
                            "pending_reviewers": sorted(
                                set(configured_reviewers) - {review.reviewer_user_id for review in interview_reviews}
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


@router.get("/agency/jobs/{job_id}/pipeline")
def agency_pipeline(job_id: str, user=Depends(agency_user), db=Depends(get_db)):
    """Return an ATS-style, stage-grouped view of candidates for one agency job."""
    agency, _ = current_agency(db, user)
    job = db.scalar(
        select(m.Job).where(
            m.Job.id == job_id,
            or_(
                and_(m.Job.agency_id == agency.id, m.Job.posting_type == "AGENCY"),
                and_(
                    m.Job.posting_type == "COMPANY",
                    m.Job.id.in_(
                        select(m.AgencyJobShare.job_id).where(
                            m.AgencyJobShare.job_id == job_id,
                            m.AgencyJobShare.agency_id == agency.id,
                            m.AgencyJobShare.status == "ACTIVE",
                        )
                    ),
                ),
            ),
        )
    )
    if not job:
        raise HTTPException(404, "Job not found")
    ensure_agency_job_authorized(db, job, agency.id)
    applications = db.scalars(
        select(m.Application).where(m.Application.job_id == job.id).order_by(m.Application.updated_at.desc())
    ).all()
    if job.posting_type == "COMPANY":
        applications = [
            row
            for row in applications
            if row.source_type == "AGENCY"
            and db.scalar(
                select(m.CandidateShareConsent.id).where(
                    m.CandidateShareConsent.application_id == row.id,
                    m.CandidateShareConsent.agency_id == agency.id,
                    m.CandidateShareConsent.target_type == "AGENCY",
                    m.CandidateShareConsent.status == "GRANTED",
                    (m.CandidateShareConsent.expires_at.is_(None) | (m.CandidateShareConsent.expires_at > m.utcnow())),
                )
            )
        ]
    stages = {
        "SUBMITTED": [],
        "SHORTLISTED": [],
        "INFO_REQUESTED": [],
        "ON_HOLD": [],
        "INTERVIEW_APPROVED": [],
        "OFFER": [],
        "OFFER_ACCEPTED": [],
        "OFFER_DECLINED": [],
        "HIRED": [],
        "REJECTED": [],
        "WITHDRAWN": [],
    }
    for application in applications:
        candidate = db.get(m.User, application.user_id)
        profile = db.scalar(select(m.Profile).where(m.Profile.user_id == application.user_id))
        candidate_projection = _agency_candidate_projection(db, candidate, application.id, agency.id)
        match = db.scalar(
            select(m.Match).where(
                m.Match.user_id == application.user_id,
                m.Match.job_id == application.job_id,
                m.Match.role_id == application.role_id,
            )
        )
        payload = {
            **public(application),
            "candidate": candidate_projection,
            "candidate_profile": _redact_candidate_profile(
                profile.data if profile else {},
                not (candidate_projection or {}).get("contact_redacted", True),
            ),
            "match": public(match) if match else None,
            "stage": public(db.get(m.RecruitmentStage, application.stage_id)) if application.stage_id else None,
            "events": [
                public(event)
                for event in db.scalars(
                    select(m.ApplicationEvent)
                    .where(m.ApplicationEvent.application_id == application.id)
                    .order_by(m.ApplicationEvent.created_at)
                ).all()
            ],
        }
        stages.setdefault(application.status, []).append(payload)
    workflow = db.scalars(
        select(m.RecruitmentStage)
        .where(m.RecruitmentStage.job_id == job.id, m.RecruitmentStage.active.is_(True))
        .order_by(m.RecruitmentStage.position)
    ).all()
    workflow_stages = {stage.key: [] for stage in workflow}
    workflow_stages["UNASSIGNED"] = []
    for application in applications:
        stage = db.get(m.RecruitmentStage, application.stage_id) if application.stage_id else None
        workflow_stages.setdefault(stage.key if stage else "UNASSIGNED", []).append(
            next((item for group in stages.values() for item in group if item["id"] == application.id), None)
        )
    return {
        "job": agency_job_view(db, job),
        "stages": stages,
        "workflow": [public(stage) for stage in workflow],
        "workflow_stages": workflow_stages,
        "totals": {key: len(value) for key, value in stages.items()},
    }


@router.put("/agency/jobs/{job_id}/recruitment-workflow")
def configure_recruitment_workflow(
    job_id: str, data: s.RecruitmentWorkflowInput, user=Depends(agency_user), db=Depends(get_db)
):
    """Configure arbitrary job stages such as screening, assessment, interviews, HR and offer."""
    agency, _ = current_agency(db, user, require_approved=True)
    job = db.scalar(
        select(m.Job).where(m.Job.id == job_id, m.Job.agency_id == agency.id, m.Job.posting_type == "AGENCY")
    )
    if not job:
        raise HTTPException(404, "Job not found")
    agency_membership(db, user, agency.id, {"OWNER", "MANAGER", "RECRUITER"})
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
    audit(db, user.id, "agency.recruitment_workflow.updated", job.id, stages=[stage.key for stage in active])
    db.commit()
    return {"job_id": job.id, "stages": [public(stage) for stage in sorted(active, key=lambda item: item.position)]}


@router.post("/agency/applications/{application_id}/stage")
def move_application_stage(
    application_id: str, data: s.ApplicationStageInput, user=Depends(agency_user), db=Depends(get_db)
):
    application = db.get(m.Application, application_id)
    job = db.get(m.Job, application.job_id) if application else None
    if not application or not job or not job.agency_id:
        raise HTTPException(404, "Application not found")
    ensure_agency_job_authorized(db, job, job.agency_id)
    agency_membership(db, user, job.agency_id, {"OWNER", "MANAGER", "RECRUITER"})
    if application.status in {"REJECTED", "WITHDRAWN", "HIRED"}:
        raise HTTPException(409, "Terminal applications cannot move to another recruitment stage")
    target = db.scalar(
        select(m.RecruitmentStage).where(
            m.RecruitmentStage.id == data.stage_id,
            m.RecruitmentStage.job_id == job.id,
            m.RecruitmentStage.active.is_(True),
        )
    )
    if not target:
        raise HTTPException(404, "Recruitment stage not found")
    previous = db.get(m.RecruitmentStage, application.stage_id) if application.stage_id else None
    application.stage_id = target.id
    db.add(
        m.ApplicationEvent(
            user_id=application.user_id, application_id=application.id, status="STAGE_CHANGED", note=data.note
        )
    )
    audit(
        db,
        user.id,
        "agency.application.stage_changed",
        application.id,
        from_stage=previous.key if previous else None,
        to_stage=target.key,
        note=data.note,
    )
    notify(
        db,
        application.user_id,
        "Recruitment stage updated",
        f"Your application moved to {target.name}.",
        f"/applications/{application.id}",
        "application",
    )
    db.commit()
    return {"application": public(application), "stage": public(target)}


@router.post("/agency/applications/{application_id}/decision")
def decide_application(
    application_id: str, data: s.ApplicationDecisionInput, user=Depends(agency_user), db=Depends(get_db)
):
    application = db.get(m.Application, application_id)
    if not application:
        raise HTTPException(404, "Application not found")
    job = db.get(m.Job, application.job_id)
    if not job or not job.agency_id:
        raise HTTPException(404, "Application not found")
    ensure_agency_job_authorized(db, job, job.agency_id)
    agency_membership(db, user, job.agency_id)
    if (
        data.status in {"REJECTED", "INTERVIEW_APPROVED", "OFFER", "OFFER_ACCEPTED", "OFFER_DECLINED", "HIRED"}
        and not data.reason
    ):
        raise HTTPException(422, "A reason is required for this decision")
    record_application_decision(db, application, user, data.status, data.reason)
    audit(db, user.id, "agency.application." + data.status.lower(), application.id, note=data.reason)
    db.commit()
    return {"application": public(application), "decision": data.status}


@router.post("/agency/applications/{application_id}/offer", status_code=201)
def create_application_offer(application_id: str, data: s.OfferInput, user=Depends(agency_user), db=Depends(get_db)):
    application = db.get(m.Application, application_id)
    job = db.get(m.Job, application.job_id) if application else None
    if not application or not job:
        raise HTTPException(404, "Application not found")
    if job.posting_type == "COMPANY":
        agency, _ = current_agency(db, user)
        if not agency_job_has_active_contract(db, job, agency.id):
            raise HTTPException(404, "Application not found")
        raise HTTPException(403, "Company-owned jobs require the company to issue the official offer")
    if not job.agency_id:
        raise HTTPException(404, "Application not found")
    agency_membership(db, user, job.agency_id, {"OWNER", "MANAGER", "RECRUITER"})
    if application.status not in {"INTERVIEW_APPROVED", "OFFER"}:
        raise HTTPException(409, "An offer can only be created after interview approval")
    pending_round = db.scalar(
        select(m.InterviewSession).where(
            m.InterviewSession.application_id == application.id,
            m.InterviewSession.status.in_({"AUTHORIZED", "SCHEDULED", "IN_PROGRESS", "AWAITING_REVIEW"}),
        )
    )
    if pending_round:
        raise HTTPException(409, "All configured interview rounds must be reviewed before issuing an offer")
    existing = db.scalar(select(m.Offer).where(m.Offer.application_id == application.id))
    if existing and existing.status not in {"SENT", "DRAFT"}:
        raise HTTPException(409, "This offer has already received a candidate response")
    if application.status != "OFFER":
        record_application_decision(db, application, user, "OFFER", "Offer issued after human recruitment review.")
    values = data.model_dump(mode="json")
    for field in ("start_date", "expires_at"):
        if values[field]:
            values[field] = data.__getattribute__(field).astimezone(timezone.utc).replace(tzinfo=None)
    offer = existing or m.Offer(application_id=application.id, agency_id=job.agency_id, created_by_user_id=user.id)
    offer.title, offer.salary, offer.currency = values["title"], values["salary"], values["currency"]
    offer.start_date, offer.expires_at, offer.terms, offer.status = (
        values["start_date"],
        values["expires_at"],
        values["terms"],
        "SENT",
    )
    db.add(offer)
    db.flush()
    record_offer_relationships(db, offer, user)
    candidate = db.get(m.User, application.user_id)
    if candidate and candidate.candidate_status != "EMPLOYEE":
        record_candidate_status(
            db,
            candidate,
            "OFFERED",
            actor_id=user.id,
            note="Agency issued an offer on behalf of the hiring company.",
            application_id=application.id,
            offer_id=offer.id,
            validate=False,
        )
    notify(
        db,
        application.user_id,
        "Offer received",
        f"You received an offer for {offer.title}.",
        f"/applications/{application.id}",
        "application",
    )
    audit(db, user.id, "agency.application.offer_issued", application.id, offer_id=offer.id)
    db.commit()
    return {"application": public(application), "offer": public(offer)}


@router.put("/agency/jobs/{job_id}/interview-workflow")
def configure_interview_workflow(
    job_id: str, data: s.InterviewWorkflowInput, user=Depends(agency_user), db=Depends(get_db)
):
    agency, _ = current_agency(db, user, require_approved=True)
    job = db.scalar(
        select(m.Job).where(m.Job.id == job_id, m.Job.agency_id == agency.id, m.Job.posting_type == "AGENCY")
    )
    if not job:
        raise HTTPException(404, "Job not found")
    agency_membership(db, user, agency.id, {"OWNER", "MANAGER", "RECRUITER"})
    active_member_ids = set(
        db.scalars(
            select(m.AgencyMember.user_id).where(
                m.AgencyMember.agency_id == agency.id,
                m.AgencyMember.active.is_(True),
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
        unknown_reviewers = sorted(set(reviewer_ids) - active_member_ids)
        if unknown_reviewers:
            raise HTTPException(422, "Every interview reviewer must be an active member of this agency")
        config["reviewer_user_ids"] = reviewer_ids
        config["decision_rule"] = str(config.get("decision_rule") or "UNANIMOUS_PASS").upper()
        if config["decision_rule"] not in {"UNANIMOUS_PASS", "MAJORITY_PASS"}:
            raise HTTPException(422, "decision_rule must be UNANIMOUS_PASS or MAJORITY_PASS")
        item.config = config
    existing = db.scalars(select(m.InterviewRound).where(m.InterviewRound.job_id == job.id)).all()
    for round_row in existing:
        round_row.active = False
    for item in data.rounds:
        round_row = next((row for row in existing if row.position == item.position), None)
        if not round_row:
            round_row = m.InterviewRound(job_id=job.id, position=item.position)
            db.add(round_row)
        round_row.name, round_row.interview_type, round_row.config, round_row.active = (
            item.name,
            item.interview_type,
            item.config,
            True,
        )
    audit(db, user.id, "agency.interview_workflow.updated", job.id, note=f"{len(data.rounds)} rounds configured")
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


@router.get("/agency/jobs/{job_id}/interview-workflow")
def agency_interview_workflow(job_id: str, user=Depends(agency_user), db=Depends(get_db)):
    agency, _ = current_agency(db, user)
    job = db.scalar(
        select(m.Job).where(
            m.Job.id == job_id,
            m.Job.agency_id == agency.id,
            m.Job.posting_type == "AGENCY",
        )
    )
    if not job:
        raise HTTPException(404, "Job not found")
    agency_membership(db, user, agency.id, {"OWNER", "MANAGER", "RECRUITER"})
    rows = db.scalars(
        select(m.InterviewRound)
        .where(m.InterviewRound.job_id == job.id, m.InterviewRound.active.is_(True))
        .order_by(m.InterviewRound.position)
    ).all()
    return {"job_id": job.id, "rounds": [public(row) for row in rows]}


@router.get("/agency/workflows")
def agency_workflows(user=Depends(agency_user), db=Depends(get_db)):
    agency, _ = current_agency(db, user)
    return [
        public(row)
        for row in db.scalars(
            select(m.WorkflowDefinition)
            .where(
                (m.WorkflowDefinition.scope_type == "PLATFORM")
                | ((m.WorkflowDefinition.scope_type == "AGENCY") & (m.WorkflowDefinition.scope_id == agency.id))
            )
            .order_by(m.WorkflowDefinition.name, m.WorkflowDefinition.version.desc())
        ).all()
    ]


@router.post("/agency/workflows", status_code=201)
def create_agency_workflow(data: s.WorkflowDefinitionInput, user=Depends(agency_user), db=Depends(get_db)):
    agency, _ = current_agency(db, user, require_approved=True)
    validate_definition(data.trigger, data.definition, data.policy, agency=True)
    version = (
        db.scalar(
            select(func.max(m.WorkflowDefinition.version)).where(
                m.WorkflowDefinition.scope_type == "AGENCY",
                m.WorkflowDefinition.scope_id == agency.id,
                m.WorkflowDefinition.name == data.name,
            )
        )
        or 0
    ) + 1
    row = m.WorkflowDefinition(
        scope_type="AGENCY",
        scope_id=agency.id,
        name=data.name,
        version=version,
        trigger=data.trigger,
        definition=data.definition,
        policy=data.policy,
    )
    db.add(row)
    audit(db, user.id, "agency.workflow.created", row.name, version=version)
    db.commit()
    return public(row)


def _configured_reviewers(round_row):
    config = round_row.config or {} if round_row else {}
    values = config.get("reviewer_user_ids", []) if isinstance(config, dict) else []
    return list(dict.fromkeys(str(value) for value in values if value))


@router.post("/agency/interviews/{session_id}/retry", status_code=201)
@interview_write_guard
def retry_agency_interview(
    session_id: str,
    data: s.InterviewRetryInput,
    user=Depends(agency_user),
    db=Depends(get_db),
):
    session = db.scalar(select(m.InterviewSession).where(m.InterviewSession.id == session_id).with_for_update())
    application = db.get(m.Application, session.application_id) if session else None
    job = db.get(m.Job, application.job_id) if application else None
    if not session or not application or not job or job.posting_type != "AGENCY":
        raise HTTPException(404, "Interview session not found")
    successor = authorize_retry(db, session, application, user.id, data.reason)
    audit(
        db, user.id, "agency.interview.retry_authorized", successor.id, previous_session_id=session.id, note=data.reason
    )
    db.commit()
    return {"session": public(successor), "previous_session_id": session.id}


@router.post("/agency/interviews/{session_id}/review")
@interview_write_guard
def review_interview(session_id: str, data: s.InterviewReviewInput, user=Depends(agency_user), db=Depends(get_db)):
    session = db.scalar(select(m.InterviewSession).where(m.InterviewSession.id == session_id).with_for_update())
    if not session or session.status != "AWAITING_REVIEW":
        raise HTTPException(409, "This interview is not awaiting review")
    application = db.get(m.Application, session.application_id)
    job = db.get(m.Job, application.job_id) if application else None
    if not application or not job or not job.agency_id:
        raise HTTPException(404, "Interview session not found")
    agency_membership(db, user, job.agency_id, {"OWNER", "MANAGER", "RECRUITER"})
    round_row = db.get(m.InterviewRound, session.round_id)
    require_latest_attempt(db, session)
    if data.decision == "RETRY":
        require_retry_reviewer(db, session, application, user.id)
    configured_reviewers = _configured_reviewers(round_row)
    if configured_reviewers and user.id not in configured_reviewers:
        raise HTTPException(403, "You are not assigned to review this interview panel")
    existing_review = db.scalar(
        select(m.InterviewReview).where(
            m.InterviewReview.session_id == session.id,
            m.InterviewReview.reviewer_user_id == user.id,
        )
    )
    if existing_review:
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
    if len({review.reviewer_user_id for review in reviews}) < len(required_reviewers):
        add_event(db, session, "PANEL_REVIEW_SUBMITTED", user.id, {"reviewer_count": len(reviews)})
        audit(db, user.id, "agency.interview.review_submitted", session.id, note=data.reason)
        db.commit()
        return {
            "session": public(session),
            "report": None,
            "next_session": None,
            "application_status": application.status,
            "panel": {
                "required_reviewers": required_reviewers,
                "submitted_reviewers": sorted({review.reviewer_user_id for review in reviews}),
                "pending_reviewers": sorted(set(required_reviewers) - {review.reviewer_user_id for review in reviews}),
                "complete": False,
            },
        }

    decisions = [review.decision for review in reviews if review.reviewer_user_id in required_reviewers]
    decision_rule = str((round_row.config or {}).get("decision_rule") or "UNANIMOUS_PASS").upper()
    passes = sum(decision == "PASS" for decision in decisions)
    passed = (
        passes == len(required_reviewers) if decision_rule == "UNANIMOUS_PASS" else passes > len(required_reviewers) / 2
    )
    average_score = (
        round(
            sum(review.score for review in reviews if review.score is not None)
            / sum(review.score is not None for review in reviews),
            2,
        )
        if any(review.score is not None for review in reviews)
        else None
    )
    panel_result = {
        "decision_rule": decision_rule,
        "required_reviewers": required_reviewers,
        "submitted_reviewers": sorted({review.reviewer_user_id for review in reviews}),
        "decision_counts": {decision: decisions.count(decision) for decision in sorted(set(decisions))},
        "average_score": average_score,
    }
    session.result = {**(session.result or {}), "panel_review": panel_result}
    session.status = "COMPLETED" if passed else "FAILED"
    report = build_report(db, session, application)
    final_reason = f"Panel review complete: {panel_result['decision_counts']}"
    retry = not passed and "RETRY" in decisions and set(decisions) <= {"PASS", "RETRY"}
    next_session = (
        authorize_retry(db, session, application, user.id, final_reason)
        if retry
        else advance_after_review(db, session, application, user.id, passed, final_reason)
    )
    audit(db, user.id, "agency.interview.panel_reviewed", session.id, note=final_reason, panel=panel_result)
    db.commit()
    return {
        "session": public(session),
        "report": public(report),
        "next_session": public(next_session) if next_session else None,
        "application_status": application.status,
        "panel": {**panel_result, "complete": True},
    }


@router.post("/agency/interviews/{session_id}/schedule")
def schedule_agency_interview(
    session_id: str, data: s.InterviewScheduleInput, user=Depends(agency_user), db=Depends(get_db)
):
    """Let an authorized recruiter schedule a human or assessment session."""
    session = db.get(m.InterviewSession, session_id)
    application = db.get(m.Application, session.application_id) if session else None
    job = db.get(m.Job, application.job_id) if application else None
    if not session or not application or not job or not job.agency_id:
        raise HTTPException(404, "Interview session not found")
    agency_membership(db, user, job.agency_id, {"OWNER", "MANAGER", "RECRUITER"})
    if session.status not in {"AUTHORIZED", "SCHEDULED"}:
        raise HTTPException(409, "This interview cannot be scheduled")
    had_calendar_sync = bool((session.evidence or {}).get("calendar_sync"))
    session.scheduled_for = data.scheduled_for.astimezone(timezone.utc).replace(tzinfo=None)
    session.status = "SCHEDULED"
    if had_calendar_sync:
        session.evidence = {key: value for key, value in session.evidence.items() if key != "calendar_sync"}
        add_event(db, session, "CALENDAR_SYNC_INVALIDATED", user.id, {"reason": "interview_rescheduled"})
    add_event(
        db, session, "SCHEDULED", user.id, {"scheduled_for": data.scheduled_for.isoformat(), "scheduled_by": user.id}
    )
    db.add(
        m.Notification(
            user_id=application.user_id,
            title="Interview scheduled",
            body="A recruiter scheduled your next recruitment round.",
            href=f"/applications/{application.id}",
            category="interview",
        )
    )
    audit(db, user.id, "agency.interview.scheduled", session.id, application_id=application.id)
    db.commit()
    return {"session": public(session), "round": public(db.get(m.InterviewRound, session.round_id))}


@router.post("/agency/interviews/{session_id}/no-show")
def mark_agency_interview_no_show(session_id: str, user=Depends(agency_user), db=Depends(get_db)):
    """Record a missed session for an agency-owned posting after its time."""
    session = db.get(m.InterviewSession, session_id)
    application = db.get(m.Application, session.application_id) if session else None
    job = db.get(m.Job, application.job_id) if application else None
    if not session or not application or not job or not job.agency_id:
        raise HTTPException(404, "Interview session not found")
    agency_membership(db, user, job.agency_id, {"OWNER", "MANAGER", "RECRUITER"})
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
    audit(db, user.id, "agency.interview.no_show", session.id, application_id=application.id)
    db.commit()
    return {"session": public(session), "application_id": application.id}


@router.get("/agency/interviews/{session_id}")
def get_agency_interview(session_id: str, user=Depends(agency_user), db=Depends(get_db)):
    session = db.get(m.InterviewSession, session_id)
    application = db.get(m.Application, session.application_id) if session else None
    job = db.get(m.Job, application.job_id) if application else None
    if not session or not application or not job or not job.agency_id:
        raise HTTPException(404, "Interview session not found")
    agency_membership(db, user, job.agency_id, {"OWNER", "MANAGER", "RECRUITER"})
    round_row = db.get(m.InterviewRound, session.round_id)
    configured_reviewers = _configured_reviewers(round_row)
    if configured_reviewers and user.id not in configured_reviewers:
        raise HTTPException(403, "You are not assigned to review this interview panel")
    all_reviews = db.scalars(
        select(m.InterviewReview)
        .where(m.InterviewReview.session_id == session.id)
        .order_by(m.InterviewReview.created_at)
    ).all()
    visible_reviews = (
        all_reviews
        if session.status in {"COMPLETED", "FAILED", "CANCELLED", "NO_SHOW", "EXPIRED"}
        else [review for review in all_reviews if review.reviewer_user_id == user.id]
    )
    return {
        **public(session),
        "application": public(application),
        "round": public(round_row),
        "report": public(db.scalar(select(m.InterviewReport).where(m.InterviewReport.session_id == session.id))),
        "reviews": [public(review) for review in visible_reviews],
        "panel": {
            "required_reviewers": configured_reviewers or [user.id],
            "submitted_reviewers": sorted({review.reviewer_user_id for review in all_reviews}),
            "pending_reviewers": sorted(
                set(configured_reviewers or [user.id]) - {review.reviewer_user_id for review in all_reviews}
            ),
            "complete": not configured_reviewers
            or session.status in {"COMPLETED", "FAILED", "CANCELLED", "NO_SHOW", "EXPIRED"},
        },
        "events": [
            public(event)
            for event in db.scalars(
                select(m.InterviewEvent)
                .where(m.InterviewEvent.session_id == session.id)
                .order_by(m.InterviewEvent.created_at)
            ).all()
        ],
    }


@router.get("/agency/interviews/{session_id}/calendar.ics")
def agency_interview_calendar(session_id: str, user=Depends(agency_user), db=Depends(get_db)):
    session = db.get(m.InterviewSession, session_id)
    application = db.get(m.Application, session.application_id) if session else None
    job = db.get(m.Job, application.job_id) if application else None
    round_row = db.get(m.InterviewRound, session.round_id) if session else None
    if not session or not application or not job or not job.agency_id or not round_row:
        raise HTTPException(404, "Interview session not found")
    agency_membership(db, user, job.agency_id, {"OWNER", "MANAGER", "RECRUITER"})
    if session.status != "SCHEDULED" or not session.scheduled_for:
        raise HTTPException(409, "Only scheduled interviews can be added to a calendar")
    start = session.scheduled_for.replace(tzinfo=timezone.utc)
    duration = int(round_row.config.get("duration_minutes") or 60)
    end = start + timedelta(minutes=max(15, min(duration, 480)))
    stamp = m.utcnow().replace(tzinfo=timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    def escape(value):
        return str(value or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")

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
            f"SUMMARY:{escape('Candidora interview · ' + job.title)}",
            f"DESCRIPTION:{escape(round_row.config.get('instructions') or 'Review interview instructions.')}",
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


@router.post("/agency/interviews/{session_id}/calendar-sync")
def sync_agency_interview_calendar(
    session_id: str, data: s.CalendarSyncInput, user=Depends(agency_user), db=Depends(get_db)
):
    session = db.get(m.InterviewSession, session_id)
    application = db.get(m.Application, session.application_id) if session else None
    job = db.get(m.Job, application.job_id) if application else None
    round_row = db.get(m.InterviewRound, session.round_id) if session else None
    if not session or not application or not job or not job.agency_id or not round_row:
        raise HTTPException(404, "Interview session not found")
    agency_membership(db, user, job.agency_id, {"OWNER", "MANAGER", "RECRUITER"})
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
    start = session.scheduled_for.replace(tzinfo=timezone.utc)
    duration = int(round_row.config.get("duration_minutes") or 60)
    end = start + timedelta(minutes=max(15, min(duration, 480)))
    try:
        from backend.calendar_sync import create_event

        result = create_event(
            db,
            connection,
            f"Candidora interview · {job.title}",
            round_row.config.get("instructions") or "Review your interview instructions.",
            start,
            end,
        )
    except Exception:
        raise HTTPException(502, "Calendar provider could not accept this event") from None
    if not isinstance(result, dict) or not result.get("id"):
        raise HTTPException(502, "Calendar provider returned no event confirmation")
    session.evidence = {
        **session.evidence,
        "calendar_sync": {"provider": data.provider, "event_id": result.get("id", "")},
    }
    add_event(db, session, "CALENDAR_SYNCED", user.id, {"provider": data.provider, "event_id": result.get("id", "")})
    db.commit()
    return {"synced": True, "provider": data.provider, "event_id": result.get("id", "")}


@router.get("/admin/agencies")
def agencies(user=Depends(super_admin_user), db=Depends(get_db)):
    rows = db.scalars(select(m.Agency).order_by(m.Agency.created_at.desc())).all()
    return [{**public(row), "owner": public(db.get(m.User, row.owner_user_id))} for row in rows]


@router.post("/admin/agencies/{agency_id}/decision")
def decide_agency(agency_id: str, data: s.AgencyDecision, user=Depends(super_admin_user), db=Depends(get_db)):
    agency = db.scalar(select(m.Agency).where((m.Agency.id == agency_id) | (m.Agency.owner_user_id == agency_id)))
    if not agency:
        raise HTTPException(404, "Agency not found")
    agency.status = "APPROVED" if data.decision == "VERIFIED" else data.decision
    owner = db.get(m.User, agency.owner_user_id)
    if owner:
        owner.agency_status = agency.status
        notify(
            db,
            owner.id,
            "Agency verification updated",
            f"Your agency verification status is now {agency.status.replace('_', ' ').title()}.",
            "/agency",
            "admin",
        )
    audit(db, user.id, "agency." + data.decision.lower(), agency.id, note=data.note)
    db.commit()
    return public(agency) | {"verification_status": agency.status}


@router.get("/admin/marketplace/jobs")
def moderation_queue(
    status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    user=Depends(super_admin_user),
    db=Depends(get_db),
):
    statement = select(m.Job).where(m.Job.posting_type.in_(["AGENCY", "COMPANY"]))
    if status:
        statement = statement.where(m.Job.lifecycle_status == status)
    total = db.scalar(select(func.count()).select_from(statement.subquery()))
    rows = db.scalars(statement.order_by(m.Job.updated_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return {"items": [agency_job_view(db, row) for row in rows], "total": total, "page": page, "page_size": page_size}


@router.post("/admin/marketplace/jobs/{job_id}/decision")
def decide_job(job_id: str, data: s.AgencyJobDecision, user=Depends(super_admin_user), db=Depends(get_db)):
    job = db.scalar(select(m.Job).where(m.Job.id == job_id, m.Job.posting_type.in_(["AGENCY", "COMPANY"])))
    if not job:
        raise HTTPException(404, "Job not found")
    agency = db.get(m.Agency, job.agency_id) if job.agency_id else None
    if data.decision == "PUBLISHED":
        if job.lifecycle_status != "PENDING_REVIEW":
            raise HTTPException(409, "Only jobs submitted for review can be published")
        if job.posting_type == "AGENCY" and (not agency or agency.status not in APPROVED_AGENCY_STATES):
            raise HTTPException(409, "The agency must be approved before publishing this job")
        job.approval_status, job.lifecycle_status, job.published_at = "APPROVED", "PUBLISHED", m.utcnow()
        for candidate_id in db.scalars(
            select(m.User.id).where(m.User.account_type == "candidate", m.User.active.is_(True))
        ).all():
            rematch_candidate(db, candidate_id)
    elif data.decision == "REJECTED":
        job.approval_status, job.lifecycle_status, job.published_at = "REJECTED", "REJECTED", None
    else:
        job.approval_status, job.lifecycle_status = "APPROVED", data.decision
        job.published_at = None
    notify(
        db,
        job.user_id,
        "Job moderation updated",
        f"{job.title} is now {job.lifecycle_status.replace('_', ' ').title()}.",
        "/agency",
        "admin",
    )
    audit(db, user.id, "agency.job." + data.decision.lower(), job.id, note=data.note)
    db.commit()
    return agency_job_view(db, job)


@router.post("/admin/users/{user_id}/role")
def decide_user_role(user_id: str, data: s.UserRoleDecision, user=Depends(super_admin_user), db=Depends(get_db)):
    target = db.get(m.User, user_id)
    if not target:
        raise HTTPException(404, "User not found")
    if target.id == user.id and data.account_type != "agency":
        raise HTTPException(422, "Super Admin cannot demote their own account")
    if user_has_role(db, target.id, "admin") or user_has_role(db, target.id, "super_admin"):
        raise HTTPException(403, "Super Admin accounts cannot be changed through this endpoint")
    target.account_type, target.active = data.account_type, data.active
    if data.account_type == "agency" and target.agency_status == "NOT_APPLICABLE":
        target.agency_status = "PENDING"
        agency = m.Agency(owner_user_id=target.id, name=target.name, status="PENDING")
        db.add(agency)
        db.flush()
        db.add(m.AgencyMember(agency_id=agency.id, user_id=target.id, role="OWNER", active=True))
    if data.account_type == "candidate":
        target.agency_status = "NOT_APPLICABLE"
        for membership in db.scalars(select(m.AgencyMember).where(m.AgencyMember.user_id == target.id)).all():
            membership.active = False
            agency = db.get(m.Agency, membership.agency_id)
            if agency and agency.owner_user_id == target.id:
                agency.status = "SUSPENDED"
    audit(
        db,
        user.id,
        "admin.user.role_changed",
        target.id,
        account_type=data.account_type,
        active=data.active,
        note=data.note,
    )
    db.commit()
    return public(target)
