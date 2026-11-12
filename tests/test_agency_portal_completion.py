from datetime import timedelta

from sqlalchemy import select

from backend import models as m
from backend.rbac import assign_role_to_user, init_rbac
from backend.security import password_hasher


def login(client, email, password):
    client.post("/api/auth/logout")
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    client.headers["X-CSRF-Token"] = response.json()["csrf"]


def test_agency_sourcing_consent_submission_and_company_placement(client, db, user, role):
    company_password = "Completion-company-password-31415!"
    company = client.post(
        "/api/auth/register",
        json={
            "email": "completion-company@example.com",
            "name": "Completion Company",
            "password": company_password,
            "account_type": "company",
            "organization_name": "Completion Company Ltd",
        },
    )
    assert company.status_code == 201, company.text
    client.headers["X-CSRF-Token"] = company.json()["csrf"]
    company_user = db.scalar(select(m.User).where(m.User.email == "completion-company@example.com"))
    organization = db.get(m.Organization, company_user.organization_id)
    organization.status = "VERIFIED"

    agency_password = "Completion-agency-password-31415!"
    agency_user = m.User(
        email="completion-agency@example.com",
        name="Completion Agency",
        password_hash=password_hasher.hash(agency_password),
        account_type="agency",
    )
    db.add(agency_user)
    db.flush()
    agency = m.Agency(
        owner_user_id=agency_user.id,
        name="Completion Recruitment",
        status="ACTIVE",
        contact_email=agency_user.email,
    )
    db.add(agency)
    db.flush()
    db.add(m.AgencyMember(agency_id=agency.id, user_id=agency_user.id, role="OWNER", active=True))
    contract = m.ClientContract(
        client_organization_id=organization.id,
        agency_id=agency.id,
        title="Completion contingency contract",
        contract_type="contingency",
        status="ACTIVE",
        start_date=m.utcnow() - timedelta(days=1),
        end_date=m.utcnow() + timedelta(days=30),
        fee_type="FIXED",
        fixed_placement_fee=50000,
        replacement_period_days=30,
        currency="INR",
    )
    db.add(contract)
    init_rbac(db)
    assign_role_to_user(db, agency_user.id, "agency_admin", is_primary=True)
    db.commit()

    job_response = client.post(
        "/api/company/jobs",
        json={
            "title": "Completion Backend Engineer",
            "company": organization.name,
            "description": "Build reliable Python APIs and distributed systems for the company.",
            "url": "https://completion.example/jobs/backend",
            "hiring_mode": "AGENCY_ONLY",
        },
    )
    assert job_response.status_code == 201, job_response.text
    job_id = job_response.json()["id"]
    job = db.get(m.Job, job_id)
    job.lifecycle_status = "ACTIVE"
    job.approval_status = "APPROVED"
    db.commit()
    share_response = client.post(
        f"/api/company/jobs/{job_id}/agency-shares",
        json={"agency_id": agency.id, "contract_id": contract.id, "max_submissions": 2},
    )
    assert share_response.status_code == 201, share_response.text

    login(client, agency_user.email, agency_password)
    share_id = share_response.json()["id"]
    assert client.post(f"/api/agency/job-shares/{share_id}/accept").status_code == 200
    sourced = client.post(
        "/api/agency/candidates",
        json={"candidate_user_id": user["id"], "source_type": "REFERRAL", "source_detail": "Completion referral"},
    )
    assert sourced.status_code == 201, sourced.text
    candidate_id = sourced.json()["id"]
    assert sourced.json()["candidate"]["email"] is None
    assert sourced.json()["candidate"]["contact_redacted"] is True
    request = client.post(
        f"/api/agency/candidates/{candidate_id}/consent-requests",
        json={
            "job_id": job_id,
            "role_id": role["id"],
            "requested_message": "Please review this representation request.",
        },
    )
    assert request.status_code == 201, request.text
    assert request.json()["candidate"]["email"] is None
    assert request.json()["candidate"]["contact_redacted"] is True
    request_id = request.json()["id"]

    login(client, user["email"], "Test-password-31415!")
    requests = client.get("/api/candidate/consent-requests")
    assert requests.status_code == 200 and requests.json()["items"][0]["status"] == "REQUESTED"
    approved = client.post(
        f"/api/candidate/consent-requests/{request_id}/decision",
        json={"decision": "APPROVE", "note": "I authorize this agency."},
    )
    assert approved.status_code == 200, approved.text

    login(client, agency_user.email, agency_password)
    submitted = client.post(
        f"/api/agency/jobs/{job_id}/candidate-submissions",
        json={
            "candidate_user_id": user["id"],
            "role_id": role["id"],
            "candidate_summary": "Strong backend experience.",
            "salary_expectation": 1200000,
            "notice_period": "30 days",
            "availability": "Immediate",
        },
    )
    assert submitted.status_code == 201, submitted.text
    submission_id = submitted.json()["submission_id"]
    application_id = submitted.json()["id"]
    submissions = client.get("/api/agency/submissions")
    assert submissions.status_code == 200, submissions.text
    visible_candidate = submissions.json()["items"][0]["candidate"]
    assert visible_candidate["email"] == user["email"]
    assert visible_candidate["contact_redacted"] is False
    assert (
        client.post(
            f"/api/agency/applications/{application_id}/offer",
            json={
                "title": "Backend Engineer",
                "salary": 1200000,
                "currency": "INR",
                "terms": "Company approval required.",
            },
        ).status_code
        == 403
    )

    login(client, company_user.email, company_password)
    joining = client.post(
        f"/api/company/applications/{application_id}/placement",
        json={"action": "JOINING_CONFIRMED", "joining_date": "2026-11-15T10:00:00+05:30"},
    )
    assert joining.status_code == 200, joining.text
    placed = client.post(
        f"/api/company/applications/{application_id}/placement",
        json={"action": "PLACEMENT_CONFIRMED"},
    )
    assert placed.status_code == 200, placed.text
    assert placed.json()["fee_status"] == "ELIGIBLE"
    placement = db.scalar(select(m.AgencyPlacement).where(m.AgencyPlacement.submission_id == submission_id))
    assert placement.fee_amount == 50000
    assert placement.replacement_period_end is not None
    login(client, agency_user.email, agency_password)
    invoice_ready = client.post(f"/api/agency/placements/{placement.id}/update", json={"action": "MARK_INVOICE_READY"})
    assert invoice_ready.status_code == 200, invoice_ready.text
    assert invoice_ready.json()["invoice_status"] == "READY"


def test_verification_profile_requires_documents_before_review(client):
    registration = client.post(
        "/api/auth/register",
        json={
            "email": "verification-completion@example.com",
            "name": "Verification Agency",
            "password": "Verification-password-31415!",
            "account_type": "agency",
        },
    )
    assert registration.status_code == 201, registration.text
    client.headers["X-CSRF-Token"] = registration.json()["csrf"]
    response = client.put(
        "/api/agency/verification",
        json={
            "legal_name": "Verification Agency Pvt Ltd",
            "brand_name": "Verification Agency",
            "registration_number": "REG-001",
            "registered_address": "1 Verification Street",
            "contact_email": "verification-completion@example.com",
            "contact_phone": "+919999999999",
            "primary_owner": "Verification Agency",
        },
    )
    assert response.status_code == 200, response.text
    submit = client.post("/api/agency/verification/submit")
    assert submit.status_code == 422
