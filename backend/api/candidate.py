"""Candidate-facing lifecycle, onboarding, privacy, and sharing APIs."""

import base64
import binascii
import time
from datetime import timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy import select

from backend import models as m
from backend import schemas as s
from backend import storage_manifest
from backend.candidate_lifecycle import (
    canonical_application_status,
    onboarding_progress,
    profile_completeness,
    record_candidate_status,
    update_onboarding_data,
)
from backend.config import settings
from backend.db import get_db
from backend.rbac import user_has_role
from backend.security import audit, current_user, owned, public
from backend.services import create_application, event, notify
from backend.storage import put
from backend.upload_security import scan_upload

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


def require_editable_onboarding(row: m.OnboardingCase) -> None:
    if row.status not in {"INVITED", "IN_PROGRESS", "RESUBMISSION_REQUIRED"}:
        raise HTTPException(409, "Onboarding edits are unavailable during HR review or after closure")


def onboarding_document_payload(document: m.EmployeeDocument) -> dict:
    metadata = document.metadata_json or {}
    return {
        "id": document.id,
        "document_type": document.document_type,
        "file_name": metadata.get("original_file_name", "document"),
        "status": document.status,
        "version": document.version,
        "review_note": document.review_note or metadata.get("review_note", ""),
        "expires_at": document.expires_at.isoformat() if document.expires_at else None,
        "verified_at": document.verified_at.isoformat() if document.verified_at else None,
        "ocr_status": metadata.get("ocr_status", "NOT_CONFIGURED"),
        "is_current": not bool(metadata.get("superseded_by")),
    }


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
        "roles": [
            role.name
            for role in db.scalars(
                select(m.SystemRole)
                .join(m.UserRole, m.UserRole.role_id == m.SystemRole.id)
                .where(m.UserRole.user_id == user.id)
            ).all()
        ],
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
                "response_due_at": application.review_due_at.isoformat() if application.review_due_at else None,
                "applied_at": application.applied_at.isoformat() if application.applied_at else None,
                "job": {
                    "id": job.id,
                    "title": job.title,
                    "company": job.company,
                    "location": job.location,
                    "organization_id": job.organization_id,
                    "agency_id": job.agency_id,
                    "agency_name": db.get(m.Agency, job.agency_id).name if job.agency_id else None,
                },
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


@router.post("/applications/{application_id}/withdraw")
def withdraw_candidate_application(
    application_id: str,
    data: s.CandidateApplicationWithdrawInput,
    user=Depends(candidate_account),
    db=Depends(get_db),
):
    application = candidate_application(db, application_id, user)
    if application.status in {"WITHDRAWN", "REJECTED", "HIRED", "OFFER_ACCEPTED", "OFFER_DECLINED"}:
        raise HTTPException(409, "This application cannot be withdrawn from its current state")
    event(db, application, "WITHDRAWN", data.note)
    audit(db, user.id, "candidate.application.withdrawn", application.id, note=data.note)
    db.commit()
    return {
        "id": application.id,
        "status": application.status,
        "canonical_status": canonical_application_status(application.status),
    }


@router.get("/resumes/quality")
def candidate_resume_quality(user=Depends(candidate_account), db=Depends(get_db)):
    """Return transparent resume quality and duplicate signals for the candidate."""
    from backend.ai_services import analyze_resume_ats

    rows = db.scalars(
        select(m.Resume)
        .where(m.Resume.user_id == user.id, m.Resume.deleted_at.is_(None), m.Resume.archived.is_(False))
        .order_by(m.Resume.created_at.desc())
    ).all()
    versions = db.scalars(select(m.ResumeVersion).where(m.ResumeVersion.user_id == user.id)).all()
    sha_counts = {}
    for version in versions:
        sha_counts[version.sha256] = sha_counts.get(version.sha256, 0) + 1
    result = []
    for row in rows:
        analysis = analyze_resume_ats(row.parsed or {})
        latest = next((version for version in reversed(versions) if version.resume_id == row.id), None)
        result.append(
            {
                "id": row.id,
                "name": row.name,
                "is_default": row.is_default,
                "ats_score": analysis.ats_score,
                "readability_score": analysis.readability_score,
                "section_completeness": analysis.section_completeness,
                "quality_label": "strong"
                if analysis.ats_score >= 80
                else "review"
                if analysis.ats_score >= 60
                else "needs_work",
                "review_required": bool((row.parsed or {}).get("review_required")),
                "duplicate_version_count": sha_counts.get(latest.sha256, 1) if latest else 1,
                "parser": {
                    "version": latest.parser_version if latest else None,
                    "status": latest.status if latest else "UNKNOWN",
                    "confidence": "high"
                    if analysis.ats_score >= 80
                    else "medium"
                    if analysis.ats_score >= 60
                    else "low",
                },
            }
        )
    return {"items": result}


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
        row.resume_id = resume.id if resume else None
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
    audit(
        db,
        user.id,
        "candidate.share_consent.granted",
        row.id,
        application_id=application.id,
        target_type=data.target_type,
    )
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
    rows = db.execute(
        select(m.OnboardingCase, m.Job, m.Organization)
        .join(m.Application, m.Application.id == m.OnboardingCase.application_id)
        .join(m.Job, m.Job.id == m.Application.job_id)
        .join(m.Organization, m.Organization.id == m.OnboardingCase.organization_id)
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
                "job_title": job.title,
                "company": organization.name,
                "required_items": row.required_items,
                "item_status": row.item_status,
                "candidate_data": row.candidate_data,
                "progress": onboarding_progress(row),
                "documents": [
                    onboarding_document_payload(document)
                    for document in db.scalars(
                        select(m.EmployeeDocument)
                        .where(m.EmployeeDocument.onboarding_case_id == row.id)
                        .order_by(m.EmployeeDocument.document_type, m.EmployeeDocument.version.desc())
                    ).all()
                ],
                "submitted_at": row.submitted_at.isoformat() if row.submitted_at else None,
            }
            for row, job, organization in rows
        ]
    }


@router.get("/onboarding/{case_id}")
def get_candidate_onboarding(case_id: str, user=Depends(candidate_account), db=Depends(get_db)):
    row = case_for_user(db, case_id, user)
    documents = db.scalars(
        select(m.EmployeeDocument)
        .where(m.EmployeeDocument.onboarding_case_id == row.id)
        .order_by(m.EmployeeDocument.document_type, m.EmployeeDocument.version.desc())
    ).all()
    reviews = db.scalars(
        select(m.CandidateOnboardingItemReview)
        .where(m.CandidateOnboardingItemReview.case_id == row.id)
        .order_by(m.CandidateOnboardingItemReview.created_at.desc())
    ).all()
    return {
        "id": row.id,
        "status": row.status,
        "required_items": row.required_items,
        "item_status": row.item_status,
        "candidate_data": row.candidate_data,
        "progress": onboarding_progress(row),
        "documents": [onboarding_document_payload(document) for document in documents],
        "reviews": [
            {
                "item_key": review.item_key,
                "status": review.status,
                "note": review.note,
                "created_at": review.created_at.isoformat(),
            }
            for review in reviews
        ],
    }


@router.put("/onboarding/{case_id}/details")
def update_typed_candidate_onboarding(
    case_id: str,
    data: s.CandidateOnboardingDataInput,
    user=Depends(candidate_account),
    db=Depends(get_db),
):
    row = case_for_user(db, case_id, user)
    require_editable_onboarding(row)
    values = data.model_dump(mode="json", exclude_unset=True)
    update_onboarding_data(row, values)
    if row.status == "INVITED":
        row.status = "IN_PROGRESS"
    audit(db, user.id, "candidate.onboarding.typed_details_updated", row.id, fields=list(values))
    db.commit()
    return {
        "id": row.id,
        "status": row.status,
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
    require_editable_onboarding(row)
    if any((row.item_status or {}).get(item) != status for item, status in data.item_status.items()):
        raise HTTPException(422, "Checklist status is recorded by an upload or HR review")
    update_onboarding_data(row, data.candidate_data)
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
    return {
        "id": row.id,
        "status": row.status,
        "progress": onboarding_progress(row),
        "candidate_data": row.candidate_data,
    }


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
            validate=False,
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
    require_editable_onboarding(row)
    if not row.employee_id:
        raise HTTPException(409, "HR must start onboarding before documents can be uploaded")
    try:
        content = base64.b64decode(data.base64_data, validate=True)
    except (ValueError, binascii.Error) as error:
        raise HTTPException(422, "base64_data must contain valid base64") from error
    if len(content) > settings().max_upload_mb * 1024 * 1024:
        raise HTTPException(413, "Document exceeds the configured upload limit")
    if scan_error := scan_upload(content, data.file_name):
        raise HTTPException(422, f"Document rejected by the security scanner: {scan_error}")
    extension = data.file_name.rsplit(".", 1)[-1].casefold() if "." in data.file_name else ""
    if extension not in {"pdf", "doc", "docx", "txt", "png", "jpg", "jpeg"}:
        raise HTTPException(422, "Unsupported document type")
    key = f"candidate-onboarding-{row.id}-{uuid4().hex}"
    put(key, content)
    item = {
        "IDENTITY": "IDENTITY_DOCUMENT",
        "EDUCATION": "EDUCATION_DOCUMENT",
        "EMPLOYMENT": "EMPLOYMENT_DOCUMENT",
        "BANK": "BANK_DETAILS",
        "TAX": "TAX_INFORMATION",
    }.get(data.document_type.upper())
    previous = db.scalar(
        select(m.EmployeeDocument)
        .where(
            m.EmployeeDocument.onboarding_case_id == row.id,
            m.EmployeeDocument.document_type == data.document_type,
        )
        .order_by(m.EmployeeDocument.version.desc(), m.EmployeeDocument.created_at.desc())
    )
    document = m.EmployeeDocument(
        employee_id=row.employee_id,
        organization_id=row.organization_id,
        document_type=data.document_type,
        storage_key=key,
        status="PENDING",
        expires_at=data.expires_at,
        metadata_json={
            "original_file_name": data.file_name,
            "source": "CANDIDATE_ONBOARDING",
            "case_id": row.id,
            "ocr_status": "NOT_CONFIGURED",
        },
        onboarding_case_id=row.id,
        version=(previous.version + 1) if previous else 1,
        supersedes_id=previous.id if previous else None,
    )
    db.add(document)
    db.flush()
    storage_manifest.register(
        db,
        key,
        content,
        user_id=user.id,
        organization_id=row.organization_id,
        owner_type="ORGANIZATION",
        owner_id=row.organization_id,
        source_type="EMPLOYEE_DOCUMENT",
        source_id=document.id,
        document_category=data.document_type,
        retention_category="employee_documents",
    )
    if item:
        row.item_status = {**(row.item_status or {}), item: "UPLOADED"}
        if previous:
            previous.metadata_json = {**(previous.metadata_json or {}), "superseded_by": document.id}
    if row.status == "INVITED":
        row.status = "IN_PROGRESS"
    audit(db, user.id, "candidate.onboarding.document_uploaded", document.id, case_id=row.id)
    db.commit()
    db.refresh(document)
    return {**onboarding_document_payload(document), "case_id": row.id}


def signed_onboarding_document_token(document: m.EmployeeDocument, user: m.User) -> str:
    import jwt

    return jwt.encode(
        {
            "purpose": "onboarding_document_download",
            "sub": user.id,
            "document": document.id,
            "case": document.onboarding_case_id,
            "exp": int(time.time()) + 600,
            "iss": "job-agent",
            "aud": "job-agent-onboarding-document",
            "jti": uuid4().hex,
        },
        settings().jwt_secret,
        algorithm="HS256",
    )


@router.post("/onboarding/{case_id}/documents/{document_id}/download-link")
def onboarding_document_download_link(
    case_id: str,
    document_id: str,
    user=Depends(candidate_account),
    db=Depends(get_db),
):
    row = case_for_user(db, case_id, user)
    document = db.scalar(
        select(m.EmployeeDocument).where(
            m.EmployeeDocument.id == document_id,
            m.EmployeeDocument.onboarding_case_id == row.id,
        )
    )
    if not document:
        raise HTTPException(404, "Onboarding document not found")
    audit(db, user.id, "candidate.onboarding.document_download_link_created", document.id, case_id=row.id)
    db.commit()
    return {
        "url": "/api/candidate/onboarding/documents/download/" + signed_onboarding_document_token(document, user),
        "expires_in": 600,
    }


@router.get("/onboarding/documents/download/{token}")
def download_onboarding_document(token: str, db=Depends(get_db)):
    import jwt

    try:
        payload = jwt.decode(
            token,
            settings().jwt_secret,
            algorithms=["HS256"],
            issuer="job-agent",
            audience="job-agent-onboarding-document",
            options={"require": ["sub", "document", "case", "purpose", "exp", "iss", "aud", "jti"]},
        )
        if payload.get("purpose") != "onboarding_document_download":
            raise ValueError
    except (jwt.PyJWTError, ValueError, TypeError):
        raise HTTPException(404, "Download link is invalid or expired") from None
    document = db.scalar(
        select(m.EmployeeDocument).where(
            m.EmployeeDocument.id == payload.get("document"),
            m.EmployeeDocument.onboarding_case_id == payload.get("case"),
        )
    )
    case = db.get(m.OnboardingCase, payload.get("case"))
    if not document or not case or case.candidate_user_id != payload.get("sub"):
        raise HTTPException(404, "Onboarding document is unavailable")
    try:
        from backend import storage

        content = storage.get(document.storage_key)
    except (FileNotFoundError, ValueError):
        raise HTTPException(404, "Document content not found") from None
    audit(db, payload["sub"], "candidate.onboarding.document_downloaded", document.id, case_id=case.id)
    db.commit()
    file_name = (document.metadata_json or {}).get("original_file_name", "document")
    return Response(
        content=content,
        media_type="application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{file_name}"'},
    )
