import base64

from sqlalchemy import select

from backend import models as m
from backend.rbac import assign_role_to_user, init_rbac
from backend.security import password_hasher


def login(client, email, password):
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    client.headers["X-CSRF-Token"] = response.json()["csrf"]


def test_candidate_onboarding_hr_review_documents_and_activation(client, db):
    registered = client.post(
        "/api/auth/register",
        json={
            "email": "hardening-candidate@example.com",
            "name": "Hardening Candidate",
            "password": "Candidate-password-31415!",
        },
    )
    assert registered.status_code == 201, registered.text
    candidate = db.scalar(select(m.User).where(m.User.email == "hardening-candidate@example.com"))

    organization = m.Organization(name="Hardening Corp", normalized_name="hardening corp", status="ACTIVE")
    db.add(organization)
    db.flush()
    hr = m.User(
        email="hardening-hr@example.com",
        name="Hardening HR",
        password_hash=password_hasher.hash("Hardening-hr-password-31415!"),
        account_type="company",
        organization_id=organization.id,
    )
    db.add(hr)
    db.flush()
    init_rbac(db)
    assign_role_to_user(db, hr.id, "company_user", scope_type="organization", scope_id=organization.id, is_primary=True)
    company = m.Company(user_id=hr.id, name="Hardening Corp", normalized_name="hardening corp")
    db.add(company)
    db.flush()
    job = m.Job(
        user_id=hr.id,
        company_id=company.id,
        organization_id=organization.id,
        title="Secure Platform Engineer",
        company="Hardening Corp",
        description="Build secure platform APIs with Python and FastAPI.",
        url="https://hardening.example/jobs/platform",
        fingerprint="hardening-platform-job",
        posting_type="COMPANY",
        approval_status="APPROVED",
        lifecycle_status="ACTIVE",
    )
    role = m.Role(user_id=candidate.id, name="Platform Engineer", enabled=True, config={})
    db.add_all([job, role])
    db.flush()
    application = m.Application(user_id=candidate.id, job_id=job.id, role_id=role.id, status="OFFER")
    db.add(application)
    db.flush()
    offer = m.Offer(application_id=application.id, created_by_user_id=hr.id, title="Platform Engineer", status="SENT")
    db.add(offer)
    employee = m.Employee(
        organization_id=organization.id,
        user_id=candidate.id,
        employee_number="HARDENING-001",
        status="ONBOARDING",
        source_application_id=application.id,
        source_offer_id=offer.id,
    )
    db.add(employee)
    db.flush()
    case = m.OnboardingCase(
        organization_id=organization.id,
        candidate_user_id=candidate.id,
        application_id=application.id,
        offer_id=offer.id,
        employee_id=employee.id,
        required_items=[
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
        ],
        item_status={
            item: "NOT_STARTED"
            for item in [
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
        },
        candidate_data={},
    )
    db.add(case)
    db.commit()

    login(client, candidate.email, "Candidate-password-31415!")
    for document_type in ("IDENTITY", "EDUCATION", "EMPLOYMENT"):
        uploaded = client.post(
            f"/api/candidate/onboarding/{case.id}/documents",
            json={
                "document_type": document_type,
                "file_name": f"{document_type.lower()}.txt",
                "base64_data": base64.b64encode(b"candidate document").decode(),
            },
        )
        assert uploaded.status_code == 201, uploaded.text
    blocked = client.post(
        f"/api/candidate/onboarding/{case.id}/documents",
        json={
            "document_type": "TAX",
            "file_name": "suspicious.txt",
            "base64_data": base64.b64encode(
                b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"
            ).decode(),
        },
    )
    assert blocked.status_code == 422 and "security scanner" in blocked.json()["detail"]
    typed = client.put(
        f"/api/candidate/onboarding/{case.id}/details",
        json={
            "legal_name": "Hardening Candidate",
            "email": candidate.email,
            "phone": "+919999999999",
            "present_address": "Bengaluru",
            "emergency_contact": {"name": "Parent", "phone": "+918888888888"},
            "bank_details": {"account_last4": "1234"},
            "tax_information": {"pan_last4": "ABCD"},
            "declarations": {"accepted": True},
        },
    )
    assert typed.status_code == 200, typed.text
    submitted = client.post(f"/api/candidate/onboarding/{case.id}/submit", json={"note": "Ready for HR"})
    assert submitted.status_code == 200, submitted.text
    document_id = client.get(f"/api/candidate/onboarding/{case.id}").json()["documents"][0]["id"]
    link = client.post(f"/api/candidate/onboarding/{case.id}/documents/{document_id}/download-link")
    assert link.status_code == 200 and client.get(link.json()["url"]).content == b"candidate document"
    withdrawn = client.post(f"/api/candidate/applications/{application.id}/withdraw", json={"note": "Changed plans"})
    assert withdrawn.status_code == 200
    # The test case is restored to the HR-review state so the activation path can be exercised too.
    db.expire_all()
    db.get(m.Application, application.id).status = "OFFER"
    db.commit()

    login(client, hr.email, "Hardening-hr-password-31415!")
    queue = client.get("/api/people/candidate-onboarding")
    assert queue.status_code == 200 and queue.json()["items"][0]["id"] == case.id
    for item in case.required_items:
        reviewed = client.post(
            f"/api/people/candidate-onboarding/{case.id}/items/{item}/review",
            json={"status": "ACCEPTED", "note": "Reviewed and approved."},
        )
        assert reviewed.status_code == 200, reviewed.text
    completed = client.post(
        f"/api/people/employees/{employee.id}/onboarding/complete",
        json={"checklist": {item: True for item in case.required_items}, "note": "Approved for joining"},
    )
    assert completed.status_code == 200, completed.text
    assert completed.json()["status"] == "ACTIVE"


def test_candidate_resume_quality_and_message_controls(client, db):
    candidate_response = client.post(
        "/api/auth/register",
        json={
            "email": "quality-candidate@example.com",
            "name": "Quality Candidate",
            "password": "Candidate-password-31415!",
        },
    )
    assert candidate_response.status_code == 201
    candidate = candidate_response.json()
    client.headers["X-CSRF-Token"] = candidate["csrf"]
    quality = client.get("/api/candidate/resumes/quality")
    assert quality.status_code == 200 and quality.json()["items"] == []
    profile = client.put(
        "/api/profile",
        json={"full_name": "Quality Candidate", "email": "quality-candidate@example.com", "skills": ["Python"]},
    )
    assert profile.status_code == 200
    other = m.User(
        email="quality-recruiter@example.com",
        name="Quality Recruiter",
        password_hash=password_hasher.hash("Recruiter-password-31415!"),
        account_type="company",
    )
    db.add(other)
    db.flush()
    db.add(
        m.InternalMessage(
            sender_id=other.id,
            recipient_id=candidate["user"]["id"],
            thread_id="quality-thread",
            subject="Welcome",
            body="Hello",
        )
    )
    db.commit()
    controlled = client.put(
        f"/api/messages/controls/{other.id}",
        json={"blocked": True},
    )
    assert controlled.status_code == 200 and controlled.json()["blocked"] is True
    blocked = client.post(
        "/api/messages",
        json={"recipient_id": other.id, "subject": "Blocked", "body": "This should not send."},
    )
    assert blocked.status_code == 403
