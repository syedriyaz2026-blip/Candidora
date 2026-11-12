from datetime import timedelta

import pytest
from sqlalchemy import select

from backend import models as m
from backend.candidate_lifecycle import onboarding_progress


def test_profile_work_authorization_saves_and_completes_profile(client, user):
    profile = {
        "full_name": "Journey Candidate",
        "email": "candidate@example.com",
        "designation": "Engineer",
        "summary": "I build reliable APIs",
        "skills": ["Python"],
        "experience": 4,
        "education": "BSc",
        "location": "Bengaluru",
        "work_mode": "Remote",
        "expected_salary": 1000000,
        "notice_days": 0,
        "portfolio": "https://example.test/portfolio",
    }
    assert client.put("/api/profile", json=profile).status_code == 200
    before = client.get("/api/candidate/profile/completeness").json()
    assert before["missing"] == ["Employment eligibility"]
    profile["work_authorization"] = "Authorized to work in India"
    saved = client.put("/api/profile", json=profile)
    assert saved.status_code == 200, saved.text
    assert client.get("/api/profile").json()["work_authorization"] == profile["work_authorization"]
    complete = client.get("/api/candidate/profile/completeness").json()
    assert complete["score"] == 100 and complete["missing"] == []


@pytest.fixture
def journey(db, user, role):
    organization = m.Organization(name="Journey Employer", normalized_name="journey employer", status="ACTIVE")
    db.add(organization)
    company = m.Company(user_id=user["id"], name="Journey Employer", normalized_name="journey employer")
    db.add(company)
    db.flush()
    job = m.Job(
        user_id=user["id"],
        company_id=company.id,
        organization_id=organization.id,
        title="API Engineer",
        company=organization.name,
        description="Build APIs",
        url="https://example.test/job",
        fingerprint="candidate-journey",
        posting_type="COMPANY",
        approval_status="APPROVED",
        lifecycle_status="ACTIVE",
    )
    db.add(job)
    db.flush()
    application = m.Application(user_id=user["id"], job_id=job.id, role_id=role["id"], status="OFFER_ACCEPTED")
    db.add(application)
    db.flush()
    offer = m.Offer(application_id=application.id, created_by_user_id=user["id"], title=job.title, status="ACCEPTED")
    db.add(offer)
    db.flush()
    employee = m.Employee(
        organization_id=organization.id, user_id=user["id"], employee_number="JOURNEY-001", status="ONBOARDING"
    )
    db.add(employee)
    db.flush()
    case = m.OnboardingCase(
        organization_id=organization.id,
        candidate_user_id=user["id"],
        application_id=application.id,
        offer_id=offer.id,
        employee_id=employee.id,
        status="IN_PROGRESS",
        required_items=["LEGAL_NAME", "DECLARATIONS"],
        item_status={"LEGAL_NAME": "NOT_STARTED", "DECLARATIONS": "NOT_STARTED"},
        candidate_data={},
    )
    db.add(case)
    db.commit()
    return case, application, job


def test_onboarding_partial_save_and_explicit_declaration(client, db, journey):
    case, _, _ = journey
    endpoint = f"/api/candidate/onboarding/{case.id}"
    saved = client.put(
        endpoint + "/details", json={"legal_name": "Journey Candidate", "declarations": {"accepted": False}}
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["progress"]["missing"] == ["DECLARATIONS"]
    assert client.post(endpoint + "/submit", json={}).status_code == 422
    # A partial edit must not blank previously saved fields.
    saved = client.put(endpoint + "/details", json={"declarations": {"accepted": True}})
    assert saved.json()["candidate_data"]["legal_name"] == "Journey Candidate"
    assert saved.json()["progress"]["score"] == 100
    listed = client.get("/api/candidate/onboarding").json()["items"][0]
    assert listed["job_title"] == "API Engineer" and listed["company"] == "Journey Employer"
    assert client.post(endpoint + "/submit", json={}).status_code == 200
    for suffix, payload in [
        ("/details", {"legal_name": "Changed after submission"}),
        ("", {"candidate_data": {"legal_name": "Changed"}}),
    ]:
        assert client.put(endpoint + suffix, json=payload).status_code == 409
    assert (
        client.post(
            endpoint + "/documents",
            json={"document_type": "IDENTITY", "file_name": "identity.txt", "base64_data": "dGVzdA=="},
        ).status_code
        == 409
    )


def test_resubmission_requires_changes_and_invalidates_previous_approval(client, db, journey):
    case, _, _ = journey
    case.status = "RESUBMISSION_REQUIRED"
    case.candidate_data = {"legal_name": "Old Name", "declarations": {"accepted": True}}
    case.item_status = {"LEGAL_NAME": "RESUBMISSION_REQUIRED", "DECLARATIONS": "ACCEPTED"}
    db.commit()
    endpoint = f"/api/candidate/onboarding/{case.id}"
    assert client.post(endpoint + "/submit", json={}).status_code == 422
    unchanged = client.put(endpoint + "/details", json={"legal_name": "Old Name"})
    assert unchanged.json()["progress"]["missing"] == ["LEGAL_NAME"]
    for status in ["NOT_STARTED", "ACCEPTED", "UPLOADED"]:
        assert client.put(endpoint, json={"item_status": {"LEGAL_NAME": status}}).status_code == 422
    changed = client.put(
        endpoint + "/details", json={"legal_name": "Corrected Name", "declarations": {"accepted": False}}
    )
    assert changed.status_code == 200
    db.expire_all()
    assert db.get(m.OnboardingCase, case.id).item_status["DECLARATIONS"] == "NOT_STARTED"
    assert changed.json()["progress"]["missing"] == ["DECLARATIONS"]
    assert client.put(endpoint + "/details", json={"declarations": {"accepted": True}}).status_code == 200
    assert client.post(endpoint + "/submit", json={}).status_code == 200


def test_closed_onboarding_and_other_candidate_access(client, db, journey):
    case, _, _ = journey
    case.status = "APPROVED"
    db.commit()
    endpoint = f"/api/candidate/onboarding/{case.id}"
    assert client.put(endpoint + "/details", json={"legal_name": "Changed"}).status_code == 409
    registered = client.post(
        "/api/auth/register",
        json={"name": "Other Candidate", "email": "other-journey@example.com", "password": "Other-password-31415!"},
    )
    client.headers["X-CSRF-Token"] = registered.json()["csrf"]
    assert client.get(endpoint).status_code == 404
    assert client.get("/api/candidate/onboarding").json()["items"] == []


def test_empty_nested_fields_do_not_complete_onboarding():
    case = m.OnboardingCase(
        required_items=["EMERGENCY_CONTACT", "BANK_DETAILS", "DECLARATIONS"],
        item_status={},
        candidate_data={
            "emergency_contact": {"name": " "},
            "bank_details": {"account_last4": ""},
            "declarations": {"accepted": False},
        },
    )
    assert onboarding_progress(case)["completed"] == 0


def test_application_sharing_exposes_recipient_and_clears_deselected_resume(client, db, journey):
    case, application, _ = journey
    metadata = client.get("/api/candidate/applications").json()["items"][0]
    assert metadata["job"]["organization_id"] == case.organization_id
    content = b"Journey Candidate\ncandidate@example.com\n4 years of experience in Python and FastAPI\nSkills\nPython SQL Docker"
    uploaded = client.post("/api/resumes", files={"file": ("cv.txt", content, "text/plain")})
    assert uploaded.status_code == 201, uploaded.text
    payload = {
        "application_id": application.id,
        "target_type": "COMPANY",
        "target_id": case.organization_id,
        "resume_id": uploaded.json()["id"],
        "scope": {"profile": True, "resume": True},
    }
    granted = client.post("/api/candidate/sharing", json=payload)
    assert granted.status_code == 201, granted.text
    payload.update(resume_id=None, scope={"profile": True, "resume": False})
    changed = client.post("/api/candidate/sharing", json=payload)
    assert changed.status_code == 201, changed.text
    assert changed.json()["id"] == granted.json()["id"]
    assert changed.json()["resume_id"] is None
    assert client.post(f"/api/candidate/sharing/{granted.json()['id']}/revoke").status_code == 200
    assert client.get("/api/candidate/sharing").json()["items"][0]["status"] == "REVOKED"


def test_candidate_calendar_sync_requires_provider_evidence(client, db, user, journey, monkeypatch):
    _, application, job = journey
    round_row = m.InterviewRound(job_id=job.id, position=1, name="Conversation", interview_type="HUMAN", config={})
    db.add(round_row)
    db.flush()
    session = m.InterviewSession(
        application_id=application.id, round_id=round_row.id, session_key="journey-calendar", status="AUTHORIZED"
    )
    db.add(session)
    db.add(
        m.Connection(user_id=user["id"], provider="google_calendar", status="CONNECTED", encrypted_secret="test-only")
    )
    db.commit()
    endpoint = f"/api/applications/{application.id}/interviews/{session.id}"
    scheduled = client.post(
        endpoint + "/schedule", json={"scheduled_for": (m.utcnow() + timedelta(days=1)).isoformat() + "Z"}
    )
    assert scheduled.status_code == 200, scheduled.text
    assert client.get(endpoint + "/calendar.ics").status_code == 200
    monkeypatch.setattr("backend.calendar_sync.create_event", lambda *args: {})
    assert client.post(endpoint + "/calendar-sync", json={"provider": "google_calendar"}).status_code == 502
    db.expire_all()
    assert "calendar_sync" not in db.get(m.InterviewSession, session.id).evidence
    assert not db.scalar(
        select(m.InterviewEvent).where(
            m.InterviewEvent.session_id == session.id, m.InterviewEvent.event == "CALENDAR_SYNCED"
        )
    )
    monkeypatch.setattr("backend.calendar_sync.create_event", lambda *args: {"id": "mock-provider-event"})
    synced = client.post(endpoint + "/calendar-sync", json={"provider": "google_calendar"})
    assert synced.json()["event_id"] == "mock-provider-event"
    monkeypatch.setattr("backend.calendar_sync.create_event", lambda *args: pytest.fail("duplicate provider call"))
    assert (
        client.post(endpoint + "/calendar-sync", json={"provider": "google_calendar"}).json()["already_synced"] is True
    )
