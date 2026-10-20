from sqlalchemy import select

from backend import models as m
from backend.api.agency import current_agency
from backend.security import agency_membership, password_hasher


def test_agency_review_public_board_and_candidate_application(client, db, monkeypatch):
    agency = client.post(
        "/api/auth/register",
        json={
            "email": "agency@example.com",
            "name": "Trusted Agency",
            "password": "Agency-password-31415!",
            "account_type": "agency",
        },
    )
    assert agency.status_code == 201
    client.headers["X-CSRF-Token"] = agency.json()["csrf"]
    draft = client.post(
        "/api/agency/jobs",
        json={
            "title": "Blocked Until Verified",
            "company": "Client",
            "description": "This listing should not be created before agency verification.",
            "url": "https://agency.example/jobs/blocked",
        },
    )
    assert draft.status_code == 201
    assert client.post(f"/api/agency/jobs/{draft.json()['id']}/submit").status_code == 403
    assert client.get("/api/public/jobs").json()["total"] == 0

    client.post("/api/auth/logout")
    admin_password = "Admin-password-31415!"
    admin = m.User(
        email="super@example.com", name="Super Admin", password_hash=password_hasher.hash(admin_password), is_admin=True
    )
    db.add(admin)
    db.commit()
    login = client.post("/api/auth/login", json={"email": admin.email, "password": admin_password})
    client.headers["X-CSRF-Token"] = login.json()["csrf"]
    verification = client.post(
        f"/api/admin/agencies/{agency.json()['user']['id']}/decision",
        json={"decision": "VERIFIED", "note": "Agency identity verified"},
    )
    assert verification.status_code == 200
    client.post("/api/auth/logout")
    agency_login = client.post(
        "/api/auth/login", json={"email": "agency@example.com", "password": "Agency-password-31415!"}
    )
    client.headers["X-CSRF-Token"] = agency_login.json()["csrf"]
    posting = client.post(
        "/api/agency/jobs",
        json={
            "title": "Senior Python Engineer",
            "company": "Trusted Agency Client",
            "description": "Build reliable Python APIs with FastAPI, SQL and cloud infrastructure.",
            "url": "https://agency.example/jobs/python",
            "location": "Bengaluru",
            "skills": ["Python", "FastAPI"],
        },
    )
    assert posting.status_code == 201, posting.text
    job_id = posting.json()["id"]
    client.post("/api/auth/logout")
    login = client.post("/api/auth/login", json={"email": admin.email, "password": admin_password})
    client.headers["X-CSRF-Token"] = login.json()["csrf"]
    client.post("/api/auth/logout")
    agency_login = client.post(
        "/api/auth/login", json={"email": "agency@example.com", "password": "Agency-password-31415!"}
    )
    client.headers["X-CSRF-Token"] = agency_login.json()["csrf"]
    submitted = client.post(f"/api/agency/jobs/{job_id}/submit")
    assert submitted.status_code == 202
    client.post("/api/auth/logout")
    login = client.post("/api/auth/login", json={"email": admin.email, "password": admin_password})
    client.headers["X-CSRF-Token"] = login.json()["csrf"]
    decision = client.post(
        f"/api/admin/marketplace/jobs/{job_id}/decision",
        json={"decision": "PUBLISHED", "note": "Verified agency listing"},
    )
    assert decision.status_code == 200
    assert client.get("/api/public/jobs").json()["total"] == 1

    client.post("/api/auth/logout")
    candidate = client.post(
        "/api/auth/register",
        json={"email": "candidate-market@example.com", "name": "Candidate", "password": "Candidate-password-31415!"},
    )
    client.headers["X-CSRF-Token"] = candidate.json()["csrf"]
    role = client.post("/api/roles", json={"name": "Python Engineer"}).json()
    assert client.get("/api/jobs").json()["total"] >= 1
    application = client.post("/api/applications", json={"job_id": job_id, "role_id": role["id"]})
    assert application.status_code == 201
    assert application.json()["status"] == "SHORTLISTED"
    application_id = application.json()["id"]
    submitted_application = client.post(f"/api/applications/{application_id}/submit")
    assert submitted_application.status_code == 200
    assert submitted_application.json()["status"] == "SUBMITTED"
    client.post("/api/auth/logout")
    agency_login = client.post(
        "/api/auth/login", json={"email": "agency@example.com", "password": "Agency-password-31415!"}
    )
    client.headers["X-CSRF-Token"] = agency_login.json()["csrf"]
    recruitment_workflow = client.put(
        f"/api/agency/jobs/{job_id}/recruitment-workflow",
        json={
            "stages": [
                {"position": 1, "key": "screening", "name": "Screening", "stage_type": "SCREENING"},
                {"position": 2, "key": "technical", "name": "Technical Interview", "stage_type": "INTERVIEW"},
                {"position": 3, "key": "offer", "name": "Offer", "stage_type": "OFFER"},
            ]
        },
    )
    assert recruitment_workflow.status_code == 200
    technical_id = recruitment_workflow.json()["stages"][1]["id"]
    assert (
        client.post(
            f"/api/agency/applications/{application_id}/stage",
            json={"stage_id": technical_id, "note": "Passed initial screening"},
        ).status_code
        == 200
    )
    workflow = client.put(
        f"/api/agency/jobs/{job_id}/interview-workflow",
        json={
            "rounds": [
                {
                    "position": 1,
                    "name": "Recruiter screen",
                    "interview_type": "RECRUITER_SCREEN",
                    "config": {"human_review": True},
                },
                {
                    "position": 2,
                    "name": "Technical task",
                    "interview_type": "CODING_TASK",
                    "config": {"human_review": True},
                },
            ]
        },
    )
    assert workflow.status_code == 200
    applicants = client.get("/api/agency/applications")
    assert applicants.status_code == 200
    assert applicants.json()[0]["candidate"]["email"] == "candidate-market@example.com"
    assert applicants.json()[0]["match"] is not None
    pipeline = client.get(f"/api/agency/jobs/{job_id}/pipeline")
    assert pipeline.status_code == 200
    assert pipeline.json()["totals"]["SUBMITTED"] == 1
    assert pipeline.json()["stages"]["SUBMITTED"][0]["candidate"]["email"] == "candidate-market@example.com"
    assert pipeline.json()["workflow_stages"]["technical"][0]["stage"]["id"] == technical_id
    reviewed = client.post(
        f"/api/agency/applications/{application_id}/decision",
        json={"status": "INTERVIEW_APPROVED", "reason": "Meets the required backend experience."},
    )
    assert reviewed.status_code == 200
    assert reviewed.json()["decision"] == "INTERVIEW_APPROVED"
    assert client.get("/api/notifications").status_code == 200
    client.post("/api/auth/logout")
    candidate_login = client.post(
        "/api/auth/login", json={"email": "candidate-market@example.com", "password": "Candidate-password-31415!"}
    )
    client.headers["X-CSRF-Token"] = candidate_login.json()["csrf"]
    history = client.get(f"/api/applications/{application_id}")
    assert history.status_code == 200
    assert history.json()["status"] == "INTERVIEW_APPROVED"
    assert history.json()["decisions"][0]["to_status"] == "INTERVIEW_APPROVED"
    assert any(event["status"] == "INTERVIEW_APPROVED" for event in history.json()["events"])
    sessions = client.get(f"/api/applications/{application_id}/interviews")
    assert sessions.status_code == 200 and len(sessions.json()) == 1
    session_id = sessions.json()[0]["id"]
    started = client.post(f"/api/applications/{application_id}/interviews/{session_id}/start")
    assert started.status_code == 200
    assert started.json()["evidence"]["consent"] is False
    progress = client.post(
        f"/api/applications/{application_id}/interviews/{session_id}/progress",
        json={"completed_tasks": ["screen-introduction"], "responses": {"motivation": "Backend systems"}},
    )
    assert progress.status_code == 200
    incomplete = client.post(
        f"/api/applications/{application_id}/interviews/{session_id}/complete",
        json={"idempotency_key": "screen-attempt-1", "evidence": {}, "result": {}},
    )
    assert incomplete.status_code == 422
    completed = client.post(
        f"/api/applications/{application_id}/interviews/{session_id}/complete",
        json={"idempotency_key": "screen-attempt-1", "evidence": {"completed": True}, "result": {}},
    )
    assert completed.status_code == 200 and completed.json()["status"] == "AWAITING_REVIEW"
    assert completed.json()["report"]["objective_summary"]
    assert completed.json()["report"]["ai_provider"] == "not-configured"
    client.post("/api/auth/logout")
    agency_login = client.post(
        "/api/auth/login", json={"email": "agency@example.com", "password": "Agency-password-31415!"}
    )
    client.headers["X-CSRF-Token"] = agency_login.json()["csrf"]
    review = client.post(
        f"/api/agency/interviews/{session_id}/review",
        json={
            "decision": "PASS",
            "reason": "Screen completed successfully",
            "feedback": "Strong communication and relevant experience.",
            "score": 82,
        },
    )
    assert review.status_code == 200 and review.json()["next_session"] is not None
    assert review.json()["report"]["responses"]["motivation"] == "Backend systems"
    detail = client.get(f"/api/agency/interviews/{session_id}")
    assert detail.status_code == 200
    start_event = next(event for event in detail.json()["events"] if event["event"] == "STARTED")
    assert start_event["detail"]["consent"] is False and "readiness" in start_event["detail"]
    client.post("/api/auth/logout")
    candidate_login = client.post(
        "/api/auth/login", json={"email": "candidate-market@example.com", "password": "Candidate-password-31415!"}
    )
    client.headers["X-CSRF-Token"] = candidate_login.json()["csrf"]
    sessions = client.get(f"/api/applications/{application_id}/interviews").json()
    assert len(sessions) == 2 and sessions[1]["round"]["position"] == 2
    progressed = client.get(f"/api/applications/{application_id}")
    assert progressed.json()["status"] == "INTERVIEW"
    assert any(event["status"] == "INTERVIEW" for event in progressed.json()["events"])
    assert sessions[0]["reviews"][0]["score"] == 82
    assert sessions[0]["reviews"][0]["feedback"] == "Strong communication and relevant experience."
    failure = client.post(
        f"/api/applications/{application_id}/interviews/{sessions[1]['id']}/failure",
        json={"reason": "Network interrupted while loading the assessment", "recoverable": True},
    )
    assert failure.status_code == 200 and failure.json()["status"] == "AUTHORIZED"
    client.post("/api/auth/logout")
    agency_login = client.post(
        "/api/auth/login", json={"email": "agency@example.com", "password": "Agency-password-31415!"}
    )
    client.headers["X-CSRF-Token"] = agency_login.json()["csrf"]
    offer_blocked = client.post(
        f"/api/agency/applications/{application_id}/offer",
        json={"title": "Backend Engineer", "salary": 1000000, "currency": "INR", "terms": "Pending final round."},
    )
    assert offer_blocked.status_code == 409
    client.post("/api/auth/logout")
    candidate_login = client.post(
        "/api/auth/login", json={"email": "candidate-market@example.com", "password": "Candidate-password-31415!"}
    )
    client.headers["X-CSRF-Token"] = candidate_login.json()["csrf"]
    scheduled = client.post(
        f"/api/applications/{application_id}/interviews/{sessions[1]['id']}/schedule",
        json={"scheduled_for": "2026-10-06T10:00:00+05:30"},
    )
    assert scheduled.status_code == 200
    client.post("/api/auth/logout")
    agency_login = client.post(
        "/api/auth/login", json={"email": "agency@example.com", "password": "Agency-password-31415!"}
    )
    client.headers["X-CSRF-Token"] = agency_login.json()["csrf"]
    calendar = client.get(f"/api/agency/interviews/{sessions[1]['id']}/calendar.ics")
    assert calendar.status_code == 200 and "BEGIN:VCALENDAR" in calendar.text
    assert (
        client.post(
            f"/api/agency/interviews/{sessions[1]['id']}/calendar-sync", json={"provider": "google_calendar"}
        ).status_code
        == 409
    )
    agency_user = db.scalar(select(m.User).where(m.User.email == "agency@example.com"))
    db.add(
        m.Connection(user_id=agency_user.id, provider="google_calendar", status="CONNECTED", encrypted_secret="fixture")
    )
    db.commit()
    monkeypatch.setattr("backend.calendar_sync.create_event", lambda *args, **kwargs: {"id": "provider-event-1"})
    synced = client.post(
        f"/api/agency/interviews/{sessions[1]['id']}/calendar-sync", json={"provider": "google_calendar"}
    )
    assert synced.status_code == 200 and synced.json()["event_id"] == "provider-event-1"
    repeated = client.post(
        f"/api/agency/interviews/{sessions[1]['id']}/calendar-sync", json={"provider": "google_calendar"}
    )
    assert repeated.status_code == 200 and repeated.json()["already_synced"] is True
    rescheduled = client.post(
        f"/api/agency/interviews/{sessions[1]['id']}/schedule", json={"scheduled_for": "2026-10-07T10:00:00+05:30"}
    )
    assert rescheduled.status_code == 200
    resynced = client.post(
        f"/api/agency/interviews/{sessions[1]['id']}/calendar-sync", json={"provider": "google_calendar"}
    )
    assert resynced.status_code == 200 and resynced.json().get("already_synced") is not True
    client.post("/api/auth/logout")
    candidate_login = client.post(
        "/api/auth/login", json={"email": "candidate-market@example.com", "password": "Candidate-password-31415!"}
    )
    client.headers["X-CSRF-Token"] = candidate_login.json()["csrf"]
    assert client.post(f"/api/applications/{application_id}/interviews/{sessions[1]['id']}/start").status_code == 200
    completed_final = client.post(
        f"/api/applications/{application_id}/interviews/{sessions[1]['id']}/complete",
        json={
            "idempotency_key": "technical-attempt-1",
            "evidence": {"completed": True, "artifact_id": "technical-submission-1"},
            "result": {"score": 91},
        },
    )
    assert completed_final.status_code == 200 and completed_final.json()["status"] == "AWAITING_REVIEW"
    client.post("/api/auth/logout")
    agency_login = client.post(
        "/api/auth/login", json={"email": "agency@example.com", "password": "Agency-password-31415!"}
    )
    client.headers["X-CSRF-Token"] = agency_login.json()["csrf"]
    final_review = client.post(
        f"/api/agency/interviews/{sessions[1]['id']}/review",
        json={
            "decision": "PASS",
            "reason": "Technical assessment passed.",
            "feedback": "Strong implementation and explanation.",
            "score": 91,
        },
    )
    assert final_review.status_code == 200 and final_review.json()["next_session"] is None
    offer = client.post(
        f"/api/agency/applications/{application_id}/offer",
        json={
            "title": "Backend Engineer",
            "salary": 1000000,
            "currency": "INR",
            "terms": "Full-time role with standard benefits.",
        },
    )
    assert offer.status_code == 201 and offer.json()["offer"]["status"] == "SENT"
    client.post("/api/auth/logout")
    candidate_login = client.post(
        "/api/auth/login", json={"email": "candidate-market@example.com", "password": "Candidate-password-31415!"}
    )
    client.headers["X-CSRF-Token"] = candidate_login.json()["csrf"]
    accepted = client.post(
        f"/api/applications/{application_id}/offer/decision", json={"decision": "ACCEPT", "note": "I accept the offer."}
    )
    assert (
        accepted.status_code == 200
        and accepted.json()["status"] == "OFFER_ACCEPTED"
        and accepted.json()["offer"]["status"] == "ACCEPTED"
    )

    client.post("/api/auth/logout")
    agency_login = client.post(
        "/api/auth/login", json={"email": "agency@example.com", "password": "Agency-password-31415!"}
    )
    client.headers["X-CSRF-Token"] = agency_login.json()["csrf"]
    assert (
        client.post(
            f"/api/agency/jobs/{job_id}/status", json={"action": "CLOSE", "note": "Position filled"}
        ).status_code
        == 200
    )
    client.post("/api/auth/logout")
    closed_candidate = client.post(
        "/api/auth/register",
        json={
            "email": "closed-market@example.com",
            "name": "Closed Candidate",
            "password": "Candidate-password-31415!",
        },
    )
    client.headers["X-CSRF-Token"] = closed_candidate.json()["csrf"]
    closed_role = client.post("/api/roles", json={"name": "Python Engineer"}).json()
    assert client.post("/api/applications", json={"job_id": job_id, "role_id": closed_role["id"]}).status_code == 404


def test_role_boundaries_are_enforced_on_direct_api_requests(client, db):
    candidate = client.post(
        "/api/auth/register",
        json={"email": "boundary@example.com", "name": "Boundary Candidate", "password": "Candidate-password-31415!"},
    )
    assert candidate.status_code == 201
    client.headers["X-CSRF-Token"] = candidate.json()["csrf"]
    assert client.get("/api/agency/profile").status_code == 403
    assert client.get("/api/admin/agencies").status_code == 403
    assert (
        client.post("/api/admin/users/does-not-matter/role", json={"account_type": "agency", "note": "no"}).status_code
        == 403
    )

    agency = client.post(
        "/api/auth/register",
        json={
            "email": "boundary-agency@example.com",
            "name": "Boundary Agency",
            "password": "Agency-password-31415!",
            "account_type": "agency",
        },
    )
    assert agency.status_code == 201
    client.headers["X-CSRF-Token"] = agency.json()["csrf"]
    assert client.get("/api/roles").status_code == 403
    assert client.get("/api/jobs").status_code == 403


def test_multiple_agency_memberships_use_deterministic_context(db):
    user = m.User(
        email="multi-agency@example.com",
        name="Multi Agency",
        account_type="agency",
        password_hash=password_hasher.hash("Multi-agency-password-31415!"),
    )
    db.add(user)
    db.flush()
    second_owner = m.User(
        email="second-owner@example.com",
        name="Second Owner",
        account_type="agency",
        password_hash=password_hasher.hash("Second-owner-password-31415!"),
    )
    db.add(second_owner)
    db.flush()
    first = m.Agency(
        owner_user_id=user.id,
        name="First Agency",
        status="VERIFIED",
        contact_email="first@example.com",
    )
    second = m.Agency(
        owner_user_id=second_owner.id,
        name="Second Agency",
        status="VERIFIED",
        contact_email="second@example.com",
    )
    db.add_all([first, second])
    db.flush()
    db.add_all(
        [
            m.AgencyMember(agency_id=first.id, user_id=user.id, role="RECRUITER", active=True),
            m.AgencyMember(agency_id=second.id, user_id=user.id, role="RECRUITER", active=True),
        ]
    )
    db.commit()

    membership = agency_membership(db, user)

    assert membership.agency_id == first.id

    agency, selected = current_agency(db, user)
    assert agency.id == first.id
    assert selected.agency_id == first.id


def test_agency_invitation_is_email_bound_and_single_use(client):
    owner = client.post(
        "/api/auth/register",
        json={
            "email": "owner-invite@example.com",
            "name": "Owner",
            "password": "Owner-password-31415!",
            "account_type": "agency",
        },
    )
    assert owner.status_code == 201
    client.headers["X-CSRF-Token"] = owner.json()["csrf"]
    invitation = client.post(
        "/api/agency/invitations", json={"email": "member-invite@example.com", "role": "RECRUITER"}
    )
    assert invitation.status_code == 201
    token = invitation.json()["token"]
    client.post("/api/auth/logout")
    wrong = client.post(
        "/api/auth/register",
        json={
            "email": "wrong-invite@example.com",
            "name": "Wrong",
            "password": "Wrong-password-31415!",
            "account_type": "agency",
        },
    )
    client.headers["X-CSRF-Token"] = wrong.json()["csrf"]
    assert client.post(f"/api/agency/invitations/{token}/accept").status_code == 403
    client.post("/api/auth/logout")
    member = client.post(
        "/api/auth/register",
        json={
            "email": "member-invite@example.com",
            "name": "Member",
            "password": "Member-password-31415!",
            "account_type": "agency",
        },
    )
    client.headers["X-CSRF-Token"] = member.json()["csrf"]
    assert client.post(f"/api/agency/invitations/{token}/accept").status_code == 200
    assert client.post(f"/api/agency/invitations/{token}/accept").status_code == 409
