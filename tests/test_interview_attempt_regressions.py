from copy import deepcopy

import pytest
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from backend import models as m
from backend.interviews import create_session


@pytest.fixture
def interview(db, user):
    company = m.Company(user_id=user["id"], name="Retry Employer", normalized_name="retry employer")
    role = m.Role(user_id=user["id"], name="Engineer")
    db.add_all([company, role])
    db.flush()
    job = m.Job(user_id=user["id"], company_id=company.id, title="Engineer", company=company.name,
                description="Build reliable APIs", url="https://example.test/retry", fingerprint="retry-job")
    db.add(job)
    db.flush()
    application = m.Application(user_id=user["id"], job_id=job.id, role_id=role.id)
    round_row = m.InterviewRound(job_id=job.id, position=1, name="Technical", interview_type="AI",
                                 config={"questions": [{"prompt": "Explain your approach"}], "duration_minutes": 30})
    db.add_all([application, round_row])
    db.flush()
    session = create_session(db, application, round_row, user["id"])
    db.commit()
    return application, round_row, session


def start_and_answer(client, application, session):
    endpoint = f"/api/applications/{application.id}/interviews/{session.id}"
    started = client.post(endpoint + "/start", json={"consent": True, "ai_disclosure_consent": True})
    assert started.status_code == 200, started.text
    question = started.json()["questions"][0]
    answered = client.post(endpoint + f"/questions/{question['id']}/response", json={"question_id": question["id"], "answer_text": "Preserve this historical answer"})
    assert answered.status_code == 200, answered.text
    return endpoint, started.json(), question


@pytest.mark.parametrize("status", ["FAILED", "EXPIRED", "CANCELLED", "NO_SHOW"])
def test_closed_attempt_reauthorization_preserves_history(client, db, user, interview, status):
    application, round_row, session = interview
    endpoint, _, question = start_and_answer(client, application, session)
    completed = client.post(endpoint + "/complete", json={"idempotency_key": "historical-completion", "evidence": {"completed": True}})
    assert completed.status_code == 200, completed.text
    db.expire_all()
    session.status = status
    db.commit()
    original = deepcopy({column.name: getattr(session, column.name) for column in m.InterviewSession.__table__.columns})
    report = db.scalar(select(m.InterviewReport).where(m.InterviewReport.session_id == session.id))
    original_report = deepcopy(report.responses)
    original_result = deepcopy(report.assessment_results)
    event_count = db.scalar(select(func.count()).select_from(m.InterviewEvent))
    with pytest.raises(HTTPException) as rejected:
        create_session(db, application, round_row, user["id"])
    assert rejected.value.status_code == 409
    db.commit()
    db.expire_all()
    assert {column.name: getattr(session, column.name) for column in m.InterviewSession.__table__.columns} == original
    assert report.responses == original_report and report.assessment_results == original_result
    answer = db.scalar(select(m.CandidateResponse).where(m.CandidateResponse.interview_question_id == question["id"]))
    assert answer.answer_text == "Preserve this historical answer"
    assert db.scalar(select(func.count()).select_from(m.InterviewSession)) == 1
    assert db.scalar(select(func.count()).select_from(m.InterviewEvent)) == event_count
    assert client.post(endpoint + "/start", json={"consent": True, "ai_disclosure_consent": True}).status_code == 409


def test_recoverable_interruption_resumes_same_attempt_without_resetting_time_or_answers(client, db, user, interview):
    application, round_row, session = interview
    endpoint, started, question = start_and_answer(client, application, session)
    failure = client.post(endpoint + "/failure", json={"reason": "Temporary device interruption", "recoverable": True})
    assert failure.status_code == 200, failure.text
    db.expire_all()
    resumed = create_session(db, application, round_row, user["id"])
    assert resumed.id == session.id and resumed.attempt == 1
    db.commit()
    restarted = client.post(endpoint + "/start", json={"consent": True, "ai_disclosure_consent": True})
    assert restarted.status_code == 200, restarted.text
    assert restarted.json()["id"] == session.id
    assert restarted.json()["started_at"] == started["started_at"]
    assert restarted.json()["expires_at"] == started["expires_at"]
    assert restarted.json()["attempt"] == 1
    assert restarted.json()["questions"][0]["id"] == question["id"]
    assert restarted.json()["questions"][0]["answer_text"] == "Preserve this historical answer"


def test_current_database_rejects_a_distinct_second_attempt(db, interview):
    application, round_row, original = interview
    with pytest.raises(IntegrityError), db.begin_nested():
        db.add(m.InterviewSession(application_id=application.id, round_id=round_row.id,
                                 attempt=2, session_key="distinct-second-attempt"))
        db.flush()
    assert db.get(m.InterviewSession, original.id).attempt == 1
    assert db.scalar(select(func.count()).select_from(m.InterviewSession)) == 1
