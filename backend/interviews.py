"""Persisted, configurable interview workflow operations."""

from secrets import token_urlsafe

from fastapi import HTTPException
from sqlalchemy import select

from backend import models as m

TERMINAL_SESSIONS = {"COMPLETED", "FAILED", "CANCELLED", "NO_SHOW", "EXPIRED"}


def add_event(db, session, event, actor_id=None, detail=None):
    db.add(m.InterviewEvent(session_id=session.id, actor_user_id=actor_id, event=event, detail=detail or {}))


def build_report(db, session, application):
    """Build an evidence-only report. AI text stays empty until a configured provider exists."""
    round_row = db.get(m.InterviewRound, session.round_id)
    job = db.get(m.Job, application.job_id)
    assignments = db.scalars(
        select(m.InterviewQuestion).where(m.InterviewQuestion.session_id == session.id).order_by(m.InterviewQuestion.sequence)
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
    existing = db.scalar(
        select(m.InterviewSession).where(
            m.InterviewSession.application_id == application.id, m.InterviewSession.round_id == round_row.id
        )
    )
    if existing:
        if existing.status in {"CANCELLED", "NO_SHOW", "EXPIRED", "FAILED"}:
            # The current unique(application_id, round_id) constraint cannot
            # store another attempt. Never erase a closed session's history or
            # relabel it as fresh while its answers and timer remain attached.
            raise HTTPException(409, "This interview attempt is closed and cannot be restarted. Contact the hiring team to arrange another round.")
        return existing
    session = m.InterviewSession(
        application_id=application.id,
        round_id=round_row.id,
        session_key=token_urlsafe(32),
        attempt=1,
    )
    session.status = "AUTHORIZED"
    session.evidence = {}
    session.result = {}
    session.completed_at = None
    db.add(session)
    db.flush()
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


def candidate_session(db, application_id, user_id, session_id):
    session = db.get(m.InterviewSession, session_id)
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
