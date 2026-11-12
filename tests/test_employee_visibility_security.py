"""Employee-sensitive reads must bind visibility to the role granting access."""

import pytest
from sqlalchemy import select

from backend import models as m
from backend.hr_access import employee_scope_predicate
from backend.rbac import assign_role_to_user, remove_role_from_user
from tests.test_legacy_tenant_security import sign_in

SENSITIVE_READS = ("insurance", "benefits", "profile-sections/bank", "assets")


@pytest.fixture
def workforce(client, db):
    organizations = [m.Organization(name=name, normalized_name=name) for name in ("visibility-a", "visibility-b")]
    db.add_all(organizations)
    db.flush()
    units = [
        m.OrganizationUnit(organization_id=organizations[0].id, name="Assigned team"),
        m.OrganizationUnit(organization_id=organizations[0].id, name="Other team"),
        m.OrganizationUnit(organization_id=organizations[1].id, name="Foreign team"),
    ]
    db.add_all(units)
    db.flush()
    position = m.Position(organization_id=organizations[0].id, unit_id=units[0].id, code="PEER", title="Peer position")
    db.add(position)
    db.flush()
    employees, users = {}, {}
    for name, unit in [("self", units[0]), ("peer", units[0]), ("other_unit", units[1]), ("foreign", units[2])]:
        user = m.User(
            name=name,
            email=f"visibility-{name}@example.com",
            password_hash="unused",
            organization_id=unit.organization_id,
        )
        db.add(user)
        db.flush()
        employee = m.Employee(
            user_id=user.id,
            organization_id=unit.organization_id,
            unit_id=unit.id,
            position_id=position.id if name == "peer" else None,
            employee_number=name,
            status="ACTIVE",
            profile={
                "benefits": {"insurance_policy_number": f"PRIVATE-{name}-POLICY"},
                "profile_bank": {"account_number": f"PRIVATE-{name}-BANK"},
            },
        )
        db.add(employee)
        db.flush()
        db.add(
            m.EmployeeAsset(
                employee_id=employee.id,
                organization_id=employee.organization_id,
                asset_code=f"PRIVATE-{name}-ASSET",
                asset_type="LAPTOP",
                description="Assigned laptop",
                issued_at=m.utcnow(),
            )
        )
        employees[name], users[name] = employee, user
    assign_role_to_user(db, users["self"].id, "employee", is_primary=True)
    db.commit()
    sign_in(client, db, users["self"])
    return {
        "organizations": organizations,
        "units": units,
        "position": position,
        "employees": employees,
        "actor": users["self"],
    }


@pytest.mark.parametrize("scope", [None, "organization"])
def test_employee_role_reads_self_but_never_peer_sensitive_records(client, db, workforce, scope):
    actor = workforce["actor"]
    if scope:
        remove_role_from_user(db, actor.id, "employee")
        assign_role_to_user(db, actor.id, "employee", scope, actor.organization_id, is_primary=True)
        db.commit()
    for suffix in SENSITIVE_READS:
        own = client.get(f"/api/people/employees/{workforce['employees']['self'].id}/{suffix}")
        assert own.status_code == 200, own.text
        assert "PRIVATE-self-" in own.text
        for name in ("peer", "other_unit", "foreign"):
            response = client.get(f"/api/people/employees/{workforce['employees'][name].id}/{suffix}")
            assert response.status_code == 404, (suffix, name, response.text)
            assert "PRIVATE-" not in response.text
    for path in ("/api/people/employees", "/api/people/employees/paged", "/api/people/onboarding"):
        response = client.get(path)
        assert response.status_code == 200, response.text
        assert [row["id"] for row in response.json()["items"]] == [workforce["employees"]["self"].id]
    ess = client.get("/api/people/self-service")
    assert ess.status_code == 200, ess.text
    assert ess.json()["employee"]["id"] == workforce["employees"]["self"].id


@pytest.mark.parametrize("role", ["company_user", "company_admin", "hr_admin"])
@pytest.mark.parametrize("scope", [None, "organization"])
def test_hr_employee_management_grants_preserve_tenant_access(client, db, workforce, role, scope):
    actor = workforce["actor"]
    assign_role_to_user(db, actor.id, role, scope, actor.organization_id if scope else None)
    db.commit()
    for name in ("peer", "other_unit", "foreign"):
        for suffix in SENSITIVE_READS:
            response = client.get(f"/api/people/employees/{workforce['employees'][name].id}/{suffix}")
            assert response.status_code == (404 if name == "foreign" else 200), response.text


@pytest.mark.parametrize("scope", ["unit", "department", "team", "position", "employee", "assigned_employee"])
def test_unrelated_roles_and_employee_role_do_not_widen_an_explicit_hr_scope(client, db, workforce, scope):
    actor = workforce["actor"]
    target = workforce["employees"]["peer"]
    scope_id = (
        target.unit_id
        if scope in {"unit", "department", "team"}
        else target.position_id
        if scope == "position"
        else target.id
    )
    grant = assign_role_to_user(db, actor.id, "hr_admin", scope, scope_id)
    assign_role_to_user(db, actor.id, "candidate")
    assign_role_to_user(db, actor.id, "billing_admin")
    db.commit()
    for suffix in SENSITIVE_READS:
        assert client.get(f"/api/people/employees/{target.id}/{suffix}").status_code == 200
        for name in ("other_unit", "foreign"):
            response = client.get(f"/api/people/employees/{workforce['employees'][name].id}/{suffix}")
            assert response.status_code == 404, response.text
            assert "PRIVATE-" not in response.text
    visible = db.scalars(select(m.Employee.id).where(employee_scope_predicate(db, actor))).all()
    assert set(visible) == {workforce["employees"]["self"].id, target.id}
    db.delete(grant)
    db.commit()
    assert client.get(f"/api/people/employees/{target.id}/insurance").status_code == 404


def test_foreign_hr_grant_does_not_expand_employee_self_access(client, db, workforce):
    actor = workforce["actor"]
    assign_role_to_user(db, actor.id, "hr_admin", "organization", workforce["organizations"][1].id)
    db.commit()
    for suffix in SENSITIVE_READS:
        for name in ("peer", "foreign"):
            assert client.get(f"/api/people/employees/{workforce['employees'][name].id}/{suffix}").status_code == 404


def test_an_employee_role_scoped_to_a_peer_is_not_a_peer_data_grant(client, db, workforce):
    actor = workforce["actor"]
    remove_role_from_user(db, actor.id, "employee")
    assign_role_to_user(db, actor.id, "employee", "employee", workforce["employees"]["peer"].id, is_primary=True)
    db.commit()
    for suffix in SENSITIVE_READS:
        assert client.get(f"/api/people/employees/{workforce['employees']['peer'].id}/{suffix}").status_code == 404


def test_no_grants_or_unrelated_grants_fail_closed_at_shared_visibility_boundary(client, db, workforce):
    actor = workforce["actor"]
    remove_role_from_user(db, actor.id, "employee")
    db.commit()
    assert db.scalars(select(m.Employee.id).where(employee_scope_predicate(db, actor))).all() == []
    assign_role_to_user(db, actor.id, "candidate")
    db.commit()
    assert db.scalars(select(m.Employee.id).where(employee_scope_predicate(db, actor))).all() == []
    assert client.get(f"/api/people/employees/{workforce['employees']['peer'].id}/insurance").status_code == 403
