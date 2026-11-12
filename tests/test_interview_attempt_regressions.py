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
    job = m.Job(
        user_id=user["id"],
        company_id=company.id,
        title="Engineer",
        company=company.name,
        description="Build reliable APIs",
        url="https://example.test/retry",
        fingerprint="retry-job",
    )
    db.add(job)
    db.flush()
    application = m.Application(user_id=user["id"], job_id=job.id, role_id=role.id)
    round_row = m.InterviewRound(
        job_id=job.id,
        position=1,
        name="Technical",
        interview_type="AI",
        config={"questions": [{"prompt": "Explain your approach"}], "question_count": 1, "duration_minutes": 30},
    )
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
    answered = client.post(
        endpoint + f"/questions/{question['id']}/response",
        json={"question_id": question["id"], "answer_text": "Preserve this historical answer"},
    )
    assert answered.status_code == 200, answered.text
    return endpoint, started.json(), question


@pytest.mark.parametrize("status", ["FAILED", "EXPIRED", "CANCELLED", "NO_SHOW"])
def test_closed_attempt_reauthorization_preserves_history(client, db, user, interview, status):
    application, round_row, session = interview
    endpoint, _, question = start_and_answer(client, application, session)
    completed = client.post(
        endpoint + "/complete", json={"idempotency_key": "historical-completion", "evidence": {"completed": True}}
    )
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


def test_database_allows_distinct_attempt_but_rejects_duplicate_number(db, interview):
    application, round_row, original = interview
    db.add(
        m.InterviewSession(
            application_id=application.id, round_id=round_row.id, attempt=2, session_key="distinct-second-attempt"
        )
    )
    db.flush()
    with pytest.raises(IntegrityError), db.begin_nested():
        db.add(
            m.InterviewSession(
                application_id=application.id, round_id=round_row.id, attempt=2, session_key="duplicate-second-attempt"
            )
        )
        db.flush()
    assert db.get(m.InterviewSession, original.id).attempt == 1
    assert db.scalar(select(func.count()).select_from(m.InterviewSession)) == 2


def hiring_actor(client, db, interview, kind="company", suffix="one"):
    application, round_row, _ = interview
    response = client.post(
        "/api/auth/register",
        json={
            "email": f"retry-{kind}-{suffix}@example.com",
            "name": "Hiring reviewer",
            "password": "Retry-reviewer-password-31415!",
            "account_type": kind,
            **({"organization_name": f"Retry employer {suffix}"} if kind == "company" else {}),
        },
    )
    assert response.status_code == 201, response.text
    client.headers["X-CSRF-Token"] = response.json()["csrf"]
    actor = db.get(m.User, response.json()["user"]["id"])
    job = db.get(m.Job, application.job_id)
    job.user_id = actor.id
    job.posting_type = kind.upper()
    if kind == "company":
        job.organization_id = actor.organization_id
        db.get(m.Organization, actor.organization_id).status = "VERIFIED"
    else:
        agency = db.scalar(select(m.Agency).where(m.Agency.owner_user_id == actor.id))
        agency.status = "VERIFIED"
        job.agency_id = agency.id
        job.organization_id = None
    round_row.config = {**round_row.config, "reviewer_user_ids": [actor.id]}
    db.commit()
    return actor


def retry_path(application, session, kind):
    return (
        f"/api/company/applications/{application.id}/interviews/{session.id}/retry"
        if kind == "company"
        else f"/api/agency/interviews/{session.id}/retry"
    )


@pytest.mark.parametrize("kind", ["company", "agency"])
@pytest.mark.parametrize("status", ["FAILED", "EXPIRED", "CANCELLED", "NO_SHOW"])
def test_authorized_retry_is_distinct_and_preserves_every_historical_row(client, db, user, interview, kind, status):
    application, round_row, session = interview
    candidate_cookies, candidate_csrf = client.cookies, client.headers["X-CSRF-Token"]
    # Copy cookie jar because registering the reviewer updates the live client.
    from httpx import Cookies

    candidate_cookies = Cookies(candidate_cookies)
    endpoint, started, question = start_and_answer(client, application, session)
    assert (
        client.post(
            endpoint + "/complete", json={"idempotency_key": "original-completion", "evidence": {"completed": True}}
        ).status_code
        == 200
    )
    actor = hiring_actor(client, db, interview, kind)
    db.expire_all()
    session.status = status
    db.add(
        m.InterviewReview(
            session_id=session.id,
            reviewer_user_id=actor.id,
            decision="FAIL",
            reason="Prior review",
            feedback="Keep original feedback",
        )
    )
    db.commit()
    tables = (
        m.InterviewSession,
        m.InterviewQuestion,
        m.CandidateResponse,
        m.InterviewReport,
        m.InterviewReview,
        m.CandidateConsentRecord,
    )

    def snapshots():
        return {
            model.__name__: [
                deepcopy({c.name: getattr(row, c.name) for c in model.__table__.columns})
                for row in db.scalars(select(model)).all()
                if (row.id == session.id if model == m.InterviewSession else row.session_id == session.id)
            ]
            for model in tables
        }

    before = snapshots()
    retried = client.post(retry_path(application, session, kind), json={"reason": "Device failure verified by HR"})
    assert retried.status_code == 201, retried.text
    successor = retried.json()["session"]
    assert successor["id"] != session.id and successor["session_key"] != started["session_key"]
    assert successor["attempt"] == 2 and successor["status"] == "AUTHORIZED"
    assert successor["evidence"] == {} and successor["result"] == {}
    for field in ("started_at", "completed_at", "expires_at", "scheduled_for", "completion_key"):
        assert successor[field] is None
    db.expire_all()
    assert snapshots() == before
    assert application.status == "INTERVIEW"
    event = db.scalar(
        select(m.InterviewEvent).where(
            m.InterviewEvent.session_id == successor["id"], m.InterviewEvent.event == "RETRY_AUTHORIZED"
        )
    )
    assert event.actor_user_id == actor.id and event.detail["previous_session_id"] == session.id
    assert event.detail["reason"] == "Device failure verified by HR"
    # A replay cannot create a third attempt or silently authorize another one.
    assert client.post(retry_path(application, session, kind), json={"reason": "Duplicate request"}).status_code == 409
    assert create_session(db, application, round_row, actor.id).id == successor["id"]
    client.cookies = candidate_cookies
    client.headers["X-CSRF-Token"] = candidate_csrf
    history = client.get(f"/api/applications/{application.id}/interviews").json()
    assert [item["attempt"] for item in history] == [1, 2]
    assert history[0]["is_latest_attempt"] is False and history[1]["is_latest_attempt"] is True
    assert history[0]["report"]["responses"][question["id"]]["answer_text"] == "Preserve this historical answer"
    assert history[0]["reviews"][0]["feedback"] == "Keep original feedback"
    assert history[1]["report"] is None and history[1]["reviews"] == []
    for action, payload in (
        ("start", {"consent": True, "ai_disclosure_consent": True}),
        ("human-review", {"reason": "Please reopen"}),
        ("cancel", {}),
    ):
        assert client.post(endpoint + "/" + action, json=payload).status_code == 409
    # Replenished legacy content is rotated using prior prompt snapshots.
    round_row.config = {
        **round_row.config,
        "questions": [{"prompt": "  EXPLAIN your approach  "}, {"prompt": "Describe a different technique"}],
    }
    db.commit()
    new_endpoint = f"/api/applications/{application.id}/interviews/{successor['id']}"
    started_retry = client.post(new_endpoint + "/start", json={"consent": True, "ai_disclosure_consent": True})
    assert started_retry.status_code == 200, started_retry.text
    assert [item["prompt"] for item in started_retry.json()["questions"]] == ["Describe a different technique"]
    assert (
        client.post(
            new_endpoint + f"/questions/{question['id']}/response",
            json={"question_id": question["id"], "answer_text": "Overwrite old answer"},
        ).status_code
        == 404
    )
    db.expire_all()
    assert snapshots() == before


@pytest.mark.parametrize("kind", ["company", "agency"])
def test_retry_review_creates_successor_without_rejecting_application(client, db, user, interview, kind):
    application, _, session = interview
    endpoint, _, _ = start_and_answer(client, application, session)
    assert (
        client.post(
            endpoint + "/complete", json={"idempotency_key": "retry-review-completion", "evidence": {"completed": True}}
        ).status_code
        == 200
    )
    hiring_actor(client, db, interview, kind)
    path = retry_path(application, session, kind).removesuffix("retry") + "review"
    response = client.post(
        path, json={"decision": "RETRY", "reason": "Need a fresh attempt", "feedback": "Keep feedback", "score": 40}
    )
    assert response.status_code == 200, response.text
    assert response.json()["next_session"]["attempt"] == 2
    assert response.json()["application_status"] == "INTERVIEW"
    assert response.json()["session"]["status"] == "FAILED"
    assert response.json()["report"]["responses"]
    db.expire_all()
    assert db.scalar(select(m.InterviewReview)).decision == "RETRY"
    assert client.post(path, json={"decision": "RETRY", "reason": "Repeated review"}).status_code == 409


@pytest.mark.parametrize("status", ["AUTHORIZED", "SCHEDULED", "IN_PROGRESS", "AWAITING_REVIEW", "COMPLETED"])
def test_retry_rejects_open_or_successful_attempt(client, db, user, interview, status):
    application, _, session = interview
    hiring_actor(client, db, interview)
    session.status = status
    db.commit()
    assert (
        client.post(retry_path(application, session, "company"), json={"reason": "Another attempt"}).status_code == 409
    )


def test_retry_exhausted_questions_rolls_back_start(client, db, user, interview):
    from httpx import Cookies

    candidate_cookies, csrf = Cookies(client.cookies), client.headers["X-CSRF-Token"]
    application, _, session = interview
    endpoint, _, _ = start_and_answer(client, application, session)
    assert (
        client.post(
            endpoint + "/failure", json={"reason": "Unrecoverable device error", "recoverable": False}
        ).status_code
        == 200
    )
    hiring_actor(client, db, interview)
    retried = client.post(retry_path(application, session, "company"), json={"reason": "Another attempt"}).json()[
        "session"
    ]
    client.cookies, client.headers["X-CSRF-Token"] = candidate_cookies, csrf
    response = client.post(
        f"/api/applications/{application.id}/interviews/{retried['id']}/start",
        json={"consent": True, "ai_disclosure_consent": True},
    )
    assert response.status_code == 409 and "unused questions" in response.text
    db.expire_all()
    successor = db.get(m.InterviewSession, retried["id"])
    assert successor.status == "AUTHORIZED" and successor.started_at is None and successor.expires_at is None
    assert not db.scalar(select(m.CandidateConsentRecord).where(m.CandidateConsentRecord.session_id == successor.id))


@pytest.mark.parametrize(
    "denial",
    [
        "candidate",
        "other_tenant",
        "unassigned_panel",
        "assigned_other_job",
        "suspended_company",
        "wrong_application",
        "blank_reason",
        "closed_application",
        "inactive_round",
    ],
)
def test_retry_authorization_boundaries(client, db, user, interview, denial):
    application, round_row, session = interview
    session.status = "FAILED"
    db.commit()
    if denial != "candidate":
        actor = hiring_actor(client, db, interview)
        if denial == "other_tenant":
            organization = m.Organization(name="Other tenant", normalized_name="other tenant")
            db.add(organization)
            db.flush()
            actor.organization_id = organization.id
        elif denial == "unassigned_panel":
            round_row.config = {**round_row.config, "reviewer_user_ids": [user["id"]]}
        elif denial == "assigned_other_job":
            for assignment in db.scalars(select(m.UserRole).where(m.UserRole.user_id == actor.id)).all():
                assignment.scope_type, assignment.scope_id = "job", "another-job"
        elif denial == "suspended_company":
            db.get(m.Organization, actor.organization_id).status = "SUSPENDED"
        elif denial == "closed_application":
            application.status = "WITHDRAWN"
        elif denial == "inactive_round":
            round_row.active = False
        db.commit()
    path = retry_path(application, session, "company")
    if denial == "wrong_application":
        path = path.replace(application.id, "another-application")
    response = client.post(path, json={"reason": "   " if denial == "blank_reason" else "Another attempt"})
    assert response.status_code in {403, 404, 409, 422}, response.text
    assert db.scalar(select(func.count()).select_from(m.InterviewSession)) == 1


@pytest.mark.parametrize("final_decision", ["PASS", "FAIL"])
def test_retry_waits_for_entire_panel_and_respects_failure(client, db, user, interview, final_decision):
    from backend.rbac import assign_role_to_user

    application, round_row, session = interview
    actor = hiring_actor(client, db, interview)
    second = m.User(
        email="second-reviewer@example.com",
        name="Second reviewer",
        password_hash=actor.password_hash,
        account_type="company",
        organization_id=actor.organization_id,
    )
    db.add(second)
    db.flush()
    assign_role_to_user(db, second.id, "company_user", is_primary=True)
    round_row.config = {**round_row.config, "reviewer_user_ids": [actor.id, second.id]}
    session.status = "AWAITING_REVIEW"
    db.commit()
    path = retry_path(application, session, "company").removesuffix("retry") + "review"
    response = client.post(path, json={"decision": "RETRY", "reason": "Need another attempt"})
    assert response.status_code == 200 and response.json()["panel"]["complete"] is False
    assert response.json()["next_session"] is None
    assert db.scalar(select(func.count()).select_from(m.InterviewSession)) == 1
    signed_in = client.post(
        "/api/auth/login", json={"email": second.email, "password": "Retry-reviewer-password-31415!"}
    )
    assert signed_in.status_code == 200, signed_in.text
    client.headers["X-CSRF-Token"] = signed_in.json()["csrf"]
    response = client.post(path, json={"decision": final_decision, "reason": "Second review complete"})
    assert response.status_code == 200, response.text
    assert response.json()["panel"]["complete"] is True
    if final_decision == "PASS":
        assert response.json()["next_session"]["attempt"] == 2
        assert response.json()["application_status"] == "INTERVIEW"
    else:
        assert response.json()["next_session"] is None
        assert response.json()["application_status"] == "REJECTED"


def test_concurrent_hr_requests_create_one_retry(client, db, user, interview):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from fastapi.testclient import TestClient

    from backend.main import app

    application, _, session = interview
    hiring_actor(client, db, interview)
    session.status = "FAILED"
    db.commit()
    path = retry_path(application, session, "company")
    barrier = Barrier(2)

    def request_retry():
        # Separate clients/connections, sharing only the authenticated actor.
        with TestClient(app, raise_server_exceptions=False) as parallel:
            parallel.cookies.update(client.cookies)
            parallel.headers["X-CSRF-Token"] = client.headers["X-CSRF-Token"]
            barrier.wait(timeout=15)
            response = parallel.post(path, json={"reason": "Concurrent HR authorization"})
            return response.status_code, response.text

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: request_retry(), range(2)))
    assert sorted(status for status, _ in results) == [201, 409], results
    db.expire_all()
    sessions = db.scalars(select(m.InterviewSession).order_by(m.InterviewSession.attempt)).all()
    assert [item.attempt for item in sessions] == [1, 2]
    assert sessions[0].id == session.id and sessions[0].status == "FAILED"
    assert (
        db.scalar(
            select(func.count()).select_from(m.InterviewEvent).where(m.InterviewEvent.event == "RETRY_AUTHORIZED")
        )
        == 1
    )


def test_candidate_cannot_read_another_candidates_retry_history(client, db, user, interview):
    application, _, session = interview
    hiring_actor(client, db, interview)
    session.status = "FAILED"
    db.commit()
    assert (
        client.post(retry_path(application, session, "company"), json={"reason": "Authorized retry"}).status_code == 201
    )
    # Even the hiring actor cannot use candidate self-service to access answers.
    response = client.get(f"/api/applications/{application.id}/interviews")
    assert response.status_code == 404


@pytest.mark.parametrize("available", [0, 1, 10])
def test_retry_requires_full_configured_bank_and_excludes_previous_prompts(client, db, user, interview, available):
    from httpx import Cookies

    application, round_row, session = interview
    endpoint, _, _ = start_and_answer(client, application, session)
    cookies, csrf = Cookies(client.cookies), client.headers["X-CSRF-Token"]
    assert (
        client.post(endpoint + "/failure", json={"reason": "Device failure", "recoverable": False}).status_code == 200
    )
    hiring_actor(client, db, interview)
    db.expire_all()
    job = db.get(m.Job, application.job_id)
    category = m.UniversalSubjectCategory(code="retry-testing", name="Retry testing", normalized_name="retry testing")
    question_type = m.QuestionType(code="retry-text", name="Retry text")
    db.add_all([category, question_type])
    db.flush()
    subject = m.UniversalSubject(
        category_id=category.id, code="retry-subject", name="Retry subject", normalized_name="retry subject"
    )
    db.add(subject)
    db.flush()
    db.add(m.UniversalRoleSubjectMapping(role_id=job.universal_role_id, subject_id=subject.id))
    # Even a new bank ID cannot reissue a prior legacy prompt.
    for index, prompt in enumerate(
        ["EXPLAIN YOUR APPROACH"] + [f"Unused question number {n}" for n in range(available)]
    ):
        db.add(
            m.QuestionBank(
                role_id=job.universal_role_id,
                subject_id=subject.id,
                question_type_id=question_type.id,
                difficulty_code="MODERATE",
                experience_level_code="MID_LEVEL",
                status="VALIDATED",
                prompt=prompt,
                fingerprint=f"retry-{index}",
                semantic_fingerprint=f"retry-semantic-{index}",
            )
        )
    round_row.config = {**round_row.config, "question_count": 10, "subjects": ["retry-subject"]}
    db.commit()
    response = client.post(retry_path(application, session, "company"), json={"reason": "Full reassessment required"})
    assert response.status_code == 201, response.text
    successor_id = response.json()["session"]["id"]
    client.cookies, client.headers["X-CSRF-Token"] = cookies, csrf
    new_endpoint = f"/api/applications/{application.id}/interviews/{successor_id}"
    response = client.post(new_endpoint + "/start", json={"consent": True, "ai_disclosure_consent": True})
    db.expire_all()
    if available < 10:
        assert response.status_code == 409, response.text
        assert f"Only {available} unused questions" in response.text and "requires 10" in response.text
        assert "replenish" in response.text
        successor = db.get(m.InterviewSession, successor_id)
        assert successor.status == "AUTHORIZED" and successor.started_at is None and successor.expires_at is None
        for model in (m.InterviewQuestion, m.QuestionUsageHistory, m.CandidateConsentRecord):
            assert not db.scalar(select(model).where(model.session_id == successor_id))
    else:
        assert response.status_code == 200, response.text
        questions = response.json()["questions"]
        assert len(questions) == 10 and len({row["prompt"] for row in questions}) == 10
        assert all(row["prompt"] != "EXPLAIN YOUR APPROACH" for row in questions)
        assert response.json()["evidence"]["assessment"]["question_count"] == 10
        # Reload/resume never picks a different set or consumes more inventory.
        resumed = client.post(new_endpoint + "/start", json={"consent": True, "ai_disclosure_consent": True})
        assert [q["id"] for q in resumed.json()["questions"]] == [q["id"] for q in questions]
        assert (
            db.scalar(
                select(func.count())
                .select_from(m.QuestionUsageHistory)
                .where(m.QuestionUsageHistory.session_id == successor_id)
            )
            == 10
        )


def test_retry_requires_full_legacy_question_set(client, db, user, interview):
    from httpx import Cookies

    application, round_row, session = interview
    endpoint, _, _ = start_and_answer(client, application, session)
    cookies, csrf = Cookies(client.cookies), client.headers["X-CSRF-Token"]
    assert (
        client.post(endpoint + "/failure", json={"reason": "Device failure", "recoverable": False}).status_code == 200
    )
    hiring_actor(client, db, interview)
    round_row.config = {**round_row.config, "question_count": 10, "questions": ["Explain your approach", "नया प्रश्न"]}
    db.commit()
    response = client.post(retry_path(application, session, "company"), json={"reason": "Full retry needed"})
    assert response.status_code == 201, response.text
    successor_id = response.json()["session"]["id"]
    client.cookies, client.headers["X-CSRF-Token"] = cookies, csrf
    response = client.post(
        f"/api/applications/{application.id}/interviews/{successor_id}/start",
        json={"consent": True, "ai_disclosure_consent": True},
    )
    assert response.status_code == 409 and "Only 1 unused questions" in response.text and "requires 10" in response.text
    assert not db.scalar(select(m.InterviewQuestion).where(m.InterviewQuestion.session_id == successor_id))


@pytest.mark.parametrize("denial", ["revoked_membership", "unassigned_recruiter", "other_agency", "company_job"])
def test_agency_retry_authorization_boundaries(client, db, user, interview, denial):
    application, _, session = interview
    actor = hiring_actor(client, db, interview, "agency")
    session.status = "FAILED"
    membership = db.scalar(select(m.AgencyMember).where(m.AgencyMember.user_id == actor.id))
    if denial == "revoked_membership":
        membership.active = False
    elif denial == "unassigned_recruiter":
        membership.role = "RECRUITER"
    elif denial == "other_agency":
        agency = m.Agency(owner_user_id=user["id"], name="Other agency", status="VERIFIED")
        db.add(agency)
        db.flush()
        db.get(m.Job, application.job_id).agency_id = agency.id
    else:
        db.get(m.Job, application.job_id).posting_type = "COMPANY"
    db.commit()
    assert client.post(retry_path(application, session, "agency"), json={"reason": "Another attempt"}).status_code in {
        403,
        404,
    }
    assert db.scalar(select(func.count()).select_from(m.InterviewSession)) == 1
