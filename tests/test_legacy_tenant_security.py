"""Negative regressions for legacy tenant boundaries, using real session/CSRF checks."""

from http.cookies import SimpleCookie

import pytest
from fastapi import Response
from sqlalchemy import func, select

from backend import models as m
from backend.rbac import assign_role_to_user, remove_role_from_user, set_admin_scope
from backend.security import make_session


def sign_in(client, db, actor):
    response = Response()
    session = make_session(db, actor, response)
    db.commit()
    cookies = SimpleCookie(response.headers["set-cookie"])
    client.cookies.clear()
    client.cookies.set("jobagent_session", cookies["jobagent_session"].value)
    client.headers["X-CSRF-Token"] = session.csrf


@pytest.fixture
def tenant_records(client, db):
    orgs = [m.Organization(name=name, normalized_name=name, status="ACTIVE") for name in ("alpha", "beta")]
    db.add_all(orgs)
    db.flush()
    actors = []
    for index, org in enumerate(orgs):
        actor = m.User(
            name=f"Company {index}",
            email=f"company{index}@example.com",
            password_hash="unused",
            account_type="company",
            organization_id=org.id,
        )
        db.add(actor)
        db.flush()
        assign_role_to_user(db, actor.id, "company_user", is_primary=True)
        actors.append(actor)
    candidate = m.User(name="Applicant", email="applicant@example.com", password_hash="unused")
    db.add(candidate)
    db.flush()
    assign_role_to_user(db, candidate.id, "candidate", is_primary=True)
    role = m.Role(user_id=candidate.id, name="Engineer", config={})
    db.add(role)
    db.flush()
    jobs, applications, employees, approvals = [], [], [], []
    for index, (actor, org) in enumerate(zip(actors, orgs, strict=True)):
        company = m.Company(user_id=actor.id, name=org.name, normalized_name=org.name)
        db.add(company)
        db.flush()
        job = m.Job(
            user_id=actor.id,
            company_id=company.id,
            organization_id=org.id,
            posting_type="COMPANY",
            title=f"Private role {index}",
            company=org.name,
            description=f"Confidential description {index}",
            url=f"https://example.com/job/{index}",
            fingerprint=str(index),
            lifecycle_status="DRAFT",
        )
        employee = m.Employee(
            user_id=actor.id, organization_id=org.id, employee_number=f"EMP{index}", status="ONBOARDING"
        )
        db.add_all([job, employee])
        db.flush()
        application = m.Application(
            user_id=candidate.id, job_id=job.id, role_id=role.id, evidence=f"Private applicant evidence {index}"
        )
        approval = m.ApprovalRequest(
            organization_id=org.id,
            requester_id=candidate.id,
            request_type="EMPLOYEE_CONFIRMATION",
            target_type="EMPLOYEE_CONFIRMATION",
            target_id=employee.id,
            reason=f"Confidential confirmation {index}",
            payload={"recommendation": "CONFIRM"},
        )
        db.add_all([application, approval])
        jobs.append(job)
        applications.append(application)
        employees.append(employee)
        approvals.append(approval)
    db.commit()
    return {
        "orgs": orgs,
        "actors": actors,
        "candidate": candidate,
        "jobs": jobs,
        "applications": applications,
        "employees": employees,
        "approvals": approvals,
    }


def test_transferred_job_author_cannot_list_the_former_organizations_jobs(client, db, tenant_records):
    records = tenant_records
    actor = records["actors"][0]
    sign_in(client, db, actor)
    before = client.get("/api/company/jobs")
    assert before.status_code == 200
    assert [row["id"] for row in before.json()["items"]] == [records["jobs"][0].id]
    actor.organization_id = records["orgs"][1].id
    db.commit()
    response = client.get("/api/company/jobs")
    assert response.status_code == 200
    assert {row["id"] for row in response.json()["items"]} == {records["jobs"][1].id}
    assert "Confidential description 0" not in response.text


def test_approval_lists_reject_permission_granted_only_for_another_organization(client, db, tenant_records):
    actor = tenant_records["actors"][0]
    remove_role_from_user(db, actor.id, "company_user")
    assign_role_to_user(db, actor.id, "company_user", "organization", tenant_records["orgs"][1].id, is_primary=True)
    db.commit()
    sign_in(client, db, actor)
    assert client.get("/api/hr/approvals").status_code == 403


def test_approval_mutations_reject_foreign_permission_without_side_effects(client, db, tenant_records):
    actor = tenant_records["actors"][0]
    approval = tenant_records["approvals"][0]
    employee = tenant_records["employees"][0]
    remove_role_from_user(db, actor.id, "company_user")
    assign_role_to_user(db, actor.id, "company_user", "organization", tenant_records["orgs"][1].id, is_primary=True)
    db.commit()
    sign_in(client, db, actor)
    audit_count = db.scalar(select(func.count()).select_from(m.Audit))
    response = client.patch(f"/api/hr/approvals/{approval.id}", json={"decision": "APPROVED", "note": "Denied scope"})
    assert response.status_code == 403
    db.expire_all()
    assert db.get(m.ApprovalRequest, approval.id).status == "PENDING"
    assert db.get(m.Employee, employee.id).status == "ONBOARDING"
    assert db.scalar(select(func.count()).select_from(m.Audit)) == audit_count


def test_valid_organization_approval_grant_and_foreign_record_denial(client, db, tenant_records):
    actor = tenant_records["actors"][0]
    remove_role_from_user(db, actor.id, "company_user")
    assign_role_to_user(db, actor.id, "company_user", "organization", actor.organization_id, is_primary=True)
    db.commit()
    sign_in(client, db, actor)
    own, foreign = tenant_records["approvals"]
    response = client.get("/api/hr/approvals")
    assert response.status_code == 200
    assert [row["id"] for row in response.json()["items"]] == [own.id]
    assert client.patch(f"/api/hr/approvals/{foreign.id}", json={"decision": "APPROVED"}).status_code == 404
    assert client.patch(f"/api/hr/approvals/{own.id}", json={"decision": "APPROVED"}).status_code == 200
    db.expire_all()
    assert db.get(m.Employee, tenant_records["employees"][0].id).status == "ACTIVE"
    assert db.get(m.Employee, tenant_records["employees"][1].id).status == "ONBOARDING"
    audit = db.scalar(select(m.Audit).where(m.Audit.action == "approval.decided", m.Audit.target_id == own.id))
    assert audit is not None and audit.detail["resource_id"] == own.target_id


def test_organization_legacy_reads_ignore_spoofed_tenant_queries(client, db, tenant_records):
    actor = tenant_records["actors"][0]
    sign_in(client, db, actor)
    own, foreign = tenant_records["orgs"]
    for path in ("/api/hr/company/list", "/api/hr/company/details", "/api/hr/organization", "/api/hr/lookup-values"):
        response = client.get(path, params={"organization_id": foreign.id, "company_id": 999})
        assert response.status_code == 200, response.text
        assert foreign.id not in response.text
        assert own.id in response.text
    for path in ("/api/people/employees/paged", "/api/people/onboarding"):
        response = client.get(path)
        assert response.status_code == 200
        assert tenant_records["employees"][1].id not in response.text
    assert client.get(f"/api/people/employees/{tenant_records['employees'][1].id}/insurance").status_code == 404


def test_admin_application_reads_respect_legacy_organization_scope(client, db, tenant_records):
    candidate = tenant_records["candidate"]
    admin = m.User(name="Scoped admin", email="scoped-admin@example.com", password_hash="unused")
    db.add(admin)
    db.flush()
    assign_role_to_user(db, admin.id, "admin", is_primary=True)
    set_admin_scope(db, admin.id, "organization", tenant_records["orgs"][0].id)
    db.commit()
    sign_in(client, db, admin)
    own, foreign = tenant_records["applications"]
    assert client.get(f"/api/applications/{own.id}").status_code == 200
    response = client.get(f"/api/applications/{foreign.id}")
    assert response.status_code == 404
    assert candidate.email not in response.text and "Private applicant evidence" not in response.text


@pytest.mark.parametrize("scope_type", ["organization", "job", "assigned_job"])
def test_explicit_admin_application_grant_cannot_be_broadened_by_other_roles_or_scopes(
    client,
    db,
    tenant_records,
    scope_type,
):
    admin = m.User(name="Explicit admin", email="explicit-admin@example.com", password_hash="unused")
    db.add(admin)
    db.flush()
    target = tenant_records["orgs"][0] if scope_type == "organization" else tenant_records["jobs"][0]
    assign_role_to_user(db, admin.id, "admin", scope_type, target.id, is_primary=True)
    assign_role_to_user(db, admin.id, "candidate")
    set_admin_scope(db, admin.id, "organization", tenant_records["orgs"][1].id)
    db.commit()
    sign_in(client, db, admin)
    own, foreign = tenant_records["applications"]
    assert client.get(f"/api/applications/{own.id}").status_code == 200
    assert client.get(f"/api/applications/{foreign.id}").status_code == 404


def test_admin_agency_scope_and_revocation_do_not_grant_other_agency_access(client, db, tenant_records):
    agencies = [
        m.Agency(owner_user_id=actor.id, name=f"Agency {index}", status="VERIFIED")
        for index, actor in enumerate(tenant_records["actors"])
    ]
    db.add_all(agencies)
    db.flush()
    for job, agency in zip(tenant_records["jobs"], agencies, strict=True):
        job.agency_id = agency.id
    admin = m.User(name="Agency-scoped admin", email="agency-admin-scope@example.com", password_hash="unused")
    db.add(admin)
    db.flush()
    assign_role_to_user(db, admin.id, "admin", is_primary=True)
    scope = set_admin_scope(db, admin.id, "agency", agencies[0].id)
    db.commit()
    sign_in(client, db, admin)
    own, foreign = tenant_records["applications"]
    assert client.get(f"/api/applications/{own.id}").status_code == 200
    assert client.get(f"/api/applications/{foreign.id}").status_code == 404
    db.delete(scope)
    db.commit()
    assert client.get(f"/api/applications/{own.id}").status_code == 404
    assign_role_to_user(db, admin.id, "admin", "agency", agencies[0].id)
    db.commit()
    assert client.get(f"/api/applications/{own.id}").status_code == 200
    assert client.get(f"/api/applications/{foreign.id}").status_code == 404


def test_admin_role_without_scope_does_not_grant_application_reads_but_owner_and_super_still_work(
    client,
    db,
    tenant_records,
):
    admin = m.User(name="Unscoped admin", email="unscoped-admin@example.com", password_hash="unused")
    db.add(admin)
    db.flush()
    assign_role_to_user(db, admin.id, "admin", is_primary=True)
    db.commit()
    sign_in(client, db, admin)
    for application in tenant_records["applications"]:
        assert client.get(f"/api/applications/{application.id}").status_code == 404
    sign_in(client, db, tenant_records["candidate"])
    for application in tenant_records["applications"]:
        assert client.get(f"/api/applications/{application.id}").status_code == 200
    assign_role_to_user(db, admin.id, "super_admin", is_primary=True)
    db.commit()
    sign_in(client, db, admin)
    for application in tenant_records["applications"]:
        assert client.get(f"/api/applications/{application.id}").status_code == 200


def test_admin_needs_application_permission_on_the_actual_admin_grant(client, db, tenant_records):
    admin = m.User(
        name="Revoked application permission", email="revoked-permission@example.com", password_hash="unused"
    )
    db.add(admin)
    db.flush()
    grant = assign_role_to_user(db, admin.id, "admin", "organization", tenant_records["orgs"][0].id, is_primary=True)
    assign_role_to_user(db, admin.id, "candidate")
    permission_id = db.scalar(select(m.Permission.id).where(m.Permission.name == "applications.read"))
    permission = db.scalar(
        select(m.RolePermission).where(
            m.RolePermission.role_id == grant.role_id,
            m.RolePermission.permission_id == permission_id,
        )
    )
    db.delete(permission)
    db.commit()
    sign_in(client, db, admin)
    assert client.get(f"/api/applications/{tenant_records['applications'][0].id}").status_code == 404
