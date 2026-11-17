"""Candidate identity and candidate-to-employee lifecycle helpers."""

from fastapi import HTTPException
from sqlalchemy import select

from backend import models as m

CANDIDATE_STATUSES = {
    "REGISTERED",
    "PROFILE_INCOMPLETE",
    "PROFILE_READY",
    "APPLICANT",
    "SHORTLISTED",
    "INTERVIEWING",
    "OFFERED",
    "OFFER_ACCEPTED",
    "ONBOARDING",
    "EMPLOYEE",
    "REJECTED",
    "WITHDRAWN",
}

CANDIDATE_STATUS_TRANSITIONS = {
    "REGISTERED": {"PROFILE_INCOMPLETE", "PROFILE_READY", "APPLICANT", "WITHDRAWN"},
    "PROFILE_INCOMPLETE": {"PROFILE_READY", "APPLICANT", "WITHDRAWN"},
    "PROFILE_READY": {"APPLICANT", "WITHDRAWN"},
    "APPLICANT": {"SHORTLISTED", "INTERVIEWING", "OFFERED", "REJECTED", "WITHDRAWN"},
    "SHORTLISTED": {"INTERVIEWING", "OFFERED", "REJECTED", "WITHDRAWN"},
    "INTERVIEWING": {"OFFERED", "REJECTED", "WITHDRAWN"},
    "OFFERED": {"OFFER_ACCEPTED", "REJECTED", "WITHDRAWN"},
    "OFFER_ACCEPTED": {"ONBOARDING", "EMPLOYEE", "WITHDRAWN"},
    "ONBOARDING": {"EMPLOYEE", "WITHDRAWN"},
    "EMPLOYEE": {"EMPLOYEE"},
    "REJECTED": {"APPLICANT", "WITHDRAWN"},
    "WITHDRAWN": {"APPLICANT", "WITHDRAWN"},
}

ONBOARDING_REQUIRED_ITEMS = [
    "LEGAL_NAME",
    "CONTACT_INFORMATION",
    "ADDRESS",
    "EMERGENCY_CONTACT",
    "IDENTITY_DOCUMENT",
    "EDUCATION_DOCUMENT",
    "EMPLOYMENT_DOCUMENT",
    "TAX_INFORMATION",
    "BANK_DETAILS",
    "DECLARATIONS",
]

ONBOARDING_DATA_FIELDS = {
    "LEGAL_NAME": ("legal_name", "full_name", "first_name", "last_name"),
    "CONTACT_INFORMATION": ("email", "phone", "mobile"),
    "ADDRESS": ("address", "present_address", "permanent_address", "same_as_permanent_address"),
    "EMERGENCY_CONTACT": ("emergency_contact",),
    "BANK_DETAILS": ("bank_details",),
    "TAX_INFORMATION": ("tax_information",),
    "DECLARATIONS": ("declarations",),
}


def update_onboarding_data(case: m.OnboardingCase, values: dict) -> None:
    """A changed answer must be reviewed again; unchanged answers retain review."""
    current = case.candidate_data or {}
    statuses = dict(case.item_status or {})
    for item, fields in ONBOARDING_DATA_FIELDS.items():
        if any(field in values and current.get(field) != values[field] for field in fields):
            statuses[item] = "NOT_STARTED"
    case.candidate_data = {**current, **values}
    case.item_status = statuses


APPLICATION_STATUS_MAP = {
    "ACTION_REQUIRED": "MANUAL_ACTION_REQUIRED",
    "READY_TO_APPLY": "READY_TO_SUBMIT",
    "MANUAL_REVIEW": "MANUAL_ACTION_REQUIRED",
    "APPLIED": "SUBMITTED",
    "INTERVIEW_APPROVED": "INTERVIEW",
    "SELECTED": "OFFER",
    "HIRED": "HIRED",
    "FAILED": "SUBMISSION_UNCONFIRMED",
    "BLOCKED": "CLOSED",
}


def validate_candidate_status_transition(current: str, requested: str) -> None:
    if requested not in CANDIDATE_STATUSES:
        raise HTTPException(422, "Unsupported candidate lifecycle status")
    if requested == current:
        return
    if requested not in CANDIDATE_STATUS_TRANSITIONS.get(current, set()):
        raise HTTPException(409, f"Invalid candidate status transition: {current} to {requested}")


def record_candidate_status(
    db,
    user: m.User,
    status: str,
    actor_id: str | None = None,
    note: str = "",
    application_id: str | None = None,
    offer_id: str | None = None,
    metadata: dict | None = None,
    validate: bool = True,
) -> m.CandidateLifecycleEvent:
    current = user.candidate_status or "REGISTERED"
    if validate:
        validate_candidate_status_transition(current, status)
    user.candidate_status = status
    event = m.CandidateLifecycleEvent(
        user_id=user.id,
        actor_user_id=actor_id or user.id,
        status=status,
        note=note,
        application_id=application_id,
        offer_id=offer_id,
        metadata_json=metadata or {},
    )
    db.add(event)
    if status in {"ONBOARDING", "EMPLOYEE"}:
        from backend.lifecycle_relationships import record_onboarding_relationships

        record_onboarding_relationships(db, event)
    return event


def profile_completeness(profile: dict | None) -> dict:
    data = profile or {}
    checks = [
        ("Personal information", bool(data.get("full_name") and data.get("email"))),
        ("Professional headline", bool(data.get("headline") or data.get("designation"))),
        ("About or summary", bool(data.get("summary") or data.get("about"))),
        ("Skills", bool(data.get("skills"))),
        (
            "Work experience",
            bool(data.get("experience") or data.get("employment_history") or data.get("experience_years")),
        ),
        ("Education", bool(data.get("education"))),
        ("Location preferences", bool(data.get("preferred_locations") or data.get("location"))),
        (
            "Work preferences",
            bool(data.get("preferred_work_mode") or (data.get("work_mode") and data.get("work_mode") != "Any")),
        ),
        ("Salary expectations", data.get("expected_salary") is not None),
        (
            "Availability",
            bool(data.get("notice_period") or data.get("notice_days") is not None or data.get("availability")),
        ),
        ("Employment eligibility", bool(data.get("work_authorization") or data.get("employment_eligibility"))),
        ("Portfolio link", bool(data.get("portfolio") or data.get("portfolio_links"))),
    ]
    completed = sum(1 for _, value in checks if value)
    return {
        "score": round(completed / len(checks) * 100),
        "completed": completed,
        "total": len(checks),
        "missing": [label for label, value in checks if not value],
    }


def ensure_onboarding_case(db, offer: m.Offer, application: m.Application, job: m.Job) -> m.OnboardingCase:
    existing = db.scalar(select(m.OnboardingCase).where(m.OnboardingCase.offer_id == offer.id))
    if existing:
        return existing
    item_status = {item: "NOT_STARTED" for item in ONBOARDING_REQUIRED_ITEMS}
    case = m.OnboardingCase(
        organization_id=job.organization_id,
        candidate_user_id=application.user_id,
        application_id=application.id,
        offer_id=offer.id,
        status="INVITED",
        required_items=list(ONBOARDING_REQUIRED_ITEMS),
        item_status=item_status,
        candidate_data={},
    )
    db.add(case)
    return case


def onboarding_progress(case: m.OnboardingCase) -> dict:
    statuses = case.item_status or {}
    required = case.required_items or []
    candidate_data = case.candidate_data or {}

    def has_value(value) -> bool:
        if isinstance(value, dict):
            return any(has_value(child) for child in value.values())
        if isinstance(value, (list, tuple)):
            return any(has_value(child) for child in value)
        return bool(value.strip()) if isinstance(value, str) else bool(value)

    def complete(item: str) -> bool:
        if statuses.get(item) in {"REJECTED", "RESUBMISSION_REQUIRED"}:
            return False
        if statuses.get(item) in {"UPLOADED", "ACCEPTED", "COMPLETED"}:
            return True
        if item == "DECLARATIONS":
            declarations = candidate_data.get("declarations")
            return isinstance(declarations, dict) and declarations.get("accepted") is True
        keys = ONBOARDING_DATA_FIELDS.get(item, ())
        return bool(keys) and any(
            has_value(candidate_data.get(key)) for key in keys if key != "same_as_permanent_address"
        )

    completed = sum(1 for item in required if complete(item))
    return {
        "completed": completed,
        "total": len(required),
        "score": round(completed / len(required) * 100) if required else 100,
        "missing": [item for item in required if not complete(item)],
    }


def onboarding_review_complete(case: m.OnboardingCase) -> bool:
    """Return whether HR has explicitly accepted every required checklist item."""
    required = case.required_items or []
    statuses = case.item_status or {}
    return bool(required) and all(statuses.get(item) in {"ACCEPTED", "COMPLETED"} for item in required)


def employee_confirmation_authorized(db, employee, approval_id, actor) -> bool:
    """Recognize only the independent approval for this exact employee."""
    from backend.rbac import user_has_scoped_permission

    approver = db.get(m.User, actor.id)
    approval = db.get(m.ApprovalRequest, approval_id)
    return bool(
        approver
        and approver.active
        and employee.organization_id
        and approver.organization_id == employee.organization_id
        and approval
        and approval.organization_id == employee.organization_id
        and approval.request_type == "EMPLOYEE_CONFIRMATION"
        and approval.target_type == "EMPLOYEE_CONFIRMATION"
        and approval.target_id == employee.id
        and approval.status == "APPROVED"
        and approval.approver_id == approver.id
        and approval.requester_id != approver.id
        and approval.decided_at is not None
        and (approval.payload or {}).get("recommendation") == "CONFIRM"
        and user_has_scoped_permission(db, approver.id, "approvals.manage", "organization", employee.organization_id)
    )


def _confirmation_onboarding_case(db, employee):
    """Return exact accepted-offer lineage, or None for a standalone employee."""
    cases = db.scalars(select(m.OnboardingCase).where(m.OnboardingCase.employee_id == employee.id)).all()
    if not employee.source_application_id and not employee.source_offer_id and not cases:
        return None
    # A partial/broken canonical bridge must never fall back to standalone HR.
    if not employee.source_application_id or not employee.source_offer_id or len(cases) != 1:
        raise HTTPException(409, "Employee confirmation requires consistent accepted-offer onboarding linkage")
    case = cases[0]
    application = db.get(m.Application, employee.source_application_id)
    offer = db.get(m.Offer, employee.source_offer_id)
    job = db.get(m.Job, application.job_id) if application else None
    if not (
        application
        and offer
        and job
        and case.application_id == application.id == offer.application_id
        and case.offer_id == offer.id
        and case.candidate_user_id == application.user_id == employee.user_id
        and case.organization_id == job.organization_id == employee.organization_id
        and offer.status == "ACCEPTED"
        and application.status in {"OFFER_ACCEPTED", "HIRED"}
    ):
        raise HTTPException(409, "Employee confirmation requires consistent accepted-offer onboarding linkage")
    if case.status not in {"APPROVED", "COMPLETED"} or not onboarding_review_complete(case):
        raise HTTPException(409, "Candidate onboarding requires explicit HR approval for every checklist item")
    return case


def confirm_employee(db, employee, approval_id, actor):
    """Apply an authorized confirmation and its canonical projection without committing."""
    if not employee_confirmation_authorized(db, employee, approval_id, actor):
        raise HTTPException(403, "An independent employee confirmation approval is required")
    if employee.status not in {"ONBOARDING", "ACTIVE"}:
        raise HTTPException(409, "Employee is no longer awaiting confirmation")
    case = _confirmation_onboarding_case(db, employee)
    employee.status = "ACTIVE"
    employee.confirmed_at = employee.confirmed_at or m.utcnow()
    if case is None:
        return
    candidate = db.get(m.User, employee.user_id)
    candidate.employee_status = "ACTIVE"
    case.status = "COMPLETED"
    case.completed_at = case.completed_at or m.utcnow()
    # Keep the original checklist reviewer and create an event only for a real
    # status change. Projection must also work when that status was already set.
    if candidate.candidate_status != "EMPLOYEE":
        record_candidate_status(
            db,
            candidate,
            "EMPLOYEE",
            actor_id=actor.id,
            note="Independent confirmation approved the employee's reviewed onboarding.",
            application_id=employee.source_application_id,
            offer_id=employee.source_offer_id,
            validate=False,
        )
    from backend.lifecycle_relationships import record_confirmed_employee_relationships

    record_confirmed_employee_relationships(db, employee, actor, approval_id)


def canonical_application_status(status: str) -> str:
    return APPLICATION_STATUS_MAP.get(status, status)
