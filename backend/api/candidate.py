"""Candidate-facing lifecycle, onboarding, privacy, and sharing APIs."""

import base64
import binascii
from datetime import timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select

from backend import models as m
from backend import schemas as s
from backend.candidate_lifecycle import (
    canonical_application_status,
    onboarding_progress,
    profile_completeness,
    record_candidate_status,
)
from backend.config import settings
from backend.db import get_db
from backend.rbac import user_has_role
from backend.security import audit, current_user, owned, public
from backend.services import create_application, notify
from backend.storage import put

router = APIRouter(prefix="/api/candidate", tags=["Candidate lifecycle"])


def candidate_account(user: m.User = Depends(current_user), db=Depends(get_db)) -> m.User:
    # An accepted offer promotes the same account to employee while retaining
    # the historical candidate role. The employee portal must become the
    # active workspace after that transition.
    if user_has_role(db, user.id, "employee"):
        raise HTTPException(403, "Candidate workspace is unavailable after joining")
    if user.account_type != "candidate" and not user_has_role(db, user.id, "candidate"):
        raise HTTPException(403, "Candidate workspace access required")
    return user


def candidate_application(db, application_id: str, user: m.User) -> m.Application:
    row = db.scalar(select(m.Application).where(m.Application.id == application_id, m.Application.user_id == user.id))
    if not row:
        raise HTTPException(404, "Application not found")
    return row


def case_for_user(db, case_id: str, user: m.User) -> m.OnboardingCase:
    row = db.scalar(
        select(m.OnboardingCase).where(
            m.OnboardingCase.id == case_id,
            m.OnboardingCase.candidate_user_id == user.id,
        )
    )
    if not row:
        raise HTTPException(404, "Onboarding case not found")
    return row


@router.get("/lifecycle")
def lifecycle(user=Depends(candidate_account), db=Depends(get_db)):
    profile = db.scalar(select(m.Profile).where(m.Profile.user_id == user.id))
    events = db.scalars(
        select(m.CandidateLifecycleEvent)
        .where(m.CandidateLifecycleEvent.user_id == user.id)
        .order_by(m.CandidateLifecycleEvent.created_at.desc())
        .limit(100)
    ).all()
    employees = db.scalars(
        select(m.Employee).where(m.Employee.user_id == user.id).order_by(m.Employee.created_at.desc())
    ).all()
    return {
        "user_id": user.id,
        "account_type": user.account_type,
        "candidate_status": user.candidate_status,
        "employee_status": user.employee_status,
        "roles": [role.name for role in db.scalars(
            select(m.SystemRole)
            .join(m.UserRole, m.UserRole.role_id == m.SystemRole.id)
            .where(m.UserRole.user_id == user.id)
        ).all()],
        "profile_completeness": profile_completeness(profile.data if profile else {}),
        "employees": [
            {
                "id": row.id,
                "organization_id": row.organization_id,
                "status": row.status,
                "employee_number": row.employee_number,
                "joined_at": row.joined_at.isoformat() if row.joined_at else None,
            }
            for row in employees
        ],
        "events": [
            {
                "id": row.id,
                "status": row.status,
                "note": row.note,
                "created_at": row.created_at.isoformat(),
                "application_id": row.application_id,
                "offer_id": row.offer_id,
            }
            for row in events
        ],
    }


@router.get("/profile/completeness")
def candidate_profile_completeness(user=Depends(candidate_account), db=Depends(get_db)):
    profile = db.scalar(select(m.Profile).where(m.Profile.user_id == user.id))
    return profile_completeness(profile.data if profile else {})


@router.put("/privacy")
def update_privacy(data: s.CandidatePrivacyInput, user=Depends(candidate_account), db=Depends(get_db)):
    profile = db.scalar(select(m.Profile).where(m.Profile.user_id == user.id))
    if not profile:
        profile = m.Profile(user_id=user.id, data={})
        db.add(profile)
    values = dict(profile.data or {})
    values["privacy"] = data.model_dump()
    profile.data = values
    audit(db, user.id, "candidate.privacy.updated", profile.id, fields=list(values["privacy"].keys()))
    db.commit()
    return values["privacy"]


@router.get("/privacy")
def get_privacy(user=Depends(candidate_account), db=Depends(get_db)):
    profile = db.scalar(select(m.Profile).where(m.Profile.user_id == user.id))
    stored = (profile.data if profile else {}).get("privacy", {}) if profile else {}
    return {**s.CandidatePrivacyInput().model_dump(), **stored}


@router.get("/applications")
def candidate_applications(user=Depends(candidate_account), db=Depends(get_db)):
    rows = db.execute(
        select(m.Application, m.Job, m.Offer)
        .join(m.Job, m.Job.id == m.Application.job_id)
        .outerjoin(m.Offer, m.Offer.application_id == m.Application.id)
        .where(m.Application.user_id == user.id)
        .order_by(m.Application.updated_at.desc())
    ).all()
    items = []
    for application, job, offer in rows:
        events = db.scalars(
            select(m.ApplicationEvent)
            .where(m.ApplicationEvent.application_id == application.id)
            .order_by(m.ApplicationEvent.created_at)
        ).all()
        items.append(
            {
                "id": application.id,
                "status": application.status,
                "canonical_status": canonical_application_status(application.status),
                "source_type": application.source_type,
                "submitted_by": application.submitted_by,
                "current_owner": application.current_owner,
                "candidate_consent": application.candidate_consent,
                "applied_at": application.applied_at.isoformat() if application.applied_at else None,
                "job": {"id": job.id, "title": job.title, "company": job.company, "location": job.location},
                "offer": {"id": offer.id, "title": offer.title, "status": offer.status} if offer else None,
                "timeline": [
                    {
                        "status": event.status,
                        "canonical_status": canonical_application_status(event.status),
                        "note": event.note,
                        "created_at": event.created_at.isoformat(),
                    }
                    for event in events
                ],
            }
        )
    return {"items": items}


@router.get("/sharing")
def sharing_history(user=Depends(candidate_account), db=Depends(get_db)):
    rows = db.execute(
        select(m.CandidateShareConsent, m.Job, m.Organization, m.Agency, m.User)
        .join(m.Job, m.Job.id == m.CandidateShareConsent.job_id)
        .outerjoin(m.Organization, m.Organization.id == m.CandidateShareConsent.organization_id)
        .outerjoin(m.Agency, m.Agency.id == m.CandidateShareConsent.agency_id)
        .outerjoin(m.User, m.User.id == m.CandidateShareConsent.recruiter_user_id)
        .where(m.CandidateShareConsent.candidate_user_id == user.id)
        .order_by(m.CandidateShareConsent.created_at.desc())
    ).all()
    return {
        "items": [
            {
                "id": consent.id,
                "application_id": consent.application_id,
                "target_type": consent.target_type,
                "target_id": consent.target_id,
                "company": organization.name if organization else None,
                "agency": agency.name if agency else None,
                "recruiter": recruiter.name if recruiter else None,
                "job": job.title,
                "resume_id": consent.resume_id,
                "scope": consent.scope,
                "status": consent.status,
                "granted_at": consent.granted_at.isoformat() if consent.granted_at else None,
                "revoked_at": consent.revoked_at.isoformat() if consent.revoked_at else None,
            }
            for consent, job, organization, agency, recruiter in rows
        ]
    }


@router.post("/sharing", status_code=201)
def grant_sharing_consent(data: s.CandidateShareConsentInput, user=Depends(candidate_account), db=Depends(get_db)):
    application = candidate_application(db, data.application_id, user)
    job = db.get(m.Job, application.job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    organization_id = data.target_id if data.target_type == "COMPANY" else None
    agency_id = data.target_id if data.target_type == "AGENCY" else None
    if data.target_type == "COMPANY" and job.organization_id != data.target_id:
        raise HTTPException(422, "Company is not the owner of this job")
    if data.target_type == "AGENCY" and job.agency_id != data.target_id:
        raise HTTPException(422, "Agency is not assigned to this job")
    resume = None
    if data.resume_id:
        resume = owned(db, m.Resume, data.resume_id, user.id)
        if resume.deleted_at or resume.archived:
            raise HTTPException(422, "Choose an active resume")
    row = db.scalar(
        select(m.CandidateShareConsent).where(
            m.CandidateShareConsent.candidate_user_id == user.id,
            m.CandidateShareConsent.application_id == application.id,
            m.CandidateShareConsent.target_type == data.target_type,
            m.CandidateShareConsent.target_id == data.target_id,
        )
    )
    if row:
        row.status = "GRANTED"
        row.revoked_at = None
        row.revoked_by = None
        row.granted_at = m.utcnow()
        row.scope = data.scope
        row.resume_id = resume.id if resume else row.resume_id
        row.recruiter_user_id = data.recruiter_user_id
    else:
        row = m.CandidateShareConsent(
            candidate_user_id=user.id,
            application_id=application.id,
            job_id=job.id,
            target_type=data.target_type,
            target_id=data.target_id,
            organization_id=organization_id,
            agency_id=agency_id,
            recruiter_user_id=data.recruiter_user_id,
            resume_id=resume.id if resume else None,
            status="GRANTED",
            scope=data.scope,
            granted_at=m.utcnow(),
        )
        db.add(row)
    application.candidate_consent = "GRANTED"
    if data.target_type == "AGENCY":
        application.source_type = "AGENCY"
        application.submitted_by = "candidate"
    application.current_owner = "candidate"
    row.consent_types = data.consent_types
    row.consent_method = data.consent_method
    row.expires_at = data.expires_at.astimezone(timezone.utc).replace(tzinfo=None) if data.expires_at else None
    audit(db, user.id, "candidate.share_consent.granted", row.id, application_id=application.id, target_type=data.target_type)
    db.commit()
    db.refresh(row)
    return public(row)


@router.post("/sharing/{consent_id}/revoke")
def revoke_sharing_consent(consent_id: str, user=Depends(candidate_account), db=Depends(get_db)):
    row = db.scalar(
        select(m.CandidateShareConsent).where(
            m.CandidateShareConsent.id == consent_id,
            m.CandidateShareConsent.candidate_user_id == user.id,
        )
    )
    if not row:
        raise HTTPException(404, "Sharing consent not found")
    row.status = "REVOKED"
    row.revoked_at = m.utcnow()
    row.revoked_by = user.id
    application = db.get(m.Application, row.application_id)
    if application:
        active = db.scalar(
            select(m.CandidateShareConsent.id).where(
                m.CandidateShareConsent.application_id == application.id,
                m.CandidateShareConsent.status == "GRANTED",
                m.CandidateShareConsent.id != row.id,
            )
        )
        application.candidate_consent = "GRANTED" if active else "REVOKED"
        if not active:
            application.current_owner = "candidate"
    audit(db, user.id, "candidate.share_consent.revoked", row.id, application_id=row.application_id)
    db.commit()
    return {"id": row.id, "status": row.status, "revoked_at": row.revoked_at.isoformat()}


@router.get("/consent-requests")
def candidate_consent_requests(user=Depends(candidate_account), db=Depends(get_db)):
    rows = db.execute(
        select(m.AgencyConsentRequest, m.Agency, m.Job)
        .join(m.Agency, m.Agency.id == m.AgencyConsentRequest.agency_id)
        .join(m.Job, m.Job.id == m.AgencyConsentRequest.job_id)
        .where(m.AgencyConsentRequest.candidate_user_id == user.id)
        .order_by(m.AgencyConsentRequest.created_at.desc())
    ).all()
    return {
        "items": [
            {
                **public(request),
                "agency": {"id": agency.id, "name": agency.name},
                "recruiter": public(db.get(m.User, request.recruiter_user_id)),
                "job": {"id": job.id, "title": job.title, "company": job.company, "location": job.location},
            }
            for request, agency, job in rows
        ]
    }


@router.post("/consent-requests/{request_id}/decision")
def decide_candidate_consent_request(
    request_id: str,
    data: s.AgencyConsentDecisionInput,
    user=Depends(candidate_account),
    db=Depends(get_db),
):
    request = db.scalar(
        select(m.AgencyConsentRequest).where(
            m.AgencyConsentRequest.id == request_id,
            m.AgencyConsentRequest.candidate_user_id == user.id,
        )
    )
    if not request:
        raise HTTPException(404, "Consent request not found")
    if request.status != "REQUESTED":
        raise HTTPException(409, "This consent request has already been answered")
    now = m.utcnow()
    request.responded_at = now
    request.response_note = data.note
    if data.decision == "REJECT":
        request.status = "REJECTED"
        sourced = db.scalar(
            select(m.AgencyCandidate).where(
                m.AgencyCandidate.agency_id == request.agency_id,
                m.AgencyCandidate.candidate_user_id == user.id,
            )
        )
        if sourced:
            sourced.consent_status = "REJECTED"
        audit(db, user.id, "candidate.agency_consent.rejected", request.id, note=data.note)
        db.commit()
        return {"id": request.id, "status": request.status}

    job = db.get(m.Job, request.job_id)
    share = db.scalar(
        select(m.AgencyJobShare).where(
            m.AgencyJobShare.job_id == request.job_id,
            m.AgencyJobShare.agency_id == request.agency_id,
            m.AgencyJobShare.status == "ACTIVE",
        )
    )
    if not job or not share or (share.submission_deadline and share.submission_deadline <= now):
        raise HTTPException(409, "This agency assignment is no longer active")
    application = create_application(db, user.id, request.job_id, request.role_id, allow_agency_only=True)
    if application.applied_at and application.source_type == "DIRECT":
        raise HTTPException(409, "A direct application already exists for this job")
    application.source_type = "AGENCY"
    application.submitted_by = "candidate"
    application.current_owner = "candidate"
    application.candidate_consent = "GRANTED"
    consent = db.scalar(
        select(m.CandidateShareConsent).where(
            m.CandidateShareConsent.candidate_user_id == user.id,
            m.CandidateShareConsent.application_id == application.id,
            m.CandidateShareConsent.target_type == "AGENCY",
            m.CandidateShareConsent.target_id == request.agency_id,
        )
    )
    if not consent:
        consent = m.CandidateShareConsent(
            candidate_user_id=user.id,
            application_id=application.id,
            job_id=job.id,
            target_type="AGENCY",
            target_id=request.agency_id,
            organization_id=job.organization_id,
            agency_id=request.agency_id,
            recruiter_user_id=request.recruiter_user_id,
            resume_id=request.resume_id,
        )
    consent.status = "GRANTED"
    consent.scope = request.scope or {}
    consent.consent_types = request.consent_types or []
    consent.consent_method = "candidate_portal_request"
    consent.consent_version = "v1"
    consent.granted_at = now
    consent.revoked_at = None
    consent.revoked_by = None
    db.add(consent)
    db.flush()
    request.status = "GRANTED"
    request.consent_id = consent.id
    sourced = db.scalar(
        select(m.AgencyCandidate).where(
            m.AgencyCandidate.agency_id == request.agency_id,
            m.AgencyCandidate.candidate_user_id == user.id,
        )
    )
    if sourced:
        sourced.consent_status = "GRANTED"
        sourced.stage = "CONSENT_GRANTED"
    notify(
        db,
        request.recruiter_user_id,
        "Candidate consent granted",
        f"{user.name} authorized agency representation for {job.title}.",
        "/agency",
        "consent",
    )
    audit(db, user.id, "candidate.agency_consent.granted", request.id, consent_id=consent.id)
    db.commit()
    return {"id": request.id, "status": request.status, "consent_id": consent.id, "application_id": application.id}


@router.get("/onboarding")
def candidate_onboarding(user=Depends(candidate_account), db=Depends(get_db)):
    rows = db.scalars(
        select(m.OnboardingCase)
        .where(m.OnboardingCase.candidate_user_id == user.id)
        .order_by(m.OnboardingCase.created_at.desc())
    ).all()
    return {
        "items": [
            {
                "id": row.id,
                "status": row.status,
                "organization_id": row.organization_id,
                "application_id": row.application_id,
                "offer_id": row.offer_id,
                "employee_id": row.employee_id,
                "required_items": row.required_items,
                "item_status": row.item_status,
                "candidate_data": row.candidate_data,
                "progress": onboarding_progress(row),
                "submitted_at": row.submitted_at.isoformat() if row.submitted_at else None,
            }
            for row in rows
        ]
    }


@router.get("/onboarding/{case_id}")
def get_candidate_onboarding(case_id: str, user=Depends(candidate_account), db=Depends(get_db)):
    row = case_for_user(db, case_id, user)
    return {
        "id": row.id,
        "status": row.status,
        "required_items": row.required_items,
        "item_status": row.item_status,
        "candidate_data": row.candidate_data,
        "progress": onboarding_progress(row),
    }


@router.put("/onboarding/{case_id}")
def update_candidate_onboarding(
    case_id: str,
    data: s.CandidateOnboardingUpdateInput,
    user=Depends(candidate_account),
    db=Depends(get_db),
):
    row = case_for_user(db, case_id, user)
    if row.status in {"COMPLETED", "CANCELLED"}:
        raise HTTPException(409, "This onboarding case is closed")
    if any(
        status in {"UPLOADED", "ACCEPTED", "COMPLETED"}
        and (row.item_status or {}).get(item) != status
        for item, status in data.item_status.items()
    ):
        raise HTTPException(422, "Document completion is recorded by an upload or HR review")
    row.candidate_data = {**(row.candidate_data or {}), **data.candidate_data}
    row.item_status = {**(row.item_status or {}), **data.item_status}
    if row.status == "INVITED":
        row.status = "IN_PROGRESS"
    if user.candidate_status in {"OFFER_ACCEPTED", "OFFERED"}:
        record_candidate_status(
            db,
            user,
            "ONBOARDING",
            note="Candidate started onboarding.",
            application_id=row.application_id,
            offer_id=row.offer_id,
        )
    audit(db, user.id, "candidate.onboarding.updated", row.id, item_count=len(data.item_status))
    db.commit()
    return {"id": row.id, "status": row.status, "progress": onboarding_progress(row), "candidate_data": row.candidate_data}


@router.post("/onboarding/{case_id}/submit")
def submit_candidate_onboarding(
    case_id: str,
    data: s.CandidateOnboardingSubmitInput,
    user=Depends(candidate_account),
    db=Depends(get_db),
):
    row = case_for_user(db, case_id, user)
    if row.status not in {"INVITED", "IN_PROGRESS", "RESUBMISSION_REQUIRED"}:
        raise HTTPException(409, "This onboarding case cannot be submitted")
    progress = onboarding_progress(row)
    if progress["missing"]:
        raise HTTPException(422, "Complete all required onboarding items before submitting")
    row.status = "UNDER_REVIEW"
    row.submitted_at = m.utcnow()
    if user.candidate_status != "ONBOARDING":
        record_candidate_status(
            db,
            user,
            "ONBOARDING",
            note=data.note or "Candidate submitted onboarding for HR review.",
            application_id=row.application_id,
            offer_id=row.offer_id,
        )
    audit(db, user.id, "candidate.onboarding.submitted", row.id, note=data.note)
    db.commit()
    return {"id": row.id, "status": row.status, "submitted_at": row.submitted_at.isoformat()}


@router.post("/onboarding/{case_id}/documents", status_code=201)
def upload_onboarding_document(
    case_id: str,
    data: s.OnboardingDocumentUploadInput,
    user=Depends(candidate_account),
    db=Depends(get_db),
):
    row = case_for_user(db, case_id, user)
    if row.status in {"COMPLETED", "CANCELLED"}:
        raise HTTPException(409, "This onboarding case is closed")
    if not row.employee_id:
        raise HTTPException(409, "HR must start onboarding before documents can be uploaded")
    try:
        content = base64.b64decode(data.base64_data, validate=True)
    except (ValueError, binascii.Error) as error:
        raise HTTPException(422, "base64_data must contain valid base64") from error
    if len(content) > settings().max_upload_mb * 1024 * 1024:
        raise HTTPException(413, "Document exceeds the configured upload limit")
    key = f"candidate-onboarding-{row.id}-{uuid4().hex}"
    put(key, content)
    document = m.EmployeeDocument(
        employee_id=row.employee_id,
        organization_id=row.organization_id,
        document_type=data.document_type,
        storage_key=key,
        status="PENDING",
        expires_at=data.expires_at,
        metadata_json={"original_file_name": data.file_name, "source": "CANDIDATE_ONBOARDING", "case_id": row.id},
    )
    db.add(document)
    item = {
        "IDENTITY": "IDENTITY_DOCUMENT",
        "EDUCATION": "EDUCATION_DOCUMENT",
        "EMPLOYMENT": "EMPLOYMENT_DOCUMENT",
        "BANK": "BANK_DETAILS",
        "TAX": "TAX_INFORMATION",
    }.get(data.document_type.upper())
    if item:
        row.item_status = {**(row.item_status or {}), item: "UPLOADED"}
    if row.status == "INVITED":
        row.status = "IN_PROGRESS"
    audit(db, user.id, "candidate.onboarding.document_uploaded", document.id, case_id=row.id)
    db.commit()
    db.refresh(document)
    return {"id": document.id, "status": document.status, "document_type": document.document_type, "case_id": row.id}
