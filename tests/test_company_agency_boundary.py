from datetime import timedelta

from sqlalchemy import select

from backend import models as m
from backend.rbac import assign_role_to_user, init_rbac
from backend.security import password_hasher


def _login(client, email, password):
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    client.headers["X-CSRF-Token"] = response.json()["csrf"]


def _agency_and_contract(db, organization):
    agency_owner = m.User(
        email="boundary-agency@example.com",
        name="Boundary Agency",
        password_hash=password_hasher.hash("Boundary-agency-password-31415!"),
        account_type="agency",
    )
    db.add(agency_owner)
    db.flush()
    agency = m.Agency(
        owner_user_id=agency_owner.id,
        name="Boundary Agency",
        status="VERIFIED",
        contact_email=agency_owner.email,
    )
    db.add(agency)
    db.flush()
    db.add(m.AgencyMember(agency_id=agency.id, user_id=agency_owner.id, role="OWNER", active=True))
    contract = m.ClientContract(
        client_organization_id=organization.id,
        agency_id=agency.id,
        title="Boundary search agreement",
        contract_type="contingency",
        status="ACTIVE",
        start_date=m.utcnow() - timedelta(days=1),
        end_date=m.utcnow() + timedelta(days=30),
        terms="Candidate introduction fee applies.",
    )
    db.add(contract)
    db.flush()
    init_rbac(db)
    assign_role_to_user(db, agency_owner.id, "agency_admin", is_primary=True)
    return agency_owner, agency, contract


def test_company_job_share_requires_contract_and_agency_acceptance(client, db):
    registration = client.post(
        "/api/auth/register",
        json={
            "email": "boundary-company@example.com",
            "name": "Boundary Company",
            "password": "Boundary-company-password-31415!",
            "account_type": "company",
            "organization_name": "Boundary Company Ltd",
        },
    )
    assert registration.status_code == 201, registration.text
    client.headers["X-CSRF-Token"] = registration.json()["csrf"]
    company_user = db.scalar(select(m.User).where(m.User.email == "boundary-company@example.com"))
    organization = db.get(m.Organization, company_user.organization_id)
    organization.status = "VERIFIED"
    agency_owner, agency, contract = _agency_and_contract(db, organization)
    db.commit()

    job = client.post(
        "/api/company/jobs",
        json={
            "title": "Boundary Platform Engineer",
            "company": organization.name,
            "description": "Build reliable Python APIs and distributed systems for the company.",
            "url": "https://boundary.example/jobs/platform",
            "hiring_mode": "AGENCY_ONLY",
        },
    )
    assert job.status_code == 201, job.text
    job_id = job.json()["id"]

    share = client.post(
        f"/api/company/jobs/{job_id}/agency-shares",
        json={"agency_id": agency.id, "contract_id": contract.id, "max_submissions": 1},
    )
    assert share.status_code == 201, share.text
    assert share.json()["status"] == "PENDING"

    client.post("/api/auth/logout")
    _login(client, agency_owner.email, "Boundary-agency-password-31415!")
    invitations = client.get("/api/agency/job-shares")
    assert invitations.status_code == 200, invitations.text
    assert [(item["id"], item["status"]) for item in invitations.json()["items"]] == [(share.json()["id"], "PENDING")]
    accepted = client.post(f"/api/agency/job-shares/{share.json()['id']}/accept")
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["status"] == "ACTIVE"
    contract.start_date = m.utcnow() + timedelta(days=1)
    db.commit()
    assert client.get("/api/agency/job-shares").json()["items"] == []
    assert client.get("/api/agency/jobs").json()["items"] == []


def test_agency_submission_requires_candidate_consent_and_preserves_company_ownership(client, db, user, role):
    company_user = db.get(m.User, user["id"])
    organization = m.Organization(
        name="Submission Company",
        normalized_name="submission company",
        status="VERIFIED",
        contact_email="submission-company@example.com",
    )
    db.add(organization)
    db.flush()
    company_user.account_type = "company"
    company_user.organization_id = organization.id
    company_user.email = "submission-company@example.com"
    company_user.password_hash = password_hasher.hash("Submission-company-password-31415!")
    init_rbac(db)
    assign_role_to_user(db, company_user.id, "company_admin", is_primary=True)
    agency_owner, agency, contract = _agency_and_contract(db, organization)
    db.commit()
    _login(client, company_user.email, "Submission-company-password-31415!")

    created = client.post(
        "/api/company/jobs",
        json={
            "title": "Consent-bound Recruiter",
            "company": organization.name,
            "description": "Build reliable Python APIs and distributed systems for the company.",
            "url": "https://submission.example/jobs/recruiter",
            "hiring_mode": "DIRECT_AND_AGENCY",
        },
    )
    assert created.status_code == 201, created.text
    job_id = created.json()["id"]
    share = client.post(
        f"/api/company/jobs/{job_id}/agency-shares",
        json={"agency_id": agency.id, "contract_id": contract.id},
    )
    assert share.status_code == 201, share.text
    client.post("/api/auth/logout")
    _login(client, agency_owner.email, "Boundary-agency-password-31415!")
    assert client.post(f"/api/agency/job-shares/{share.json()['id']}/accept").status_code == 200

    candidate = db.get(m.User, user["id"])
    candidate.account_type = "candidate"
    candidate.organization_id = None
    candidate.email = "candidate-boundary@example.com"
    candidate.password_hash = password_hasher.hash("Candidate-boundary-password-31415!")
    db.commit()
    client.post("/api/auth/logout")
    _login(client, candidate.email, "Candidate-boundary-password-31415!")
    consent = client.post(
        f"/api/jobs/{job_id}/agency-consent",
        json={"agency_id": agency.id, "role_id": role["id"], "scope": {"resume": True}},
    )
    assert consent.status_code == 201, consent.text

    client.post("/api/auth/logout")
    _login(client, agency_owner.email, "Boundary-agency-password-31415!")
    submitted = client.post(
        f"/api/agency/jobs/{job_id}/candidate-submissions",
        json={"candidate_user_id": candidate.id, "role_id": role["id"], "note": "Consent recorded."},
    )
    assert submitted.status_code == 201, submitted.text
    assert submitted.json()["current_owner"] == "company"
    assert submitted.json()["source_type"] == "AGENCY"
    edges = db.scalars(
        select(m.EntityRelationship).where(m.EntityRelationship.source_id == submitted.json()["submission_id"])
    ).all()
    assert {edge.relationship_type for edge in edges} == {
        "REPRESENTED_BY",
        "SUBMITTED_TO",
        "RECEIVED_BY",
    }
    contract_edge = db.scalar(
        select(m.EntityRelationship).where(
            m.EntityRelationship.subject_type == "AGENCY",
            m.EntityRelationship.subject_id == agency.id,
            m.EntityRelationship.relationship_type == "CONTRACTED_WITH",
            m.EntityRelationship.target_id == organization.id,
        )
    )
    assert contract_edge and contract_edge.source_id == contract.id
    duplicate = client.post(
        f"/api/agency/jobs/{job_id}/candidate-submissions",
        json={"candidate_user_id": candidate.id, "role_id": role["id"]},
    )
    assert duplicate.status_code == 409
