from sqlalchemy import select

from backend import models as m


def test_verified_company_can_create_owned_job(client, db):
    registered = client.post(
        "/api/auth/register",
        json={
            "email": "employer@example.com",
            "name": "Example Employer",
            "password": "Employer-password-31415!",
            "account_type": "company",
            "organization_name": "Example Employer Ltd",
            "organization_contact_email": "hr@example.com",
        },
    )
    assert registered.status_code == 201
    client.headers["X-CSRF-Token"] = registered.json()["csrf"]

    user = db.scalar(select(m.User).where(m.User.email == "employer@example.com"))
    organization = db.get(m.Organization, user.organization_id)
    organization.status = "VERIFIED"
    db.commit()

    response = client.post(
        "/api/company/jobs",
        json={
            "title": "Senior Platform Engineer",
            "company": "Example Employer Ltd",
            "description": "Build reliable Python APIs and distributed systems with cloud infrastructure.",
            "url": "https://example-employer.test/jobs/platform-engineer",
            "location": "Bengaluru",
            "mandatory_skills": ["Python", "FastAPI"],
            "preferred_skills": ["AWS"],
            "experience_min": 4,
            "experience_max": 8,
            "salary_min": 1800000,
            "salary_max": 3000000,
            "vacancies": 2,
            "submit_for_review": True,
        },
    )
    assert response.status_code == 201, response.text
    assert response.json()["posting_type"] == "COMPANY"
    assert response.json()["lifecycle_status"] == "PENDING_REVIEW"

    job = db.get(m.Job, response.json()["id"])
    assert job.user_id == user.id
    assert job.agency_id is None
    assert job.company_id is not None


def test_agency_can_post_for_company_only_after_contract_approval(client, db):
    company = client.post(
        "/api/auth/register",
        json={
            "email": "client-owner@example.com",
            "name": "Client Owner",
            "password": "Client-password-31415!",
            "account_type": "company",
            "organization_name": "Client Company",
            "organization_contact_email": "owner@client.example.com",
        },
    )
    assert company.status_code == 201
    company_user = db.scalar(select(m.User).where(m.User.email == "client-owner@example.com"))
    organization = db.get(m.Organization, company_user.organization_id)
    organization.status = "VERIFIED"
    db.commit()

    client.post("/api/auth/logout")
    agency = client.post(
        "/api/auth/register",
        json={
            "email": "posting-agency@example.com",
            "name": "Posting Agency",
            "password": "Agency-password-31415!",
            "account_type": "agency",
        },
    )
    assert agency.status_code == 201
    agency_id = agency.json()["user"]["id"]
    agency_row = db.scalar(select(m.Agency).where(m.Agency.owner_user_id == agency_id))
    agency_row.status = "VERIFIED"
    db.commit()
    client.headers["X-CSRF-Token"] = agency.json()["csrf"]

    contract = client.post(
        "/api/agency/client-contracts",
        json={
            "client_organization_id": organization.id,
            "title": "Contingent recruiting agreement",
            "contract_type": "contingency",
            "start_date": "2026-10-20T09:00:00+05:30",
        },
    )
    assert contract.status_code == 201
    assert contract.json()["status"] == "DRAFT"

    client.post("/api/auth/logout")
    company_login = client.post(
        "/api/auth/login", json={"email": "client-owner@example.com", "password": "Client-password-31415!"}
    )
    client.headers["X-CSRF-Token"] = company_login.json()["csrf"]
    approved = client.post(f"/api/company/client-contracts/{contract.json()['id']}/approve")
    assert approved.status_code == 200

    client.post("/api/auth/logout")
    agency_login = client.post(
        "/api/auth/login", json={"email": "posting-agency@example.com", "password": "Agency-password-31415!"}
    )
    client.headers["X-CSRF-Token"] = agency_login.json()["csrf"]
    revision = client.post(
        f"/api/agency/client-contracts/{contract.json()['id']}/revision",
        json={"payment_terms": "45 days", "replacement_period_days": 120},
    )
    assert revision.status_code == 200 and revision.json()["status"] == "DRAFT"
    assert revision.json()["approval_history"][-1]["status"] == "REVISION_DRAFT"
    client.post("/api/auth/logout")
    company_login = client.post(
        "/api/auth/login", json={"email": "client-owner@example.com", "password": "Client-password-31415!"}
    )
    client.headers["X-CSRF-Token"] = company_login.json()["csrf"]
    assert client.post(f"/api/company/client-contracts/{contract.json()['id']}/approve").status_code == 200
    client.post("/api/auth/logout")
    agency_login = client.post(
        "/api/auth/login", json={"email": "posting-agency@example.com", "password": "Agency-password-31415!"}
    )
    client.headers["X-CSRF-Token"] = agency_login.json()["csrf"]
    posting = client.post(
        "/api/agency/jobs",
        json={
            "title": "Client Backend Engineer",
            "company": "Client Company",
            "description": "Build reliable Python APIs and cloud services for the client company.",
            "url": "https://agency.test/jobs/client-backend",
            "client_organization_id": organization.id,
        },
    )
    assert posting.status_code == 201, posting.text
    assert posting.json()["organization_id"] == organization.id
