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


def setup_company_agency(client, db, candidate):
    company_password = "Operations-company-password-31415!"
    company_response = client.post(
        "/api/auth/register",
        json={
            "email": "operations-company@example.com",
            "name": "Operations Company",
            "password": company_password,
            "account_type": "company",
            "organization_name": "Operations Company Ltd",
        },
    )
    assert company_response.status_code == 201, company_response.text
    client.headers["X-CSRF-Token"] = company_response.json()["csrf"]
    company_user = db.scalar(select(m.User).where(m.User.email == "operations-company@example.com"))
    organization = db.get(m.Organization, company_user.organization_id)
    organization.status = "VERIFIED"

    agency_password = "Operations-agency-password-31415!"
    agency_user = m.User(
        email="operations-agency@example.com",
        name="Operations Agency",
        password_hash=password_hasher.hash(agency_password),
        account_type="agency",
    )
    db.add(agency_user)
    db.flush()
    agency = m.Agency(
        owner_user_id=agency_user.id,
        name="Operations Recruitment",
        status="ACTIVE",
        contact_email=agency_user.email,
    )
    db.add(agency)
    db.flush()
    db.add(m.AgencyMember(agency_id=agency.id, user_id=agency_user.id, role="OWNER", active=True))
    init_rbac(db)
    assign_role_to_user(db, agency_user.id, "agency_admin", is_primary=True)
    db.commit()
    return company_user, company_password, organization, agency, agency_user, agency_password


def test_contract_versions_assignments_pipeline_invoices_and_context_messages(client, db, user, role):
    company_user, company_password, organization, agency, agency_user, agency_password = setup_company_agency(
        client, db, user
    )
    login(client, company_user.email, company_password)
    contract_response = client.post(
        "/api/company/client-contracts",
        json={
            "agency_id": agency.id,
            "title": "Operations contingency contract",
            "contract_type": "contingency",
            "start_date": "2026-11-01T00:00:00+05:30",
            "end_date": "2027-11-30T00:00:00+05:30",
            "fee_type": "FIXED",
            "fixed_placement_fee": 75000,
            "replacement_period_days": 30,
            "payment_terms": "15 days",
        },
    )
    assert contract_response.status_code == 201, contract_response.text
    contract_id = contract_response.json()["id"]
    assert client.post(f"/api/company/client-contracts/{contract_id}/approve").status_code == 200
    revision = client.post(
        f"/api/company/client-contracts/{contract_id}/revision",
        json={"payment_terms": "30 days", "change_note": "Updated finance terms"},
    )
    assert revision.status_code == 200, revision.text
    versions = client.get(f"/api/company/client-contracts/{contract_id}/versions")
    assert versions.status_code == 200
    assert len(versions.json()["items"]) == 2
    assert versions.json()["items"][0]["status"] == "DRAFT"
    assert client.post(f"/api/company/client-contracts/{contract_id}/approve").status_code == 200

    job_response = client.post(
        "/api/company/jobs",
        json={
            "title": "Operations Platform Engineer",
            "company": organization.name,
            "description": "Build reliable Python APIs and hiring platform workflows for this company.",
            "url": "https://operations.example/jobs/platform",
            "hiring_mode": "AGENCY_ONLY",
        },
    )
    assert job_response.status_code == 201, job_response.text
    job = db.get(m.Job, job_response.json()["id"])
    job.lifecycle_status = "ACTIVE"
    job.approval_status = "APPROVED"
    db.commit()
    share = client.post(
        f"/api/company/jobs/{job.id}/agency-shares",
        json={"agency_id": agency.id, "contract_id": contract_id, "max_submissions": 3},
    )
    assert share.status_code == 201, share.text

    login(client, agency_user.email, agency_password)
    assert client.post(f"/api/agency/job-shares/{share.json()['id']}/accept").status_code == 200
    sourced = client.post("/api/agency/candidates", json={"candidate_user_id": user["id"]})
    assert sourced.status_code == 201, sourced.text
    assignment = client.post(
        "/api/agency/assignments",
        json={"recruiter_user_id": agency_user.id, "job_id": job.id, "scope_type": "JOB"},
    )
    assert assignment.status_code == 201, assignment.text
    approved_assignment = client.post(
        f"/api/agency/assignments/{assignment.json()['id']}/decision",
        json={"decision": "APPROVE", "note": "Approved for the platform role"},
    )
    assert approved_assignment.status_code == 200

    request = client.post(
        f"/api/agency/candidates/{sourced.json()['id']}/consent-requests",
        json={"job_id": job.id, "role_id": role["id"]},
    )
    assert request.status_code == 201, request.text
    login(client, user["email"], "Test-password-31415!")
    decision = client.post(
        f"/api/candidate/consent-requests/{request.json()['id']}/decision",
        json={"decision": "APPROVE", "note": "Approved"},
    )
    assert decision.status_code == 200, decision.text
    login(client, agency_user.email, agency_password)
    submission = client.post(
        f"/api/agency/jobs/{job.id}/candidate-submissions",
        json={
            "candidate_user_id": user["id"],
            "role_id": role["id"],
            "candidate_summary": "Strong platform experience",
        },
    )
    assert submission.status_code == 201, submission.text
    application_id = submission.json()["id"]

    login(client, company_user.email, company_password)
    scorecard = client.post(
        f"/api/company/applications/{application_id}/agency-scorecard",
        json={"score": 88, "dimensions": {"quality": 90, "speed": 80}, "feedback": "Strong submission"},
    )
    assert scorecard.status_code == 201, scorecard.text
    pipeline = client.get(f"/api/company/jobs/{job.id}/agency-pipeline")
    assert pipeline.status_code == 200
    assert pipeline.json()["items"][0]["source_type"] == "AGENCY"
    placement = client.post(
        f"/api/company/applications/{application_id}/placement",
        json={"action": "PLACEMENT_CONFIRMED", "joining_date": "2026-11-15T10:00:00+05:30"},
    )
    assert placement.status_code == 200, placement.text
    placement_id = placement.json()["placement"]["id"]

    login(client, agency_user.email, agency_password)
    invoice = client.post(
        f"/api/agency/placements/{placement_id}/invoice",
        json={"tax_rate": 18},
    )
    assert invoice.status_code == 201, invoice.text
    assert invoice.json()["total_amount"] == 88500
    sent = client.post(
        f"/api/agency/invoices/{invoice.json()['id']}/action",
        json={"action": "SEND"},
    )
    assert sent.status_code == 200, sent.text
    reset_invoice = client.post(f"/api/agency/placements/{placement_id}/update", json={"action": "MARK_INVOICE_READY"})
    assert reset_invoice.status_code == 409, reset_invoice.text
    assert client.get("/api/agency/placements").json()["items"][0]["invoice_status"] == "SENT"
    metrics = client.get("/api/agency/metrics?days=30")
    assert metrics.status_code == 200 and metrics.json()["quality_score"] == 88

    login(client, company_user.email, company_password)
    unpaid_refund = client.post(
        f"/api/company/agency-invoices/{invoice.json()['id']}/action", json={"action": "REFUND"}
    )
    assert unpaid_refund.status_code == 409, unpaid_refund.text
    paid = client.post(
        f"/api/company/agency-invoices/{invoice.json()['id']}/action",
        json={"action": "MARK_PAID", "provider": "manual", "provider_invoice_id": "receipt-1"},
    )
    assert paid.status_code == 200, paid.text
    company_applications = client.get("/api/company/applications").json()
    application_view = next(item for item in company_applications if item["id"] == application_id)
    assert application_view["placement"]["invoice_status"] == "PAID"
    assert application_view["submission"]["id"] == placement.json()["submission"]["id"]
    assert "recruiter_notes" not in application_view["submission"]
    assert application_view["candidate_name"] == user["name"]
    assert application_view["job_title"] == job.title

    message = client.post(
        "/api/messages",
        json={
            "recipient_id": user["id"],
            "subject": "Placement follow-up",
            "body": "Please confirm your joining details.",
            "context_type": "APPLICATION",
            "context_id": application_id,
            "attachments": [{"name": "joining-checklist.pdf", "mime_type": "application/pdf", "size": 100}],
        },
    )
    assert message.status_code == 201, message.text
    assert message.json()["context_type"] == "APPLICATION"


def test_expired_message_retention_is_redacted_but_legal_hold_is_preserved(client, db, user):
    from backend import retention

    recipient = m.User(
        email="message-recipient@example.com", name="Recipient", password_hash="x", account_type="candidate"
    )
    db.add(recipient)
    db.flush()
    message = m.InternalMessage(
        sender_id=user["id"],
        recipient_id=recipient.id,
        subject="Expired context",
        body="Sensitive message",
        retention_until=m.utcnow() - timedelta(days=1),
        attachments=[{"name": "secret.pdf", "mime_type": "application/pdf"}],
    )
    db.add(message)
    db.commit()
    redacted = retention.purge_expired_messages(db)
    assert message.id in redacted
    assert message.body.startswith("[message content redacted")
    assert message.attachments == []


def test_scheduler_expires_contract_bound_agency_access(client, db, user, role):
    from scheduler.service import expire_agency_authorizations

    company_user, company_password, organization, agency, agency_user, _ = setup_company_agency(client, db, user)
    login(client, company_user.email, company_password)
    contract = client.post(
        "/api/company/client-contracts",
        json={
            "agency_id": agency.id,
            "title": "Expiring scheduler contract",
            "contract_type": "contingency",
            "start_date": "2026-01-01T00:00:00+05:30",
            "end_date": "2026-12-31T00:00:00+05:30",
            "fee_type": "FIXED",
            "fixed_placement_fee": 1000,
        },
    )
    assert contract.status_code == 201, contract.text
    contract_id = contract.json()["id"]
    assert client.post(f"/api/company/client-contracts/{contract_id}/approve").status_code == 200
    job = client.post(
        "/api/company/jobs",
        json={
            "title": "Scheduler access job",
            "company": organization.name,
            "description": "A sufficiently detailed scheduler test job for access expiry.",
            "url": "https://scheduler.example/jobs/access",
            "hiring_mode": "AGENCY_ONLY",
        },
    )
    assert job.status_code == 201, job.text
    share = client.post(
        f"/api/company/jobs/{job.json()['id']}/agency-shares",
        json={"agency_id": agency.id, "contract_id": contract_id},
    )
    assert share.status_code == 201, share.text
    contract_row = db.get(m.ClientContract, contract_id)
    contract_row.end_date = m.utcnow() - timedelta(minutes=1)
    db.commit()

    result = expire_agency_authorizations(db, m.utcnow())
    db.expire_all()
    assert result == {"contracts_expired": 1, "shares_expired": 1}
    assert db.get(m.ClientContract, contract_id).status == "EXPIRED"
    assert db.get(m.AgencyJobShare, share.json()["id"]).status == "EXPIRED"
    assert expire_agency_authorizations(db, m.utcnow()) == {"contracts_expired": 0, "shares_expired": 0}
