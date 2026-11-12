"""Employee identity and HR/ESS relationship regressions; isolated local storage only."""

from datetime import datetime

import pytest
from sqlalchemy import select

from backend import models as m
from backend.rbac import assign_role_to_user


def company(client, db):
    response = client.post(
        "/api/auth/register",
        json={
            "email": "employee-connectivity@example.com",
            "name": "HR Operator",
            "password": "Connectivity-password-31415!",
            "account_type": "company",
            "organization_name": "Connectivity Ltd",
            "organization_contact_email": "hr-connectivity@example.com",
        },
    )
    assert response.status_code == 201, response.text
    client.headers["X-CSRF-Token"] = response.json()["csrf"]
    return db.scalar(select(m.User).where(m.User.email == "employee-connectivity@example.com"))


def employee(db, user, number="EMP-CONNECT", status="ACTIVE"):
    row = m.Employee(organization_id=user.organization_id, user_id=user.id, employee_number=number, status=status)
    db.add(row)
    db.commit()
    return row


def test_hr_review_keeps_unresolved_corrections_and_preserves_employee_identity(client, db, role):
    user = company(client, db)
    employer = m.Company(user_id=user.id, name="Connectivity Ltd", normalized_name="connectivity ltd")
    db.add(employer)
    db.flush()
    job = m.Job(
        user_id=user.id,
        company_id=employer.id,
        organization_id=user.organization_id,
        title="Engineer",
        company=employer.name,
        description="Build APIs",
        url="https://example.test/connectivity",
        fingerprint="hr-connectivity-onboarding",
    )
    db.add(job)
    db.flush()
    application = m.Application(user_id=user.id, job_id=job.id, role_id=role["id"], status="OFFER_ACCEPTED")
    db.add(application)
    db.flush()
    offer = m.Offer(application_id=application.id, created_by_user_id=user.id, title="Engineer", status="ACCEPTED")
    db.add(offer)
    db.flush()
    case = m.OnboardingCase(
        organization_id=user.organization_id,
        candidate_user_id=user.id,
        application_id=application.id,
        offer_id=offer.id,
        status="RESUBMISSION_REQUIRED",
        required_items=["LEGAL_NAME", "DECLARATIONS"],
        item_status={"LEGAL_NAME": "REJECTED", "DECLARATIONS": "UNDER_REVIEW"},
    )
    db.add(case)
    db.commit()
    endpoint = f"/api/people/candidate-onboarding/{case.id}/items"
    reviewed = client.post(endpoint + "/DECLARATIONS/review", json={"status": "ACCEPTED"})
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json()["case_status"] == "RESUBMISSION_REQUIRED"
    payload = {"user_id": user.id, "employee_number": "APPROVED-HIRE"}
    assert client.post("/api/people/employees", json=payload).status_code == 409
    accepted = client.post(endpoint + "/LEGAL_NAME/review", json={"status": "ACCEPTED"})
    assert accepted.status_code == 200 and accepted.json()["case_status"] == "APPROVED"
    created = client.post("/api/people/employees", json=payload)
    assert created.status_code == 201, created.text
    employee_id = created.json()["id"]
    db.expire_all()
    persisted = db.get(m.OnboardingCase, case.id)
    assert persisted.employee_id == employee_id and persisted.status == "APPROVED"
    finished = client.post(
        f"/api/people/employees/{employee_id}/onboarding/complete", json={"checklist": {"reviewed": True}}
    )
    assert finished.status_code == 200, finished.text
    db.expire_all()
    assert db.get(m.User, user.id).employee_status == "ACTIVE"
    assert db.get(m.User, user.id).candidate_status == "EMPLOYEE"
    assert client.get("/api/people/self-service").json()["employee"]["id"] == employee_id


def test_self_service_matches_hr_yearly_balance_including_grants_and_proration(client, db):
    user = company(client, db)
    row = employee(db, user)
    year = m.utcnow().year
    row.joined_at = datetime(year, 7, 1)
    policy = m.LeavePolicy(
        organization_id=user.organization_id, name="Annual", leave_type="Annual", annual_days=24, prorate_enabled=True
    )
    db.add(policy)
    db.flush()
    db.add_all(
        [
            m.LeaveRequest(
                employee_id=row.id,
                policy_id=policy.id,
                start_date=datetime(year - 1, 1, 1),
                end_date=datetime(year - 1, 1, 8),
                days=8,
                status="APPROVED",
            ),
            m.LeaveRequest(
                employee_id=row.id,
                policy_id=policy.id,
                start_date=datetime(year, 8, 1),
                end_date=datetime(year, 8, 2),
                days=2,
                status="PENDING",
            ),
            m.LeaveGrant(
                organization_id=user.organization_id,
                employee_id=row.id,
                policy_id=policy.id,
                grant_year=year,
                days=3,
                reason="Adjustment",
            ),
        ]
    )
    db.commit()
    hr = client.get("/api/people/leave/balances").json()["items"][0]
    ess = client.get("/api/people/self-service").json()["leave_policies"][0]
    for field in ("annual_days", "used_days", "remaining_days"):
        assert ess[field] == hr[field]
    assert ess["annual_days"] == 15
    assert ess["used_days"] == 2
    assert ess["remaining_days"] == 13


def test_reporting_lines_reject_cycles_in_individual_and_bulk_assignment(client, db):
    user = company(client, db)
    first = employee(db, user, "FIRST")
    other_user = m.User(
        email="reportee@example.com", name="Reportee", password_hash="unused", organization_id=user.organization_id
    )
    db.add(other_user)
    db.flush()
    second = employee(db, other_user, "SECOND")
    second.manager_id = first.id
    db.commit()
    for url, payload in [
        (f"/api/people/employees/{first.id}", {"manager_id": second.id}),
        ("/api/people/release-workflow/assign", {"manager_id": second.id, "employee_ids": [first.id]}),
    ]:
        response = client.patch(url, json=payload) if "employees/" in url else client.post(url, json=payload)
        assert response.status_code == 422, response.text
    db.expire_all()
    assert db.get(m.Employee, first.id).manager_id is None
    assert client.get("/api/people/self-service/team-overview").json()["items"][0]["id"] == second.id


@pytest.mark.parametrize("status", ["ONBOARDING", "ACTIVE"])
def test_exit_withdrawal_restores_identity_and_closes_approval(client, db, status):
    user = company(client, db)
    row = employee(db, user, status=status)
    opened = client.post("/api/people/self-service/exit", json={"reason": "Planned resignation"})
    assert opened.status_code == 201, opened.text
    case_id = opened.json()["id"]
    duplicate = client.post(f"/api/people/employees/{row.id}/exit", json={"reason": "Duplicate resignation"})
    assert duplicate.status_code == 409
    withdrawn = client.post(f"/api/people/exit-cases/{case_id}/withdraw")
    assert withdrawn.status_code == 200, withdrawn.text
    assert withdrawn.json()["employee_status"] == status
    db.expire_all()
    assert db.get(m.User, user.id).employee_status == status
    approval = db.scalar(select(m.ApprovalRequest).where(m.ApprovalRequest.target_id == case_id))
    assert approval.status == "CANCELLED"
    assert (
        client.post(
            f"/api/people/exit-cases/{case_id}/decision", json={"decision": "CANCELLED", "note": "Already withdrawn"}
        ).status_code
        == 409
    )


def test_performance_without_employee_is_404_and_duplicate_cycle_review_is_409(client, db):
    user = company(client, db)
    absent = client.post("/api/people/self-service/performance/missing/submit", json={"goals": {}})
    assert absent.status_code == 404, absent.text
    row = employee(db, user)
    cycle = client.post(
        "/api/people/performance/cycles",
        json={"name": "Review", "starts_at": "2026-01-01T00:00:00Z", "ends_at": "2026-12-31T00:00:00Z"},
    ).json()
    url = f"/api/people/employees/{row.id}/performance?cycle_id={cycle['id']}"
    assert client.post(url, json={"goals": {}, "status": "ACKNOWLEDGED"}).status_code == 422
    assert client.post(url, json={"goals": {}}).status_code == 201
    assert client.post(url, json={"goals": {}}).status_code == 409


def test_employee_role_can_read_own_assets_shifts_and_request_correction(client, db):
    user = company(client, db)
    row = employee(db, user)
    asset_payload = {
        "employee_id": row.id,
        "asset_code": "LAP-01",
        "asset_type": "Laptop",
        "issued_at": "2026-11-01T00:00:00Z",
    }
    issued = client.post(f"/api/people/employees/{row.id}/assets", json=asset_payload)
    assert issued.status_code == 201, issued.text
    assert client.post(f"/api/people/employees/{row.id}/assets", json=asset_payload).status_code == 409
    shift = client.post(
        "/api/people/attendance/shifts",
        json={
            "code": "DAY",
            "name": "Day shift",
            "start_time": "09:00",
            "end_time": "18:00",
        },
    )
    assert shift.status_code == 201, shift.text
    assigned = client.post(
        "/api/people/attendance/shifts/assign",
        json={
            "employee_id": row.id,
            "shift_id": shift.json()["id"],
            "effective_from": "2026-01-01T00:00:00Z",
        },
    )
    assert assigned.status_code == 201, assigned.text
    recorded = client.post(
        "/api/people/self-service/attendance",
        json={
            "work_date": "2026-11-01T00:00:00Z",
            "status": "ABSENT",
            "hours": 0,
        },
    )
    assert recorded.status_code == 201, recorded.text
    # Remove operator roles: these controls must work with the actual employee role.
    for role in db.scalars(select(m.UserRole).where(m.UserRole.user_id == user.id)).all():
        db.delete(role)
    db.flush()
    assign_role_to_user(db, user.id, "employee", is_primary=True)
    db.commit()
    correction = client.post(
        f"/api/people/attendance/{recorded.json()['id']}/regularize",
        json={
            "requested_status": "PRESENT",
            "requested_hours": 8,
            "reason": "Missing clock record",
        },
    )
    assert correction.status_code == 201, correction.text
    response = client.get("/api/people/self-service")
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["assets"][0]["asset_code"] == "LAP-01"
    assert data["shifts"][0]["name"] == "Day shift"
    assert data["attendance_regularizations"][0]["id"] == correction.json()["id"]
    assert data["attendance"][0]["status"] == "ABSENT"  # Requires independent approval.
    other_user = m.User(
        email="other-worker@example.com",
        name="Other Worker",
        password_hash="unused",
        organization_id=user.organization_id,
    )
    db.add(other_user)
    db.flush()
    other = employee(db, other_user, "OTHER-WORKER")
    other_attendance = m.AttendanceRecord(
        employee_id=other.id, work_date=datetime(2026, 11, 1), status="ABSENT", hours=0
    )
    db.add(other_attendance)
    db.commit()
    denied = client.post(
        f"/api/people/attendance/{other_attendance.id}/regularize",
        json={
            "requested_status": "PRESENT",
            "requested_hours": 8,
            "reason": "Not my attendance",
        },
    )
    assert denied.status_code == 403, denied.text
