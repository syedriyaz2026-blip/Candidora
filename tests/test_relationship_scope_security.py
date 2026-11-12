from datetime import timedelta

import pytest
from sqlalchemy import func, select

from backend import models as m
from backend.rbac import assign_role_to_user, set_admin_scope


def organization(db, name):
    row = m.Organization(name=name, normalized_name=name.lower())
    db.add(row)
    db.flush()
    return row


@pytest.mark.parametrize("scope", [{"scope_type": "ORGANIZATION"}, {"scope_id": "missing-type"}])
def test_incomplete_scope_is_rejected_without_persisting(client, db, user, scope):
    org = organization(db, "Scoped org")
    db.commit()
    response = client.post(
        "/api/relationships",
        json={
            "subject_type": "CANDIDATE",
            "subject_id": user["id"],
            "relationship_type": "REGISTERED",
            "target_type": "ORGANIZATION",
            "target_id": org.id,
            **scope,
        },
    )
    assert response.status_code == 422, response.text
    assert db.scalar(select(func.count()).select_from(m.EntityRelationship)) == 0


def test_requested_scope_cannot_override_endpoint_tenant(client, db, user):
    first, second = organization(db, "First"), organization(db, "Second")
    db.commit()
    response = client.post(
        "/api/relationships",
        json={
            "subject_type": "CANDIDATE",
            "subject_id": user["id"],
            "relationship_type": "REGISTERED",
            "target_type": "ORGANIZATION",
            "target_id": first.id,
            "scope_type": "ORGANIZATION",
            "scope_id": second.id,
        },
    )
    assert response.status_code == 409, response.text
    assert db.scalar(select(func.count()).select_from(m.EntityRelationship)) == 0


def test_requested_agency_scope_cannot_override_endpoint(client, db, user):
    other = m.User(email="other-agency-owner@example.com", name="Other owner", password_hash="test-only")
    db.add(other)
    db.flush()
    agencies = [m.Agency(name="Agency A", owner_user_id=user["id"]), m.Agency(name="Agency B", owner_user_id=other.id)]
    db.add_all(agencies)
    db.commit()
    response = client.post(
        "/api/relationships",
        json={
            "subject_type": "CANDIDATE",
            "subject_id": user["id"],
            "relationship_type": "REGISTERED",
            "target_type": "AGENCY",
            "target_id": agencies[0].id,
            "scope_type": "AGENCY",
            "scope_id": agencies[1].id,
        },
    )
    assert response.status_code == 409, response.text
    assert db.scalar(select(func.count()).select_from(m.EntityRelationship)) == 0


def test_other_tenants_records_do_not_hide_own_history_at_list_limit(client, db, user):
    own = m.EntityRelationship(
        subject_type="CANDIDATE",
        subject_id=user["id"],
        relationship_type="REGISTERED",
        target_type="ORGANIZATION",
        target_id="own-target",
        created_by_user_id=user["id"],
        created_at=m.utcnow() - timedelta(days=1),
    )
    db.add(own)
    foreign = organization(db, "Foreign busy tenant")
    db.add_all(
        [
            m.EntityRelationship(
                organization_id=foreign.id,
                subject_type="ORGANIZATION",
                subject_id=foreign.id,
                relationship_type="REGISTERED",
                target_type="ORGANIZATION",
                target_id=f"record-{i}",
                created_by_user_id=user["id"],
            )
            for i in range(201)
        ]
    )
    db.commit()
    response = client.get("/api/relationships")
    assert response.status_code == 200, response.text
    assert [item["id"] for item in response.json()["items"]] == [own.id]


def test_provider_endpoint_must_resolve_to_real_organization(client, db, user):
    response = client.post(
        "/api/relationships",
        json={
            "subject_type": "CANDIDATE",
            "subject_id": user["id"],
            "relationship_type": "REGISTERED",
            "target_type": "STAFFING_PROVIDER",
            "target_id": "fabricated-provider",
        },
    )
    assert response.status_code == 404, response.text
    assert db.scalar(select(func.count()).select_from(m.EntityRelationship)) == 0


def test_employee_cannot_browse_or_change_entire_tenant_relationships(client, db, user):
    org = organization(db, "Employee org")
    actor = db.get(m.User, user["id"])
    actor.organization_id = org.id
    assign_role_to_user(db, actor.id, "employee")
    employee = m.Employee(user_id=actor.id, organization_id=org.id, employee_number="EMP-001")
    db.add(employee)
    db.flush()
    own = m.EntityRelationship(
        organization_id=org.id,
        subject_type="EMPLOYEE",
        subject_id=employee.id,
        relationship_type="EMPLOYED_BY",
        target_type="ORGANIZATION",
        target_id=org.id,
        created_by_user_id=actor.id,
    )
    unrelated = m.EntityRelationship(
        organization_id=org.id,
        subject_type="CANDIDATE",
        subject_id="other-candidate",
        relationship_type="REGISTERED",
        target_type="ORGANIZATION",
        target_id=org.id,
        created_by_user_id=actor.id,
    )
    db.add_all([own, unrelated])
    db.commit()
    response = client.get("/api/relationships")
    assert response.status_code == 200, response.text
    assert [item["id"] for item in response.json()["items"]] == [own.id]
    assert client.get("/api/relationships/" + unrelated.id).status_code == 404
    assert (
        client.post("/api/relationships/" + unrelated.id + "/revoke", json={"reason": "Not my record"}).status_code
        == 403
    )


def test_scoped_admin_cannot_read_or_revoke_foreign_relationship(client, db, user):
    permitted, foreign = organization(db, "Permitted"), organization(db, "Foreign")
    assign_role_to_user(db, user["id"], "admin")
    set_admin_scope(db, user["id"], "organization", permitted.id)
    rows = []
    for org in (permitted, foreign):
        row = m.EntityRelationship(
            organization_id=org.id,
            subject_type="ORGANIZATION",
            subject_id=org.id,
            relationship_type="REGISTERED",
            target_type="ORGANIZATION",
            target_id="external-record",
            created_by_user_id=user["id"],
        )
        db.add(row)
        rows.append(row)
    db.commit()
    listed = client.get("/api/relationships")
    assert listed.status_code == 200
    assert [r["id"] for r in listed.json()["items"]] == [rows[0].id]
    assert client.get("/api/relationships/" + rows[1].id).status_code == 404
    rejected = client.post("/api/relationships/" + rows[1].id + "/revoke", json={"reason": "Unauthorized"})
    assert rejected.status_code == 403, rejected.text
    db.refresh(rows[1])
    assert rows[1].status == "ACTIVE"
    allowed = client.post("/api/relationships/" + rows[0].id + "/revoke", json={"reason": "In assigned scope"})
    assert allowed.status_code == 200, allowed.text


def test_role_assigned_elsewhere_does_not_grant_management_in_users_organization(client, db, user):
    own, other = organization(db, "Home organization"), organization(db, "Role organization")
    actor = db.get(m.User, user["id"])
    actor.organization_id = own.id
    assign_role_to_user(db, actor.id, "admin", scope_type="organization", scope_id=other.id)
    row = m.EntityRelationship(
        organization_id=own.id,
        subject_type="ORGANIZATION",
        subject_id=own.id,
        relationship_type="REGISTERED",
        target_type="ORGANIZATION",
        target_id="external-record",
        created_by_user_id=actor.id,
    )
    db.add(row)
    db.commit()
    response = client.get("/api/relationships")
    assert response.status_code == 200
    assert response.json()["items"] == []
    assert client.get("/api/relationships/" + row.id).status_code == 404
    assert (
        client.post("/api/relationships/" + row.id + "/revoke", json={"reason": "Wrong assignment"}).status_code == 403
    )


@pytest.mark.parametrize("target_type", ["JOB", "APPLICATION"])
def test_consent_cannot_be_reused_for_other_job_in_same_tenant(client, db, user, role, target_type):
    org = organization(db, "Hiring org")
    agency = m.Agency(name="Recruitment partner", owner_user_id=user["id"])
    company = m.Company(user_id=user["id"], name="Hiring org", normalized_name="hiring org")
    db.add_all([agency, company])
    db.flush()
    jobs = [
        m.Job(
            user_id=user["id"],
            organization_id=org.id,
            company_id=company.id,
            title=f"Role {n}",
            company="Hiring org",
            description="Role description",
            url=f"https://example.com/jobs/{n}",
            fingerprint=f"consent-job-{n}",
        )
        for n in range(2)
    ]
    db.add_all(jobs)
    db.flush()
    applications = [m.Application(user_id=user["id"], job_id=job.id, role_id=role["id"]) for job in jobs]
    db.add_all(applications)
    db.flush()
    consent = m.CandidateShareConsent(
        candidate_user_id=user["id"],
        application_id=applications[0].id,
        job_id=jobs[0].id,
        target_type="AGENCY",
        target_id=agency.id,
        agency_id=agency.id,
        organization_id=org.id,
        status="GRANTED",
        expires_at=m.utcnow() + timedelta(days=1),
    )
    db.add(consent)
    db.commit()

    def submit(index):
        return client.post(
            "/api/relationships",
            json={
                "subject_type": "CANDIDATE",
                "subject_id": user["id"],
                "relationship_type": "SUBMITTED_TO",
                "target_type": target_type,
                "target_id": (jobs if target_type == "JOB" else applications)[index].id,
                "consent_id": consent.id,
            },
        )

    invalid = submit(1)
    assert invalid.status_code == 409, invalid.text
    assert db.scalar(select(func.count()).select_from(m.EntityRelationship)) == 0
    valid = submit(0)
    assert valid.status_code == 201, valid.text
    assert valid.json()["organization_id"] == org.id
    assert valid.json()["agency_id"] == agency.id
