"""Completion APIs for the agency operating lifecycle.

The original agency router owns the legacy marketplace workflow.  This module
adds the missing business records around that workflow without broadening an
agency's access to company HR data.
"""

from datetime import timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, or_, select

from backend import models as m
from backend import schemas as s
from backend.agency_access import agency_job_has_active_contract, current_agency
from backend.agency_operations import (
    agency_invoice_for_placement,
    agency_metrics,
    apply_invoice_action,
    recruiter_has_assignment,
)
from backend.agency_operations import (
    reconcile_replacement_periods as reconcile_expired_replacement_periods,
)
from backend.db import get_db
from backend.lifecycle_relationships import record_agency_assignment_relationships
from backend.security import agency_user, audit, public
from backend.services import notify

router = APIRouter(prefix="/api", tags=["Agency portal"])

DEFAULT_CONSENT_TYPES = [
    "CONTACT_CANDIDATE",
    "STORE_PROFILE",
    "REPRESENT_CANDIDATE",
    "SHARE_PROFILE",
    "SHARE_RESUME",
    "SHARE_CONTACT_DETAILS",
    "SCHEDULE_INTERVIEWS",
]


def _agency(db, user, *, approved=True, roles=None):
    agency, membership = current_agency(db, user, require_approved=approved)
    if roles and membership.role not in roles:
        raise HTTPException(403, "Your agency role cannot perform this action")
    return agency, membership


def _visible_jobs(db, agency_id):
    shared_ids = select(m.AgencyJobShare.job_id).where(
        m.AgencyJobShare.agency_id == agency_id,
        m.AgencyJobShare.status == "ACTIVE",
    )
    return db.scalars(
        select(m.Job)
        .where(or_(m.Job.agency_id == agency_id, m.Job.id.in_(shared_ids)))
        .order_by(m.Job.updated_at.desc())
    ).all()


def _active_consent(db, application_id, agency_id):
    return db.scalar(
        select(m.CandidateShareConsent).where(
            m.CandidateShareConsent.application_id == application_id,
            m.CandidateShareConsent.agency_id == agency_id,
            m.CandidateShareConsent.target_type == "AGENCY",
            m.CandidateShareConsent.status == "GRANTED",
            (m.CandidateShareConsent.expires_at.is_(None) | (m.CandidateShareConsent.expires_at > m.utcnow())),
        )
    )


def agency_can_access_application(db, application, agency_id):
    job = db.get(m.Job, application.job_id)
    if not job or not agency_job_has_active_contract(db, job, agency_id):
        return False
    if job.agency_id == agency_id:
        return True
    return bool(application.source_type == "AGENCY" and _active_consent(db, application.id, agency_id))


def _contract_payload(row):
    return {
        **public(row),
        "fee_type": row.fee_type,
        "fee_percentage": row.fee_percentage,
        "fixed_placement_fee": row.fixed_placement_fee,
        "replacement_period_days": row.replacement_period_days,
        "payment_terms": row.payment_terms,
        "candidate_ownership_days": row.candidate_ownership_days,
        "submission_limit": row.submission_limit,
        "covered_industries": row.covered_industries or [],
        "covered_locations": row.covered_locations or [],
        "covered_job_types": row.covered_job_types or [],
        "approval_history": row.approval_history or [],
    }


def _candidate_payload(candidate, *, contact_allowed=False):
    if not candidate:
        return None
    return {
        "id": candidate.id,
        "name": candidate.name,
        "email": candidate.email if contact_allowed else None,
        "contact_redacted": not contact_allowed,
    }


def _submission_payload(db, row):
    candidate = db.get(m.User, row.candidate_user_id)
    job = db.get(m.Job, row.job_id)
    placement = db.scalar(select(m.AgencyPlacement).where(m.AgencyPlacement.submission_id == row.id))
    consent = _active_consent(db, row.application_id, row.agency_id)
    consent_types = set((consent.consent_types or []) if consent else [])
    contact_allowed = bool(consent and consent_types.intersection({"CONTACT_CANDIDATE", "SHARE_CONTACT_DETAILS"}))
    return {
        **public(row),
        "candidate": _candidate_payload(candidate, contact_allowed=contact_allowed),
        "job": {"id": job.id, "title": job.title, "company": job.company} if job else None,
        "placement": public(placement) if placement else None,
    }


@router.get("/agency/dashboard")
def agency_dashboard(user=Depends(agency_user), db=Depends(get_db)):
    agency, _ = _agency(db, user, approved=False)
    jobs = _visible_jobs(db, agency.id)
    applications = db.scalars(
        select(m.Application)
        .join(m.Job, m.Job.id == m.Application.job_id)
        .where(or_(m.Job.agency_id == agency.id, m.Job.id.in_([job.id for job in jobs] or ["__none__"])))
    ).all()
    applications = [row for row in applications if agency_can_access_application(db, row, agency.id)]
    application_ids = [row.id for row in applications]
    submissions = db.scalars(
        select(m.AgencyCandidateSubmission).where(m.AgencyCandidateSubmission.agency_id == agency.id)
    ).all()
    placements = db.scalars(select(m.AgencyPlacement).where(m.AgencyPlacement.agency_id == agency.id)).all()
    status_counts = {}
    for job in jobs:
        status_counts[job.lifecycle_status] = status_counts.get(job.lifecycle_status, 0) + 1
    submitted = len(submissions)
    hired = sum(1 for item in submissions if item.status in {"HIRED", "HANDOVER_PENDING", "HANDOVER_COMPLETE"})
    return {
        "agency_id": agency.id,
        "verification_status": agency.status,
        "jobs": status_counts,
        "active_contracts": db.scalar(
            select(func.count(m.ClientContract.id)).where(
                m.ClientContract.agency_id == agency.id,
                m.ClientContract.status == "ACTIVE",
                (m.ClientContract.end_date.is_(None) | (m.ClientContract.end_date > m.utcnow())),
            )
        )
        or 0,
        "candidates_sourced": db.scalar(
            select(func.count(m.AgencyCandidate.id)).where(m.AgencyCandidate.agency_id == agency.id)
        )
        or 0,
        "consent_rate": round(
            100
            * sum(
                1
                for row in db.scalars(select(m.AgencyCandidate).where(m.AgencyCandidate.agency_id == agency.id)).all()
                if row.consent_status == "GRANTED"
            )
            / max(
                1,
                db.scalar(select(func.count(m.AgencyCandidate.id)).where(m.AgencyCandidate.agency_id == agency.id))
                or 0,
            ),
            1,
        ),
        "submissions": submitted,
        "applications_awaiting_review": sum(1 for row in applications if row.status in {"SUBMITTED", "SHORTLISTED"}),
        "interviews_upcoming": db.scalar(
            select(func.count(m.InterviewSession.id)).where(
                m.InterviewSession.application_id.in_(application_ids or ["__none__"]),
                m.InterviewSession.scheduled_for > m.utcnow(),
                m.InterviewSession.status == "SCHEDULED",
            )
        )
        or 0,
        "reports_awaiting_review": db.scalar(
            select(func.count(m.InterviewSession.id)).where(
                m.InterviewSession.application_id.in_(application_ids or ["__none__"]),
                m.InterviewSession.status == "AWAITING_REVIEW",
            )
        )
        or 0,
        "placements": len(placements),
        "eligible_fees": sum(
            item.fee_amount or 0 for item in placements if item.fee_status in {"ELIGIBLE", "CALCULATED"}
        ),
        "conversion_rates": {"hired_from_submitted": round(100 * hired / max(1, submitted), 1)},
        "average_time_to_hire_days": None,
    }


@router.get("/agency/verification")
def agency_verification(user=Depends(agency_user), db=Depends(get_db)):
    agency, _ = _agency(db, user, approved=False)
    return {
        "agency_id": agency.id,
        "status": agency.status,
        "verification_info": agency.verification_info or {},
        "required_fields": [
            "legal_name",
            "registration_number",
            "registered_address",
            "contact_email",
            "contact_phone",
            "compliance_documents",
        ],
    }


@router.put("/agency/verification")
def update_agency_verification(data: s.AgencyVerificationInput, user=Depends(agency_user), db=Depends(get_db)):
    agency, _ = _agency(db, user, approved=False, roles={"OWNER", "MANAGER"})
    agency.verification_info = data.model_dump(mode="json")
    if agency.status in {"PENDING", "REJECTED", "DOCUMENTS_PENDING"}:
        agency.status = "DOCUMENTS_PENDING"
    audit(db, user.id, "agency.verification.updated", agency.id)
    db.commit()
    return agency_verification(user, db)


@router.post("/agency/verification/submit")
def submit_agency_verification(user=Depends(agency_user), db=Depends(get_db)):
    agency, _ = _agency(db, user, approved=False, roles={"OWNER", "MANAGER"})
    info = agency.verification_info or {}
    required = ["legal_name", "registration_number", "registered_address", "contact_email", "contact_phone"]
    missing = [field for field in required if not info.get(field)]
    if not info.get("compliance_documents"):
        missing.append("compliance_documents")
    if missing:
        raise HTTPException(422, "Complete the agency verification profile before submitting: " + ", ".join(missing))
    agency.status = "UNDER_REVIEW"
    audit(db, user.id, "agency.verification.submitted", agency.id, fields=required)
    db.commit()
    return agency_verification(user, db)


@router.get("/agency/client-contracts")
def agency_client_contracts(user=Depends(agency_user), db=Depends(get_db)):
    agency, _ = _agency(db, user, approved=False)
    rows = db.scalars(
        select(m.ClientContract)
        .where(m.ClientContract.agency_id == agency.id)
        .order_by(m.ClientContract.created_at.desc())
    ).all()
    for row in rows:
        if row.status == "ACTIVE" and row.end_date and row.end_date <= m.utcnow():
            row.status = "EXPIRED"
    db.commit()
    return {"items": [_contract_payload(row) for row in rows]}


@router.put("/agency/members/{member_id}")
def update_agency_member(
    member_id: str, data: s.AgencyMemberUpdateInput, user=Depends(agency_user), db=Depends(get_db)
):
    agency, _ = _agency(db, user, approved=False, roles={"OWNER", "MANAGER"})
    member = db.scalar(
        select(m.AgencyMember).where(m.AgencyMember.id == member_id, m.AgencyMember.agency_id == agency.id)
    )
    if not member:
        raise HTTPException(404, "Agency member not found")
    if member.user_id == agency.owner_user_id and (not data.active or data.role != "OWNER"):
        raise HTTPException(409, "The agency owner must remain an active owner")
    member.role = data.role
    member.active = data.active
    member.scope_type = data.scope_type
    member.scope_ids = data.scope_ids
    audit(db, user.id, "agency.member.updated", member.id, role=data.role, active=data.active)
    db.commit()
    return {**public(member), "user": public(db.get(m.User, member.user_id))}


@router.get("/agency/assignments")
def agency_assignments(user=Depends(agency_user), db=Depends(get_db)):
    agency, membership = _agency(db, user, roles={"OWNER", "MANAGER", "RECRUITER", "SOURCER"})
    query = select(m.AgencyAssignment).where(m.AgencyAssignment.agency_id == agency.id)
    if membership.role not in {"OWNER", "MANAGER"}:
        query = query.where(m.AgencyAssignment.recruiter_user_id == user.id)
    rows = db.scalars(query.order_by(m.AgencyAssignment.updated_at.desc())).all()
    return {
        "items": [
            {
                **public(row),
                "recruiter": public(db.get(m.User, row.recruiter_user_id)),
                "job": public(db.get(m.Job, row.job_id)) if row.job_id else None,
            }
            for row in rows
        ]
    }


@router.post("/agency/assignments", status_code=201)
def create_agency_assignment(data: s.AgencyAssignmentInput, user=Depends(agency_user), db=Depends(get_db)):
    agency, _ = _agency(db, user, roles={"OWNER", "MANAGER"})
    recruiter = db.scalar(
        select(m.AgencyMember).where(
            m.AgencyMember.agency_id == agency.id,
            m.AgencyMember.user_id == data.recruiter_user_id,
            m.AgencyMember.active.is_(True),
        )
    )
    if not recruiter or recruiter.role not in {"OWNER", "RECRUITER", "SOURCER", "MANAGER"}:
        raise HTTPException(422, "The assigned recruiter must be an active recruiting member")
    job = db.get(m.Job, data.job_id) if data.job_id else None
    if data.scope_type == "JOB":
        if not job or not agency_job_has_active_contract(db, job, agency.id):
            raise HTTPException(422, "A job assignment requires an active contract and job share")
    if data.client_organization_id and job and job.organization_id != data.client_organization_id:
        raise HTTPException(422, "The job does not belong to the selected client")
    if data.candidate_user_id:
        sourced = db.scalar(
            select(m.AgencyCandidate).where(
                m.AgencyCandidate.agency_id == agency.id,
                m.AgencyCandidate.candidate_user_id == data.candidate_user_id,
            )
        )
        if not sourced:
            raise HTTPException(422, "The candidate must be in the agency sourcing workspace")
    duplicate = db.scalar(
        select(m.AgencyAssignment).where(
            m.AgencyAssignment.agency_id == agency.id,
            m.AgencyAssignment.recruiter_user_id == data.recruiter_user_id,
            m.AgencyAssignment.job_id == data.job_id,
            m.AgencyAssignment.candidate_user_id == data.candidate_user_id,
        )
    )
    if duplicate and duplicate.status not in {"REVOKED", "REJECTED"}:
        raise HTTPException(409, "This recruiter assignment already exists")
    assignment = duplicate or m.AgencyAssignment(
        agency_id=agency.id,
        recruiter_user_id=data.recruiter_user_id,
        client_organization_id=data.client_organization_id or (job.organization_id if job else None),
        job_id=data.job_id,
        candidate_user_id=data.candidate_user_id,
        scope_type=data.scope_type,
        scope_ids=data.scope_ids,
        assigned_by_user_id=user.id,
    )
    assignment.status = "PENDING"
    assignment.note = data.note
    assignment.revoked_at = None
    db.add(assignment)
    audit(db, user.id, "agency.assignment.created", assignment.id, recruiter_user_id=data.recruiter_user_id)
    db.commit()
    db.refresh(assignment)
    return public(assignment)


@router.post("/agency/assignments/{assignment_id}/decision")
def decide_agency_assignment(
    assignment_id: str,
    data: s.AgencyAssignmentDecisionInput,
    user=Depends(agency_user),
    db=Depends(get_db),
):
    agency, _ = _agency(db, user, roles={"OWNER", "MANAGER"})
    assignment = db.scalar(
        select(m.AgencyAssignment).where(
            m.AgencyAssignment.id == assignment_id,
            m.AgencyAssignment.agency_id == agency.id,
        )
    )
    if not assignment:
        raise HTTPException(404, "Assignment not found")
    expected_status = "APPROVED" if data.decision == "REVOKE" else "PENDING"
    if assignment.status != expected_status:
        raise HTTPException(409, f"Only {expected_status.lower()} assignments support this decision")
    if data.decision == "APPROVE":
        assignment.status = "APPROVED"
        assignment.approved_by_user_id = user.id
        assignment.approved_at = m.utcnow()
    elif data.decision == "REJECT":
        assignment.status = "REJECTED"
    else:
        assignment.status = "REVOKED"
        assignment.revoked_at = m.utcnow()
    assignment.note = data.note
    db.flush()
    if assignment.status == "APPROVED":
        record_agency_assignment_relationships(db, assignment, user)
    audit(db, user.id, "agency.assignment.decided", assignment.id, decision=data.decision)
    db.commit()
    return public(assignment)


@router.get("/agency/candidates")
def agency_candidates(user=Depends(agency_user), db=Depends(get_db)):
    agency, _ = _agency(db, user)
    rows = db.scalars(
        select(m.AgencyCandidate)
        .where(m.AgencyCandidate.agency_id == agency.id)
        .order_by(m.AgencyCandidate.updated_at.desc())
    ).all()
    return {
        "items": [
            {
                **public(row),
                "candidate": _candidate_payload(db.get(m.User, row.candidate_user_id)),
                "recruiter": public(db.get(m.User, row.recruiter_user_id)) if row.recruiter_user_id else None,
            }
            for row in rows
        ]
    }


@router.post("/agency/candidates", status_code=201)
def add_agency_candidate(data: s.AgencyCandidateInput, user=Depends(agency_user), db=Depends(get_db)):
    agency, membership = _agency(db, user, roles={"OWNER", "MANAGER", "RECRUITER", "SOURCER"})
    candidate = db.get(m.User, data.candidate_user_id)
    if not candidate or candidate.account_type != "candidate" or not candidate.active:
        raise HTTPException(404, "Candidate not found")
    if db.scalar(
        select(m.AgencyCandidate).where(
            m.AgencyCandidate.agency_id == agency.id,
            m.AgencyCandidate.candidate_user_id == candidate.id,
        )
    ):
        raise HTTPException(409, "This candidate is already in the agency sourcing workspace")
    recruiter_id = data.recruiter_user_id or user.id
    recruiter = db.scalar(
        select(m.AgencyMember).where(
            m.AgencyMember.agency_id == agency.id,
            m.AgencyMember.user_id == recruiter_id,
            m.AgencyMember.active.is_(True),
        )
    )
    if not recruiter:
        raise HTTPException(422, "The recruiter owner must be an active agency member")
    row = m.AgencyCandidate(
        agency_id=agency.id,
        candidate_user_id=candidate.id,
        recruiter_user_id=recruiter_id,
        source_type=data.source_type,
        source_detail=data.source_detail,
        notes=data.notes,
    )
    db.add(row)
    audit(db, user.id, "agency.candidate.sourced", row.id, candidate_user_id=candidate.id)
    db.commit()
    db.refresh(row)
    return {**public(row), "candidate": _candidate_payload(candidate)}


@router.put("/agency/candidates/{candidate_id}")
def update_agency_candidate(
    candidate_id: str, data: s.AgencyCandidateUpdateInput, user=Depends(agency_user), db=Depends(get_db)
):
    agency, _ = _agency(db, user, roles={"OWNER", "MANAGER", "RECRUITER", "SOURCER"})
    row = db.scalar(
        select(m.AgencyCandidate).where(m.AgencyCandidate.id == candidate_id, m.AgencyCandidate.agency_id == agency.id)
    )
    if not row:
        raise HTTPException(404, "Sourced candidate not found")
    values = data.model_dump(exclude_unset=True)
    if values.get("recruiter_user_id"):
        if not db.scalar(
            select(m.AgencyMember).where(
                m.AgencyMember.agency_id == agency.id,
                m.AgencyMember.user_id == values["recruiter_user_id"],
                m.AgencyMember.active.is_(True),
            )
        ):
            raise HTTPException(422, "The recruiter owner must be an active agency member")
    for key, value in values.items():
        setattr(row, key, value)
    if values.get("stage") == "CONTACTED" and not row.contacted_at:
        row.contacted_at = m.utcnow()
    db.add(row)
    audit(db, user.id, "agency.candidate.updated", row.id, fields=list(values))
    db.commit()
    return {**public(row), "candidate": _candidate_payload(db.get(m.User, row.candidate_user_id))}


@router.get("/agency/consent-requests")
def agency_consent_requests(user=Depends(agency_user), db=Depends(get_db)):
    agency, _ = _agency(db, user)
    rows = db.scalars(
        select(m.AgencyConsentRequest)
        .where(m.AgencyConsentRequest.agency_id == agency.id)
        .order_by(m.AgencyConsentRequest.created_at.desc())
    ).all()
    return {
        "items": [
            {
                **public(row),
                "candidate": _candidate_payload(db.get(m.User, row.candidate_user_id)),
                "job": public(db.get(m.Job, row.job_id)),
                "agency": agency.name,
            }
            for row in rows
        ]
    }


@router.post("/agency/candidates/{candidate_id}/consent-requests", status_code=201)
def request_candidate_consent(
    candidate_id: str,
    data: s.AgencyConsentRequestInput,
    user=Depends(agency_user),
    db=Depends(get_db),
):
    agency, membership = _agency(db, user, roles={"OWNER", "MANAGER", "RECRUITER"})
    sourced = db.scalar(
        select(m.AgencyCandidate).where(
            m.AgencyCandidate.id == candidate_id,
            m.AgencyCandidate.agency_id == agency.id,
        )
    )
    job = db.get(m.Job, data.job_id)
    candidate = db.get(m.User, sourced.candidate_user_id) if sourced else None
    role = db.scalar(
        select(m.Role).where(
            m.Role.id == data.role_id, m.Role.user_id == (candidate.id if candidate else ""), m.Role.enabled.is_(True)
        )
    )
    if not sourced or not candidate or not role or not job or job.posting_type != "COMPANY" or not job.organization_id:
        raise HTTPException(404, "Candidate, role, or job not found")
    if not agency_job_has_active_contract(db, job, agency.id):
        raise HTTPException(403, "An active contract and job assignment are required")
    if membership.role == "RECRUITER" and not recruiter_has_assignment(
        db,
        agency.id,
        user.id,
        job_id=job.id,
        candidate_user_id=candidate.id,
        client_organization_id=job.organization_id,
    ):
        raise HTTPException(403, "A manager-approved recruiter assignment is required for this candidate and job")
    pending = db.scalar(
        select(m.AgencyConsentRequest).where(
            m.AgencyConsentRequest.agency_id == agency.id,
            m.AgencyConsentRequest.candidate_user_id == candidate.id,
            m.AgencyConsentRequest.job_id == job.id,
            m.AgencyConsentRequest.status == "REQUESTED",
        )
    )
    if pending:
        raise HTTPException(409, "A consent request is already pending")
    request = m.AgencyConsentRequest(
        agency_id=agency.id,
        recruiter_user_id=user.id,
        candidate_user_id=candidate.id,
        company_organization_id=job.organization_id,
        job_id=job.id,
        role_id=role.id,
        resume_id=role.resume_id,
        requested_message=data.requested_message,
        consent_types=data.consent_types or DEFAULT_CONSENT_TYPES,
        scope=data.scope,
    )
    db.add(request)
    sourced.stage = "CONSENT_PENDING"
    sourced.consent_status = "REQUESTED"
    notify(
        db,
        candidate.id,
        "Agency consent requested",
        f"{agency.name} wants to represent you for {job.title} at {job.company}.",
        "/candidate/consent-requests",
        "consent",
    )
    audit(db, user.id, "agency.candidate.consent_requested", request.id, candidate_user_id=candidate.id, job_id=job.id)
    db.commit()
    db.refresh(request)
    return {**public(request), "candidate": _candidate_payload(candidate), "job": public(job)}


@router.get("/agency/submissions")
def agency_submissions(user=Depends(agency_user), db=Depends(get_db)):
    agency, _ = _agency(db, user)
    rows = db.scalars(
        select(m.AgencyCandidateSubmission)
        .where(m.AgencyCandidateSubmission.agency_id == agency.id)
        .order_by(m.AgencyCandidateSubmission.submitted_at.desc(), m.AgencyCandidateSubmission.created_at.desc())
    ).all()
    return {"items": [_submission_payload(db, row) for row in rows]}


@router.get("/agency/placements")
def agency_placements(user=Depends(agency_user), db=Depends(get_db)):
    agency, _ = _agency(db, user)
    rows = db.scalars(
        select(m.AgencyPlacement)
        .where(m.AgencyPlacement.agency_id == agency.id)
        .order_by(m.AgencyPlacement.updated_at.desc())
    ).all()
    return {
        "items": [
            {
                **public(row),
                "submission": _submission_payload(db, db.get(m.AgencyCandidateSubmission, row.submission_id)),
            }
            for row in rows
        ]
    }


@router.get("/agency/metrics")
def agency_metrics_report(days: int = 30, user=Depends(agency_user), db=Depends(get_db)):
    if days < 1 or days > 365:
        raise HTTPException(422, "days must be between 1 and 365")
    agency, _ = _agency(db, user, roles={"OWNER", "MANAGER", "FINANCE"})
    return agency_metrics(db, agency.id, days)


@router.get("/agency/scorecards")
def agency_scorecards(user=Depends(agency_user), db=Depends(get_db)):
    agency, _ = _agency(db, user, roles={"OWNER", "MANAGER", "RECRUITER"})
    rows = db.scalars(
        select(m.AgencyScorecard)
        .where(m.AgencyScorecard.agency_id == agency.id)
        .order_by(m.AgencyScorecard.created_at.desc())
    ).all()
    return {
        "items": [
            {
                "id": row.id,
                "submission_id": row.submission_id,
                "score": row.score,
                "reviewer_role": row.reviewer_role,
                "created_at": row.created_at,
                "feedback_available": False,
            }
            for row in rows
        ]
    }


@router.get("/agency/invoices")
def agency_invoices(user=Depends(agency_user), db=Depends(get_db)):
    agency, _ = _agency(db, user, roles={"OWNER", "MANAGER", "FINANCE"})
    rows = db.scalars(
        select(m.AgencyInvoice)
        .where(m.AgencyInvoice.agency_id == agency.id)
        .order_by(m.AgencyInvoice.issue_date.desc())
    ).all()
    return {"items": [public(row) for row in rows]}


@router.post("/agency/placements/{placement_id}/invoice", status_code=201)
def create_agency_invoice(
    placement_id: str,
    data: s.AgencyInvoiceInput,
    user=Depends(agency_user),
    db=Depends(get_db),
):
    agency, _ = _agency(db, user, roles={"OWNER", "MANAGER", "FINANCE"})
    placement = db.scalar(
        select(m.AgencyPlacement).where(
            m.AgencyPlacement.id == placement_id,
            m.AgencyPlacement.agency_id == agency.id,
        )
    )
    if not placement:
        raise HTTPException(404, "Placement not found")
    due_date = data.due_date.astimezone(timezone.utc).replace(tzinfo=None) if data.due_date else None
    try:
        invoice = agency_invoice_for_placement(
            db,
            placement,
            user.id,
            tax_rate=data.tax_rate,
            due_date=due_date,
            notes=data.notes,
        )
    except ValueError as error:
        raise HTTPException(409, str(error)) from error
    audit(db, user.id, "agency.invoice.created", invoice.id, placement_id=placement.id)
    db.commit()
    db.refresh(invoice)
    return public(invoice)


@router.post("/agency/invoices/{invoice_id}/action")
def agency_invoice_action(
    invoice_id: str,
    data: s.AgencyInvoiceDecisionInput,
    user=Depends(agency_user),
    db=Depends(get_db),
):
    agency, _ = _agency(db, user, roles={"OWNER", "MANAGER", "FINANCE"})
    invoice = db.scalar(
        select(m.AgencyInvoice).where(m.AgencyInvoice.id == invoice_id, m.AgencyInvoice.agency_id == agency.id)
    )
    if not invoice:
        raise HTTPException(404, "Invoice not found")
    if data.action in {"MARK_PAID", "VOID", "REFUND"}:
        raise HTTPException(403, "Company finance must record payment, void and refund decisions")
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
    placement = db.get(m.AgencyPlacement, invoice.placement_id)
    if placement:
        placement.invoice_status = invoice.status
    db.commit()
    return public(invoice)


@router.post("/agency/placements/reconcile-replacements")
def reconcile_replacement_periods(user=Depends(agency_user), db=Depends(get_db)):
    """Advance expired replacement periods into a fee-reviewable local state."""
    agency, _ = _agency(db, user, roles={"OWNER", "MANAGER", "FINANCE"})
    rows = reconcile_expired_replacement_periods(db, agency_id=agency.id, actor_user_id=user.id)
    for placement in rows:
        audit(db, user.id, "agency.placement.replacement_period_expired", placement.id)
    db.commit()
    return {"reconciled": len(rows), "local_only": True}


@router.post("/agency/placements/{placement_id}/update")
def update_agency_placement(
    placement_id: str,
    data: s.AgencyPlacementUpdateInput,
    user=Depends(agency_user),
    db=Depends(get_db),
):
    agency, membership = _agency(db, user, roles={"OWNER", "MANAGER", "RECRUITER", "FINANCE"})
    if data.action in {"MARK_INVOICE_READY", "CREDIT", "CLOSE_REPLACEMENT"} and membership.role == "RECRUITER":
        raise HTTPException(403, "Agency finance or management must approve financial placement actions")
    placement = db.scalar(
        select(m.AgencyPlacement).where(m.AgencyPlacement.id == placement_id, m.AgencyPlacement.agency_id == agency.id)
    )
    if not placement:
        raise HTTPException(404, "Placement not found")
    now = m.utcnow()
    if placement.status in {"PLACEMENT_CLOSED", "CREDITED"} and data.action != "DISPUTE":
        raise HTTPException(409, "This placement is already closed or credited")
    if data.action == "MARK_HANDOVER_READY":
        placement.status = "HANDOVER_READY"
        placement.handover_checklist = {**(placement.handover_checklist or {}), "agency_ready": True}
    elif data.action == "CONFIRM_HANDOVER":
        if not (placement.handover_checklist or {}).get("agency_ready"):
            raise HTTPException(409, "Mark the agency handover ready before confirming it")
        placement.status = "HANDOVER_COMPLETE"
        placement.handover_checklist = {**(placement.handover_checklist or {}), "agency_confirmed": True}
        submission = db.get(m.AgencyCandidateSubmission, placement.submission_id)
        if submission:
            submission.handover_state = "HANDOVER_COMPLETE"
    elif data.action == "CLOSE_REPLACEMENT":
        if not placement.replacement_period_end:
            raise HTTPException(409, "The company must confirm a replacement period before it can close")
        if placement.replacement_period_end > now:
            raise HTTPException(409, "The replacement period is still active")
        placement.status = "PLACEMENT_CLOSED"
        # Ending replacement obligations does not cancel an earned fee or
        # prevent finance from preparing an invoice afterwards.
    elif data.action == "MARK_INVOICE_READY":
        if placement.fee_status not in {"ELIGIBLE", "CALCULATED"} or placement.fee_amount is None:
            raise HTTPException(409, "A calculated placement fee is required before invoicing")
        try:
            invoice = agency_invoice_for_placement(db, placement, user.id)
        except ValueError as error:
            raise HTTPException(409, str(error)) from error
        if invoice.status not in {"DRAFT", "READY"}:
            raise HTTPException(409, "An issued invoice cannot be reset to ready")
        invoice.status = "READY"
        placement.invoice_status = "READY"
        placement.status = "INVOICE_READY"
    elif data.action == "CREDIT":
        if placement.fee_amount is None:
            raise HTTPException(409, "A calculated placement fee is required before crediting")
        placement.status = "CREDITED"
        placement.fee_status = "CREDITED"
        placement.credit_amount = placement.fee_amount
    else:
        placement.status = "DISPUTED"
        placement.dispute_status = "OPEN"
        placement.dispute_note = data.note
    audit(db, user.id, "agency.placement.updated", placement.id, placement_action=data.action, note=data.note)
    db.commit()
    return public(placement)
