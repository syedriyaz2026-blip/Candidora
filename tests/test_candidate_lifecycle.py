from sqlalchemy import select

from backend import models as m
from backend.rbac import assign_role_to_user
from backend.security import password_hasher


def test_candidate_lifecycle_consent_and_onboarding_case(client, db):
    registered = client.post(
        "/api/auth/register",
        json={"email": "lifecycle@example.com", "name": "Lifecycle Candidate", "password": "Candidate-password-31415!"},
    )
    assert registered.status_code == 201, registered.text
    client.headers["X-CSRF-Token"] = registered.json()["csrf"]
    candidate = db.scalar(select(m.User).where(m.User.email == "lifecycle@example.com"))

    organization = m.Organization(name="Lifecycle Corp", normalized_name="lifecycle corp", status="ACTIVE")
    db.add(organization)
    db.flush()
    company_user = m.User(
        email="lifecycle-company@example.com",
        name="Lifecycle HR",
        password_hash=password_hasher.hash("Company-password-31415!"),
        account_type="company",
        organization_id=organization.id,
    )
    db.add(company_user)
    db.flush()
    company = m.Company(user_id=company_user.id, name="Lifecycle Corp", normalized_name="lifecycle corp")
    db.add(company)
    db.flush()
    job = m.Job(
        user_id=company_user.id,
        company_id=company.id,
        organization_id=organization.id,
        title="Senior API Engineer",
        company="Lifecycle Corp",
        description="Build secure APIs with Python and FastAPI.",
        url="https://lifecycle.example/jobs/api",
        fingerprint="lifecycle-job",
        posting_type="COMPANY",
        approval_status="APPROVED",
        lifecycle_status="ACTIVE",
    )
    db.add(job)
    db.commit()

    profile = client.put("/api/profile", json={"full_name": "Lifecycle Candidate", "email": "lifecycle@example.com"})
    assert profile.status_code == 200
    assert client.get("/api/candidate/profile/completeness").json()["score"] < 75
    db.expire_all()
    assert db.get(m.User, candidate.id).candidate_status == "PROFILE_INCOMPLETE"

    role = client.post("/api/roles", json={"name": "API Engineer"}).json()
    application = client.post("/api/applications", json={"job_id": job.id, "role_id": role["id"]})
    assert application.status_code == 201, application.text
    application_id = application.json()["id"]
    db.expire_all()
    assert db.get(m.User, candidate.id).candidate_status == "APPLICANT"

    granted = client.post(
        "/api/candidate/sharing",
        json={
            "application_id": application_id,
            "target_type": "COMPANY",
            "target_id": organization.id,
            "scope": {"profile": True, "resume": True},
        },
    )
    assert granted.status_code == 201, granted.text
    assert client.get("/api/candidate/sharing").json()["items"][0]["status"] == "GRANTED"
    revoked = client.post(f"/api/candidate/sharing/{granted.json()['id']}/revoke")
    assert revoked.status_code == 200
    assert client.get("/api/candidate/sharing").json()["items"][0]["status"] == "REVOKED"
    privacy = client.put("/api/candidate/privacy", json={"agency_profile_visible": True, "phone_visible": False})
    assert privacy.status_code == 200 and privacy.json()["agency_profile_visible"] is True
    assert (
        client.put(
            "/api/profile", json={"full_name": "Lifecycle Candidate", "email": "lifecycle@example.com"}
        ).status_code
        == 200
    )
    assert client.get("/api/candidate/privacy").json()["agency_profile_visible"] is True

    application_row = db.get(m.Application, application_id)
    application_row.status = "OFFER"
    candidate.candidate_status = "OFFERED"
    offer = m.Offer(
        application_id=application_id,
        created_by_user_id=company_user.id,
        title="Senior API Engineer",
        salary=1800000,
        currency="INR",
        status="SENT",
    )
    db.add(offer)
    db.commit()

    accepted = client.post(
        f"/api/applications/{application_id}/offer/decision",
        json={"decision": "ACCEPT", "note": "I accept this offer."},
    )
    assert accepted.status_code == 200, accepted.text
    case = client.get("/api/candidate/onboarding").json()["items"][0]
    assert case["status"] == "INVITED"
    onboarding_case = db.get(m.OnboardingCase, case["id"])
    employee = m.Employee(
        organization_id=organization.id,
        user_id=candidate.id,
        employee_number="LIFECYCLE-001",
        status="ONBOARDING",
        source_application_id=application_id,
        source_offer_id=offer.id,
    )
    db.add(employee)
    db.flush()
    onboarding_case.employee_id = employee.id
    db.commit()
    for document_type in ("IDENTITY", "EDUCATION", "EMPLOYMENT"):
        uploaded = client.post(
            f"/api/candidate/onboarding/{case['id']}/documents",
            json={
                "document_type": document_type,
                "file_name": f"{document_type.lower()}.txt",
                "base64_data": "bGlmZWN5Y2xlLWRvY3VtZW50",
            },
        )
        assert uploaded.status_code == 201, uploaded.text
    updated = client.put(
        f"/api/candidate/onboarding/{case['id']}",
        json={
            "candidate_data": {
                "legal_name": "Lifecycle Candidate",
                "email": "lifecycle@example.com",
                "phone": "+919999999999",
                "present_address": "Bengaluru",
                "emergency_contact": {"name": "Parent", "phone": "+918888888888"},
                "bank_details": {"account_last4": "1234"},
                "tax_information": {"pan_last4": "ABCD"},
                "declarations": {"accepted": True},
            }
        },
    )
    assert updated.status_code == 200, updated.text
    submitted = client.post(f"/api/candidate/onboarding/{case['id']}/submit", json={"note": "Ready for HR review"})
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["status"] == "UNDER_REVIEW"
    db.expire_all()
    assert db.scalar(select(m.OnboardingCase).where(m.OnboardingCase.id == case["id"])).status == "UNDER_REVIEW"

    assign_role_to_user(db, candidate.id, "employee", is_primary=True, assigned_by=company_user.id)
    db.commit()
    assert client.get("/api/candidate/lifecycle").status_code == 403
