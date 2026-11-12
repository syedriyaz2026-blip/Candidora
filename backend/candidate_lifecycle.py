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


def canonical_application_status(status: str) -> str:
    return APPLICATION_STATUS_MAP.get(status, status)
