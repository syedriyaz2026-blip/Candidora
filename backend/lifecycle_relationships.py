"""Internal ledger projections of authorized, canonical lifecycle records.

These helpers do not authorize business actions or accept arbitrary graph
endpoints. Callers keep their existing authorization and transaction. Only IDs
and scope proved by the domain records are recorded; no consent, access grants,
or candidate profile data are copied. Agency representation remains separate.
"""

import hashlib
import json

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from backend import models as m
from backend.rbac import user_has_permission


def _record(
    db,
    *,
    source_type,
    source_id,
    subject_type,
    subject_id,
    relationship_type,
    target_type,
    target_id,
    scope_type,
    scope_id,
    organization_id,
    actor_id,
    metadata,
):
    # A source-specific key cannot collide with the manual graph writer's key.
    # Source identity, not the append-only lifecycle event ID, defines replay.
    identity = dict(
        source_type=source_type,
        source_id=source_id,
        subject_type=subject_type,
        subject_id=subject_id,
        relationship_type=relationship_type,
        target_type=target_type,
        target_id=target_id,
        scope_type=scope_type,
        scope_id=scope_id,
    )
    # Keep the namespace inside the digest: the persisted key must fit even a
    # VARCHAR(64) deployment, independently of a wider local model declaration.
    key = hashlib.sha256(json.dumps({"namespace": "lifecycle", **identity}, sort_keys=True).encode()).hexdigest()
    statement = select(m.EntityRelationship).where(
        *(getattr(m.EntityRelationship, name) == value for name, value in identity.items())
    )
    # Revocation clears dedupe_key in the graph engine. A replay must not
    # recreate or reactivate that historical source relationship.
    existing = db.scalar(statement)
    if existing:
        return existing
    row = m.EntityRelationship(
        **identity,
        organization_id=organization_id,
        agency_id=None,
        created_by_user_id=actor_id,
        dedupe_key=key,
        metadata_json=metadata,
        reason="Recorded from the canonical lifecycle transaction.",
    )
    try:
        with db.begin_nested():
            db.add(row)
            db.flush()
    except IntegrityError:
        # A competing emitter may win the unique key. Do not swallow other
        # constraint failures or roll back the caller's business transaction.
        existing = db.scalar(statement)
        if existing:
            return existing
        raise
    return row


def record_direct_application(db, application: m.Application):
    """Record creation, never claim that a prepared application was submitted."""
    if not application.id or application.source_type != "DIRECT":
        return None
    canonical = db.scalar(select(m.Application).where(m.Application.id == application.id))
    if canonical is None:
        return None
    job = db.get(m.Job, canonical.job_id)
    role = db.get(m.Role, canonical.role_id)
    candidate = db.get(m.User, canonical.user_id)
    if not job or not role or role.user_id != canonical.user_id or not candidate or not candidate.active:
        return None
    return _record(
        db,
        source_type="DIRECT_APPLICATION",
        source_id=canonical.id,
        subject_type="CANDIDATE",
        subject_id=canonical.user_id,
        relationship_type="CREATED",
        target_type="APPLICATION",
        target_id=canonical.id,
        scope_type="JOB",
        scope_id=job.id,
        organization_id=job.organization_id,
        actor_id=canonical.user_id,
        metadata={"application_id": canonical.id, "job_id": job.id},
    )


def record_offer_relationships(db, offer: m.Offer, actor: m.User):
    """Project an issued offer only from its canonical application and job."""
    if not offer or not offer.id or not offer.application_id or not actor or not actor.active:
        return []
    row = db.execute(
        select(m.Offer, m.Application, m.Job)
        .join(m.Application, m.Application.id == m.Offer.application_id)
        .join(m.Job, m.Job.id == m.Application.job_id)
        .where(m.Offer.id == offer.id, m.Offer.application_id == m.Application.id)
    ).first()
    if not row:
        return []
    canonical_offer, application, job = row
    if canonical_offer.status not in {"DRAFT", "SENT", "ACCEPTED"}:
        return []
    metadata = {
        "offer_id": canonical_offer.id,
        "application_id": application.id,
        "job_id": job.id,
        "agency_id": canonical_offer.agency_id,
    }
    return [
        _record(
            db,
            source_type="OFFER",
            source_id=canonical_offer.id,
            subject_type="APPLICATION",
            subject_id=application.id,
            relationship_type="OFFERED_BY",
            target_type="ORGANIZATION",
            target_id=job.organization_id,
            scope_type="JOB",
            scope_id=job.id,
            organization_id=job.organization_id,
            actor_id=actor.id,
            metadata=metadata,
        )
    ]


def record_interview_relationships(db, session: m.InterviewSession, application: m.Application, round_row: m.InterviewRound, actor_id: str | None):
    """Project configured human interview-panel assignments for this attempt."""
    if not session or not session.id or not application or not round_row or not actor_id:
        return []
    job = db.get(m.Job, application.job_id)
    actor = db.get(m.User, actor_id)
    if not job or not actor or not actor.active or round_row.job_id != job.id:
        return []
    reviewer_ids = (round_row.config or {}).get("reviewer_user_ids", [])
    rows = []
    for reviewer_id in dict.fromkeys(reviewer_ids):
        reviewer = db.get(m.User, reviewer_id)
        if not reviewer or not reviewer.active or reviewer.organization_id != job.organization_id:
            continue
        rows.append(
            _record(
                db,
                source_type="INTERVIEW_SESSION",
                source_id=session.id,
                subject_type="CANDIDATE",
                subject_id=application.user_id,
                relationship_type="INTERVIEWED_BY",
                target_type="INTERVIEWER",
                target_id=reviewer.id,
                scope_type="APPLICATION",
                scope_id=application.id,
                organization_id=job.organization_id,
                actor_id=actor.id,
                metadata={
                    "interview_session_id": session.id,
                    "application_id": application.id,
                    "job_id": job.id,
                    "round_id": round_row.id,
                    "attempt": session.attempt,
                },
            )
        )
    return rows


def record_placement_relationships(db, placement: m.AgencyPlacement, actor: m.User):
    """Project a company-confirmed agency placement from its exact submission."""
    if not placement or not placement.id or not actor or not actor.active:
        return []
    row = db.execute(
        select(m.AgencyPlacement, m.AgencyCandidateSubmission, m.Job)
        .join(m.AgencyCandidateSubmission, m.AgencyCandidateSubmission.id == m.AgencyPlacement.submission_id)
        .join(m.Job, m.Job.id == m.AgencyPlacement.job_id)
        .where(
            m.AgencyPlacement.id == placement.id,
            m.AgencyPlacement.candidate_user_id == m.AgencyCandidateSubmission.candidate_user_id,
            m.AgencyPlacement.company_organization_id == m.Job.organization_id,
        )
    ).first()
    if not row:
        return []
    canonical, submission, job = row
    if canonical.status not in {"JOINING_CONFIRMED", "REPLACEMENT_PERIOD_ACTIVE", "HANDOVER_COMPLETE", "DISPUTED"}:
        return []
    return [
        _record(
            db,
            source_type="AGENCY_PLACEMENT",
            source_id=canonical.id,
            subject_type="CANDIDATE",
            subject_id=canonical.candidate_user_id,
            relationship_type="PLACED_BY",
            target_type="AGENCY",
            target_id=canonical.agency_id,
            scope_type="JOB",
            scope_id=job.id,
            organization_id=job.organization_id,
            actor_id=actor.id,
            metadata={
                "placement_id": canonical.id,
                "submission_id": submission.id,
                "application_id": submission.application_id,
                "job_id": job.id,
                "status": canonical.status,
            },
        )
    ]


def record_agency_assignment_relationships(db, assignment: m.AgencyAssignment, actor: m.User):
    """Project only approved recruiter assignment scopes into the ledger."""
    if not assignment or not assignment.id or assignment.status != "APPROVED" or not actor or not actor.active:
        return []
    recruiter = db.get(m.User, assignment.recruiter_user_id)
    agency = db.get(m.Agency, assignment.agency_id)
    job = db.get(m.Job, assignment.job_id) if assignment.job_id else None
    if not recruiter or not recruiter.active or not agency:
        return []
    if job and assignment.client_organization_id != job.organization_id:
        return []
    scope_type = "JOB" if job else "AGENCY"
    scope_id = job.id if job else agency.id
    organization_id = job.organization_id if job else assignment.client_organization_id
    targets = [("JOB", job.id)] if job else []
    if assignment.candidate_user_id:
        targets.append(("CANDIDATE", assignment.candidate_user_id))
    return [
        _record(
            db,
            source_type="AGENCY_ASSIGNMENT",
            source_id=assignment.id,
            subject_type="RECRUITER",
            subject_id=recruiter.id,
            relationship_type="ASSIGNED_TO",
            target_type=target_type,
            target_id=target_id,
            scope_type=scope_type,
            scope_id=scope_id,
            organization_id=organization_id,
            actor_id=actor.id,
            metadata={
                "assignment_id": assignment.id,
                "agency_id": agency.id,
                "job_id": job.id if job else None,
                "candidate_user_id": assignment.candidate_user_id,
                "scope_type": assignment.scope_type,
            },
        )
        for target_type, target_id in targets
    ]


def record_workforce_deployment_relationship(db, deployment: m.WorkforceDeployment, actor: m.User):
    """Project active employee allocation to the exact client or internal job."""
    if not deployment or not deployment.id or deployment.status not in {"ACTIVE", "PAUSED"}:
        return None
    employee = db.get(m.Employee, deployment.employee_id)
    if not employee or employee.organization_id != deployment.organization_id or not actor or not actor.active:
        return None
    target_type, target_id = (
        ("ORGANIZATION", deployment.client_organization_id)
        if deployment.client_organization_id
        else ("JOB", deployment.job_id)
    )
    if not target_id:
        return None
    return _record(
        db,
        source_type="WORKFORCE_DEPLOYMENT",
        source_id=deployment.id,
        subject_type="EMPLOYEE",
        subject_id=employee.id,
        relationship_type="DEPLOYED_TO",
        target_type=target_type,
        target_id=target_id,
        scope_type="ORGANIZATION",
        scope_id=deployment.organization_id,
        organization_id=deployment.organization_id,
        actor_id=actor.id,
        metadata={
            "deployment_id": deployment.id,
            "employee_id": employee.id,
            "client_organization_id": deployment.client_organization_id,
            "job_id": deployment.job_id,
            "utilization_percent": deployment.utilization_percent,
        },
    )


def record_onboarding_relationships(db, event: m.CandidateLifecycleEvent):
    """Project an existing employee bridge; a candidate status alone is insufficient."""
    return _record_onboarding_bridge(
        db,
        candidate_id=event.user_id,
        application_id=event.application_id,
        offer_id=event.offer_id,
        actor_id=event.actor_user_id,
        phase=event.status,
    )


def record_employee_relationships(db, employee: m.Employee, actor: m.User):
    """Project this exact canonical employee without manufacturing a lifecycle event."""
    if not employee.id:
        return []
    return _record_onboarding_bridge(
        db,
        candidate_id=employee.user_id,
        application_id=employee.source_application_id,
        offer_id=employee.source_offer_id,
        actor_id=actor.id,
        phase={"ONBOARDING": "ONBOARDING", "ACTIVE": "EMPLOYEE"}.get(employee.status),
        employee_id=employee.id,
        require_hr_actor=True,
    )


def record_confirmed_employee_relationships(db, employee: m.Employee, actor: m.User, approval_id: str):
    """Project ACTIVE employment only under this employee's independent approval."""
    if not employee.id or employee.status != "ACTIVE":
        return []
    return _record_onboarding_bridge(
        db,
        candidate_id=employee.user_id,
        application_id=employee.source_application_id,
        offer_id=employee.source_offer_id,
        actor_id=actor.id,
        phase="EMPLOYEE",
        employee_id=employee.id,
        confirmation_approval_id=approval_id,
    )


def _record_onboarding_bridge(
    db,
    *,
    candidate_id,
    application_id,
    offer_id,
    actor_id,
    phase,
    employee_id=None,
    require_hr_actor=False,
    confirmation_approval_id=None,
):
    if phase not in {"ONBOARDING", "EMPLOYEE"} or not application_id or not offer_id:
        return []
    # Queries autoflush the employee/case changes already made by the authorized
    # workflow. Every join is canonical: never infer an employee by email/name,
    # arbitrary metadata, or the candidate's current organization membership.
    statement = (
        select(m.OnboardingCase, m.Application, m.Job, m.Employee)
        .join(m.Application, m.Application.id == m.OnboardingCase.application_id)
        .join(m.Job, m.Job.id == m.Application.job_id)
        .join(m.Offer, m.Offer.id == m.OnboardingCase.offer_id)
        .join(m.Employee, m.Employee.id == m.OnboardingCase.employee_id)
        .where(
            m.OnboardingCase.candidate_user_id == candidate_id,
            m.Application.user_id == candidate_id,
            m.Employee.user_id == candidate_id,
            m.Application.id == application_id,
            m.Offer.id == offer_id,
            m.Offer.application_id == m.Application.id,
            m.Offer.status == "ACCEPTED",
            m.Application.status.in_(["OFFER_ACCEPTED", "HIRED"]),
            m.OnboardingCase.organization_id == m.Job.organization_id,
            m.Employee.organization_id == m.OnboardingCase.organization_id,
            m.Employee.source_application_id == m.Application.id,
            m.Employee.source_offer_id == m.Offer.id,
            m.Employee.status == ("ACTIVE" if phase == "EMPLOYEE" else "ONBOARDING"),
        )
    )
    if employee_id is not None:
        statement = statement.where(m.Employee.id == employee_id)
    row = db.execute(statement).first()
    if not row:
        return []
    case, application, job, employee = row
    if case.status not in {"IN_PROGRESS", "UNDER_REVIEW", "RESUBMISSION_REQUIRED", "APPROVED", "COMPLETED"}:
        return []
    if phase == "EMPLOYEE":
        from backend.candidate_lifecycle import onboarding_review_complete

        if case.status not in {"APPROVED", "COMPLETED"} or not onboarding_review_complete(case):
            return []
    actor = db.get(m.User, actor_id)
    if not actor or not actor.active:
        return []
    if confirmation_approval_id is not None:
        from backend.candidate_lifecycle import employee_confirmation_authorized

        if (
            phase != "EMPLOYEE"
            or employee_id != employee.id
            or not employee_confirmation_authorized(db, employee, confirmation_approval_id, actor)
        ):
            return []
    elif require_hr_actor or phase == "EMPLOYEE" or actor.id != candidate_id:
        if actor.organization_id != case.organization_id or not user_has_permission(db, actor.id, "employees.manage"):
            return []
    metadata = {
        "application_id": application.id,
        "job_id": job.id,
        "offer_id": case.offer_id,
        "onboarding_case_id": case.id,
        "employee_id": employee.id,
    }
    edges = [
        ("CANDIDATE", application.user_id, "SCOPED_TO", "EMPLOYEE", employee.id),
        ("APPLICATION", application.id, "SCOPED_TO", "EMPLOYEE", employee.id),
    ]
    # ONBOARDING is not active employment. Emit this fact only after the HR
    # workflow has changed the same employee to ACTIVE and approved the case.
    if phase == "EMPLOYEE":
        edges.append(("EMPLOYEE", employee.id, "EMPLOYED_BY", "ORGANIZATION", case.organization_id))
    return [
        _record(
            db,
            source_type="ONBOARDING_CASE",
            source_id=case.id,
            subject_type=subject_type,
            subject_id=subject_id,
            relationship_type=relationship_type,
            target_type=target_type,
            target_id=target_id,
            scope_type="ORGANIZATION",
            scope_id=case.organization_id,
            organization_id=case.organization_id,
            actor_id=actor.id,
            metadata=metadata,
        )
        for subject_type, subject_id, relationship_type, target_type, target_id in edges
    ]
