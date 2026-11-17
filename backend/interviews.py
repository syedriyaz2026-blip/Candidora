"""Persisted, configurable interview workflow operations."""

from functools import wraps
from secrets import token_urlsafe

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, OperationalError

from backend import models as m

TERMINAL_SESSIONS = {"COMPLETED", "FAILED", "CANCELLED", "NO_SHOW", "EXPIRED"}
RETRYABLE_SESSIONS = {"FAILED", "CANCELLED", "NO_SHOW", "EXPIRED"}


def interview_write_guard(operation):
    """Report lock/unique contention as a retryable conflict, never as success."""

    @wraps(operation)
    def guarded(*args, **kwargs):
        try:
            return operation(*args, **kwargs)
        except (OperationalError, IntegrityError) as exc:
            sqlite_code = getattr(exc.orig, "sqlite_errorcode", 0)
            mysql_code = exc.orig.args[0] if exc.orig.args else None
            if sqlite_code & 255 not in {5, 6} and sqlite_code != 2067 and mysql_code not in {1062, 1205, 1213}:
                raise
            kwargs["db"].rollback()
            raise HTTPException(409, "This interview was changed by another request. Refresh before retrying.") from exc

    return guarded


def add_event(db, session, event, actor_id=None, detail=None):
    db.add(m.InterviewEvent(session_id=session.id, actor_user_id=actor_id, event=event, detail=detail or {}))


def build_report(db, session, application):
    """Build an evidence-only report. AI text stays empty until a configured provider exists."""
    round_row = db.get(m.InterviewRound, session.round_id)
    job = db.get(m.Job, application.job_id)
    assignments = db.scalars(
        select(m.InterviewQuestion)
        .where(m.InterviewQuestion.session_id == session.id)
        .order_by(m.InterviewQuestion.sequence)
    ).all()
    persisted_responses = {
        row.interview_question_id: row
        for row in db.scalars(select(m.CandidateResponse).where(m.CandidateResponse.session_id == session.id)).all()
    }
    if assignments:
        questions = [
            {
                "id": assignment.id,
                "sequence": assignment.sequence,
                "prompt": assignment.prompt_snapshot,
                "section_key": assignment.section_key,
                "difficulty": assignment.difficulty_code,
            }
            for assignment in assignments
        ]
        responses = {
            assignment.id: {
                "answer_text": persisted_responses[assignment.id].answer_text,
                "answer_payload": persisted_responses[assignment.id].answer_payload,
                "evaluation": persisted_responses[assignment.id].evaluation,
                "score": persisted_responses[assignment.id].score,
            }
            for assignment in assignments
            if assignment.id in persisted_responses
        }
        unanswered = [assignment.id for assignment in assignments if assignment.id not in persisted_responses]
    else:
        questions = round_row.config.get("questions", []) if round_row else []
        responses = session.evidence.get("responses", {})
        unanswered = [
            str(item.get("id", index))
            for index, item in enumerate(questions)
            if str(item.get("id", index)) not in responses
        ]
    errors = [
        event.detail.get("reason", "Technical interruption")
        for event in db.scalars(
            select(m.InterviewEvent).where(
                m.InterviewEvent.session_id == session.id, m.InterviewEvent.event == "TECHNICAL_FAILURE"
            )
        ).all()
    ]
    report = db.scalar(select(m.InterviewReport).where(m.InterviewReport.session_id == session.id))
    if not report:
        report = m.InterviewReport(session_id=session.id)
        db.add(report)
    report.questions = questions
    report.responses = responses
    report.assessment_results = session.result
    report.job_requirements = (job.requirements if job else {}) or {}
    report.evidence = session.evidence
    report.unanswered = unanswered
    report.technical_errors = errors
    report.criteria_outcomes = {
        str(key): value for key, value in (round_row.config.get("criteria", {}) if round_row else {}).items()
    }
    report.objective_summary = f"Session status: {session.status}. Responses recorded: {len(responses)}. Unanswered questions: {len(unanswered)}. Technical errors: {len(errors)}."
    report.ai_summary = ""
    report.ai_provider = "not-configured"
    db.flush()
    return report


def completion_is_valid(round_row, evidence, result):
    """Require an explicit, type-appropriate completion proof; page load is never proof."""
    if evidence.get("completed") is not True:
        return False
    if round_row.interview_type in {"CODING_TASK", "BROWSER_ASSESSMENT", "TECHNICAL_ASSESSMENT"}:
        return bool(evidence.get("submission_id") or evidence.get("artifact_id") or result.get("score") is not None)
    if round_row.interview_type == "Q_AND_A":
        return bool(evidence.get("answered_count", 0) > 0)
    return True


def next_round(db, job_id, position):
    return db.scalar(
        select(m.InterviewRound)
        .where(
            m.InterviewRound.job_id == job_id, m.InterviewRound.position > position, m.InterviewRound.active.is_(True)
        )
        .order_by(m.InterviewRound.position)
    )


def create_session(db, application, round_row, actor_id=None):
    if round_row.job_id != application.job_id:
        raise HTTPException(404, "Interview round not found")
    existing = db.scalar(
        select(m.InterviewSession)
        .where(m.InterviewSession.application_id == application.id, m.InterviewSession.round_id == round_row.id)
        .order_by(m.InterviewSession.attempt.desc())
    )
    if existing:
        if existing.status in {"CANCELLED", "NO_SHOW", "EXPIRED", "FAILED"}:
            raise HTTPException(
                409, "This interview attempt is closed. A human hiring reviewer must authorize a new attempt."
            )
        return existing
    return _new_session(db, application, round_row, actor_id, attempt=1)


def _new_session(db, application, round_row, actor_id, *, attempt):
    session = m.InterviewSession(
        application_id=application.id,
        round_id=round_row.id,
        session_key=token_urlsafe(32),
        attempt=attempt,
    )
    session.status = "AUTHORIZED"
    session.evidence = {}
    session.result = {}
    session.completed_at = None
    db.add(session)
    db.flush()
    from backend.lifecycle_relationships import record_interview_relationships

    record_interview_relationships(db, session, application, round_row, actor_id)
    add_event(db, session, "AUTHORIZED", actor_id, {"round": round_row.position})
    db.add(
        m.Notification(
            user_id=application.user_id,
            title="Interview round available",
            body=f"Your {round_row.name} interview round is ready.",
            href=f"/applications/{application.id}",
            category="interview",
        )
    )
    return session


def require_latest_attempt(db, session):
    if db.scalar(
        select(m.InterviewSession.id).where(
            m.InterviewSession.application_id == session.application_id,
            m.InterviewSession.round_id == session.round_id,
            m.InterviewSession.attempt > session.attempt,
        )
    ):
        raise HTTPException(409, "This historical attempt is closed; use the latest authorized attempt")


def require_retry_reviewer(db, session, application, actor_id):
    """Require a real, active hiring actor in this job's tenant and panel."""
    from backend.agency_access import agency_job_has_active_contract
    from backend.agency_operations import recruiter_has_assignment
    from backend.hr_access import job_scope_predicate
    from backend.rbac import user_has_role
    from backend.security import agency_membership

    actor = db.get(m.User, actor_id) if actor_id else None
    job = db.get(m.Job, application.job_id)
    round_row = db.get(m.InterviewRound, session.round_id)
    if not job or not round_row or round_row.job_id != job.id or session.application_id != application.id:
        raise HTTPException(404, "Interview session not found")
    if not actor or not actor.active or actor.id == application.user_id:
        raise HTTPException(403, "A human hiring reviewer must authorize a retry")
    if job.posting_type == "AGENCY" and job.agency_id:
        if not any(user_has_role(db, actor.id, role) for role in ("agency_user", "agency_admin", "agency_recruiter")):
            raise HTTPException(403, "Agency hiring access is required")
        membership = agency_membership(db, actor, job.agency_id, {"OWNER", "MANAGER", "RECRUITER"})
        if not agency_job_has_active_contract(db, job, job.agency_id):
            raise HTTPException(403, "An active client contract is required")
        if membership.role == "RECRUITER" and not recruiter_has_assignment(
            db,
            job.agency_id,
            actor.id,
            job_id=job.id,
            candidate_user_id=application.user_id,
            client_organization_id=job.organization_id,
        ):
            raise HTTPException(403, "A recruiter assignment is required for this interview")
    else:
        if actor.account_type != "company" or not actor.organization_id or actor.organization_id != job.organization_id:
            raise HTTPException(404, "Interview session not found")
        if not any(
            user_has_role(db, actor.id, role) for role in ("company_user", "company_admin", "hr_admin", "manager")
        ):
            raise HTTPException(403, "Company hiring access is required")
        organization = db.get(m.Organization, actor.organization_id)
        if not organization or organization.status not in {"ACTIVE", "APPROVED", "VERIFIED"}:
            raise HTTPException(403, "An active company is required")
        if not db.scalar(select(m.Job.id).where(m.Job.id == job.id, job_scope_predicate(db, actor))):
            raise HTTPException(404, "Interview session not found")
    reviewers = (round_row.config or {}).get("reviewer_user_ids", [])
    if reviewers and actor.id not in reviewers:
        raise HTTPException(403, "You are not assigned to review this interview panel")
    return round_row


def authorize_retry(db, session, application, actor_id, reason):
    """Create one successor atomically. Never reset the previous attempt."""
    round_row = require_retry_reviewer(db, session, application, actor_id)
    if not reason or len(reason.strip()) < 3:
        raise HTTPException(422, "A retry authorization reason is required")
    # Serialize review/retry decisions on the application, including across rounds.
    db.execute(select(m.Application.id).where(m.Application.id == application.id).with_for_update()).scalar_one()
    require_latest_attempt(db, session)
    if session.status not in RETRYABLE_SESSIONS or not round_row.active:
        raise HTTPException(409, "Only a closed unsuccessful attempt in an active round can be retried")
    if application.status in {"WITHDRAWN", "HIRED", "OFFER", "OFFER_ACCEPTED", "OFFER_DECLINED", "INTERVIEW_APPROVED"}:
        raise HTTPException(409, "This application is no longer available for an interview retry")
    if db.scalar(
        select(m.InterviewSession.id).where(
            m.InterviewSession.application_id == application.id,
            m.InterviewSession.id != session.id,
            ~m.InterviewSession.status.in_(TERMINAL_SESSIONS),
        )
    ) or db.scalar(
        select(m.InterviewSession.id)
        .join(m.InterviewRound)
        .where(
            m.InterviewSession.application_id == application.id,
            m.InterviewRound.position > round_row.position,
        )
    ):
        raise HTTPException(409, "Another interview round is already authorized")
    try:
        with db.begin_nested():
            successor = _new_session(db, application, round_row, actor_id, attempt=session.attempt + 1)
            add_event(
                db,
                successor,
                "RETRY_AUTHORIZED",
                actor_id,
                {
                    "previous_session_id": session.id,
                    "previous_attempt": session.attempt,
                    "reason": reason.strip(),
                },
            )
            application.status = "INTERVIEW"
            from backend.services import event

            event(db, application, "INTERVIEW", f"Attempt {successor.attempt} authorized: {reason.strip()}")
            db.flush()
    except IntegrityError as exc:
        raise HTTPException(409, "Another reviewer already authorized this retry; refresh the interview") from exc
    return successor


def authorize_first_round(db, application, actor_id=None):
    round_row = db.scalar(
        select(m.InterviewRound)
        .where(m.InterviewRound.job_id == application.job_id, m.InterviewRound.active.is_(True))
        .order_by(m.InterviewRound.position)
    )
    if not round_row:
        # Every posted role has a usable first-round path even when HR has not
        # yet customised the workflow.  This is deliberately configuration,
        # not generated content: validated questions are selected at start.
        round_row = m.InterviewRound(
            job_id=application.job_id,
            position=1,
            name="AI first-round assessment",
            interview_type="AI",
            config={
                "difficulty": "MODERATE",
                "experience_level": "MID_LEVEL",
                "question_count": 10,
                "duration_minutes": 30,
                "passing_score": 60,
                "sections": ["introduction", "communication", "technical", "practical"],
                "human_review": True,
                "proctoring": {"required": False},
                "instructions": "Complete the role-specific first-round assessment in your own words.",
            },
            active=True,
        )
        db.add(round_row)
        db.flush()
    return create_session(db, application, round_row, actor_id) if round_row else None


def candidate_session(db, application_id, user_id, session_id, *, lock=False):
    session = (
        db.scalar(select(m.InterviewSession).where(m.InterviewSession.id == session_id).with_for_update())
        if lock
        else db.get(m.InterviewSession, session_id)
    )
    application = db.get(m.Application, application_id)
    if not session or not application or application.id != session.application_id or application.user_id != user_id:
        raise HTTPException(404, "Interview session not found")
    return session, application, db.get(m.InterviewRound, session.round_id)


def advance_after_review(db, session, application, reviewer_id, passed, reason):
    from backend.services import event

    round_row = db.get(m.InterviewRound, session.round_id)
    add_event(db, session, "REVIEW_PASS" if passed else "REVIEW_FAIL", reviewer_id, {"reason": reason})
    if not passed:
        application.status = "REJECTED"
        event(db, application, "REJECTED", reason or "Interview review did not pass.")
        db.add(
            m.Notification(
                user_id=application.user_id,
                title="Interview outcome",
                body="The agency has completed its review of this interview.",
                href=f"/applications/{application.id}",
                category="interview",
            )
        )
        return None
    following = next_round(db, application.job_id, round_row.position)
    if not following:
        application.status = "INTERVIEW_APPROVED"
        event(db, application, "INTERVIEW_APPROVED", reason or "All configured interview rounds passed review.")
        db.add(
            m.Notification(
                user_id=application.user_id,
                title="Interview workflow complete",
                body="All configured interview rounds are complete.",
                href=f"/applications/{application.id}",
                category="interview",
            )
        )
        return None
    application.status = "INTERVIEW"
    event(db, application, "INTERVIEW", reason or f"Round {round_row.position} passed; the next round is available.")
    return create_session(db, application, following, reviewer_id)
