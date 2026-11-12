import hashlib
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select

from backend import models as m
from backend import schemas as s
from backend.rbac import assign_role_to_user, init_rbac
from backend.security import password_hasher


def test_offer_acceptance_deadline_may_precede_employment_start():
    offer = s.OfferInput(
        title="Platform Engineer",
        start_date=datetime(2027, 1, 15, tzinfo=timezone.utc),
        expires_at=datetime(2026, 12, 15, tzinfo=timezone.utc),
    )

    assert offer.expires_at < offer.start_date


def _public_company_job(db, *, owner, organization, company, suffix, deadline=None):
    row = m.Job(
        user_id=owner.id,
        organization_id=organization.id,
        company_id=company.id,
        title="Python Platform Engineer",
        company=organization.name,
        location="Bengaluru",
        description="Build Python services and reliable distributed systems.",
        url=f"https://employer.example/jobs/{suffix}",
        fingerprint=hashlib.sha256(suffix.encode()).hexdigest(),
        details={"work_mode": "Hybrid"},
        posting_type="COMPANY",
        lifecycle_status="ACTIVE",
        approval_status="APPROVED",
        application_deadline=deadline,
        published_at=m.utcnow(),
    )
    db.add(row)
    db.commit()
    return row


def _company_records(db, suffix="lifecycle"):
    organization = m.Organization(
        name=f"Lifecycle Employer {suffix}",
        normalized_name=f"lifecycle employer {suffix}",
        status="VERIFIED",
        contact_email=f"hr-{suffix}@example.com",
    )
    db.add(organization)
    db.flush()
    owner = m.User(
        email=f"employer-{suffix}@example.com",
        name="Lifecycle Employer",
        password_hash=password_hasher.hash("Employer-password-31415!"),
        account_type="company",
        organization_id=organization.id,
    )
    db.add(owner)
    db.flush()
    init_rbac(db)
    assign_role_to_user(db, owner.id, "company_admin", is_primary=True)
    company = m.Company(
        user_id=owner.id,
        name=organization.name,
        normalized_name=organization.normalized_name,
        location="Bengaluru",
    )
    db.add(company)
    db.flush()
    return organization, owner, company


def test_closed_deadline_is_enforced_by_all_public_job_routes(client, db, user, role):
    organization, owner, company = _company_records(db, "deadline")
    job = _public_company_job(
        db,
        owner=owner,
        organization=organization,
        company=company,
        suffix="closed-deadline",
        deadline=m.utcnow() - timedelta(minutes=1),
    )

    assert client.get(f"/api/public/jobs/{job.id}").status_code == 404
    assert client.get(f"/api/jobs/{job.id}").status_code == 404
    assert client.post("/api/applications", json={"job_id": job.id, "role_id": role["id"]}).status_code == 404


def test_similar_jobs_include_active_company_postings(client, db, user, job_payload):
    personal = client.post("/api/jobs/import", json=job_payload)
    assert personal.status_code == 201
    organization, owner, company = _company_records(db, "similar")
    public_job = _public_company_job(
        db,
        owner=owner,
        organization=organization,
        company=company,
        suffix="similar-company-job",
        deadline=m.utcnow() + timedelta(days=7),
    )

    response = client.get(f"/api/jobs/{personal.json()['id']}/similar")

    assert response.status_code == 200
    assert public_job.id in {item["id"] for item in response.json()}


def test_source_filter_does_not_mix_in_unsourced_public_jobs(client, db, user, job_payload):
    personal = client.post("/api/jobs/import", json=job_payload)
    assert personal.status_code == 201
    organization, owner, company = _company_records(db, "source-filter")
    public_job = _public_company_job(
        db,
        owner=owner,
        organization=organization,
        company=company,
        suffix="unsourced-public-job",
        deadline=m.utcnow() + timedelta(days=7),
    )

    response = client.get("/api/jobs", params={"source_id": job_payload["source_id"]})

    assert response.status_code == 200
    ids = {item["id"] for item in response.json()["items"]}
    assert personal.json()["id"] in ids
    assert public_job.id not in ids


def test_company_owner_job_list_does_not_duplicate_its_public_posting(client, db):
    organization, owner, company = _company_records(db, "owner-list")
    job = _public_company_job(
        db,
        owner=owner,
        organization=organization,
        company=company,
        suffix="owned-public-job",
        deadline=m.utcnow() + timedelta(days=7),
    )
    login = client.post(
        "/api/auth/login",
        json={"email": owner.email, "password": "Employer-password-31415!"},
    )
    assert login.status_code == 200

    response = client.get("/api/jobs")

    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert [item["id"] for item in response.json()["items"]] == [job.id]


def test_candidate_cannot_accept_expired_offer(client, db, user, role, job_payload):
    job = client.post("/api/jobs/import", json=job_payload).json()
    application = client.post("/api/applications", json={"job_id": job["id"], "role_id": role["id"]}).json()
    row = db.get(m.Application, application["id"])
    row.status = "OFFER"
    db.add(
        m.Offer(
            application_id=row.id,
            created_by_user_id=user["id"],
            title="Python Backend Engineer",
            status="SENT",
            expires_at=m.utcnow() - timedelta(minutes=1),
        )
    )
    db.commit()

    response = client.post(
        f"/api/applications/{row.id}/offer/decision",
        json={"decision": "ACCEPT", "note": "I accept this offer."},
    )

    assert response.status_code == 409
    assert "expired" in response.json()["detail"].lower()
    db.refresh(row)
    assert row.status == "OFFER"


def test_company_can_correct_pending_offer_without_duplicate_transition(client, db, user, role):
    organization, owner, company = _company_records(db, "offer")
    job = _public_company_job(
        db,
        owner=owner,
        organization=organization,
        company=company,
        suffix="company-offer",
        deadline=m.utcnow() + timedelta(days=7),
    )
    application = m.Application(
        user_id=user["id"],
        job_id=job.id,
        role_id=role["id"],
        status="INTERVIEW_APPROVED",
    )
    db.add(application)
    db.commit()

    client.post("/api/auth/logout")
    login = client.post(
        "/api/auth/login",
        json={"email": owner.email, "password": "Employer-password-31415!"},
    )
    assert login.status_code == 200
    client.headers["X-CSRF-Token"] = login.json()["csrf"]
    first = client.post(
        f"/api/company/applications/{application.id}/offer",
        json={"title": "Platform Engineer", "currency": "INR", "terms": "Initial terms"},
    )
    second = client.post(
        f"/api/company/applications/{application.id}/offer",
        json={"title": "Platform Engineer", "currency": "INR", "terms": "Corrected terms"},
    )

    assert first.status_code == 201, first.text
    assert second.status_code == 201, second.text
    assert second.json()["offer"]["terms"] == "Corrected terms"
    assert second.json()["offer"]["approval_status"] == "PENDING"
    assert (
        db.scalar(
            select(func.count())
            .select_from(m.ApplicationDecision)
            .where(m.ApplicationDecision.application_id == application.id, m.ApplicationDecision.to_status == "OFFER")
        )
        == 1
    )
    assert (
        db.scalar(
            select(m.Notification).where(
                m.Notification.user_id == user["id"],
                m.Notification.href == f"/applications/{application.id}",
                m.Notification.title == "Offer received",
            )
        )
        is None
    )


def test_company_job_url_change_updates_deduplication_key(client, db):
    organization, owner, _ = _company_records(db, "dedupe")
    db.commit()
    login = client.post(
        "/api/auth/login",
        json={"email": owner.email, "password": "Employer-password-31415!"},
    )
    assert login.status_code == 200
    client.headers["X-CSRF-Token"] = login.json()["csrf"]
    payload = {
        "title": "Platform Engineer",
        "company": organization.name,
        "description": "Build reliable Python APIs and distributed cloud systems.",
        "url": "https://employer.example/jobs/original",
        "location": "Bengaluru",
    }
    created = client.post("/api/company/jobs", json=payload)
    assert created.status_code == 201, created.text
    payload["url"] = "https://employer.example/jobs/updated"
    updated = client.put(f"/api/company/jobs/{created.json()['id']}", json=payload)
    duplicate = client.post("/api/company/jobs", json=payload)

    assert updated.status_code == 200, updated.text
    assert duplicate.status_code == 409
