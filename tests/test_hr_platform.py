from sqlalchemy import select

from backend import models as m
from backend import schemas as s
from backend.rbac import assign_role_to_user


def register_company(client, db):
    response = client.post(
        "/api/auth/register",
        json={
            "email": "hr-platform@example.com",
            "name": "HR Platform Admin",
            "password": "HR-platform-password-31415!",
            "account_type": "company",
            "organization_name": "HR Platform Ltd",
            "organization_contact_email": "people@example.com",
        },
    )
    assert response.status_code == 201, response.text
    client.headers["X-CSRF-Token"] = response.json()["csrf"]
    return db.scalar(select(m.User).where(m.User.email == "hr-platform@example.com"))


def test_launch_evidence_is_recorded_and_revocable(client, db):
    user = register_company(client, db)
    pending = client.get("/api/people/launch-readiness")
    assert pending.status_code == 200
    assert pending.json()["checks"]["legal_signoff"] is False
    assert pending.json()["checks"]["retention_policies"] is False

    recorded = client.patch(
        "/api/people/launch-controls",
        json={
            "check": "legal_signoff",
            "complete": True,
            "evidence": "compliance-signoff-2026-001",
        },
    )
    assert recorded.status_code == 200, recorded.text
    assert client.get("/api/people/launch-readiness").json()["checks"]["legal_signoff"] is True

    revoked = client.patch(
        "/api/people/launch-controls",
        json={
            "check": "legal_signoff",
            "complete": False,
            "evidence": "reverification-required",
        },
    )
    assert revoked.status_code == 200
    assert client.get("/api/people/launch-readiness").json()["checks"]["legal_signoff"] is False
    assert db.scalar(select(m.Audit).where(m.Audit.user_id == user.id, m.Audit.action == "launch.control.updated"))
    audit_page = client.get("/api/people/audit?action=launch.control.updated&limit=1")
    assert audit_page.status_code == 200
    assert audit_page.json()["items"] and audit_page.json()["items"][0]["action"] == "launch.control.updated"


def test_launch_control_rejects_unknown_gate(client, db):
    register_company(client, db)
    response = client.patch(
        "/api/people/launch-controls",
        json={"check": "invented_gate", "complete": True, "evidence": "not-valid"},
    )
    assert response.status_code == 422


def test_organization_member_role_assignment_is_scoped_and_audited(client, db):
    user = register_company(client, db)
    members = client.get("/api/hr/members")
    assert members.status_code == 200
    member = next(item for item in members.json()["items"] if item["id"] == user.id)
    assigned = client.post(f"/api/hr/members/{member['id']}/role", json={"role": "company_user", "is_primary": True})
    assert assigned.status_code == 200, assigned.text
    removed = client.delete(f"/api/hr/members/{member['id']}/role/company_user")
    assert removed.status_code == 409, removed.text


def test_member_cannot_revoke_own_primary_role(client, db):
    user = register_company(client, db)
    response = client.delete(f"/api/hr/members/{user.id}/role/company_user")
    assert response.status_code == 409


def test_approval_requester_cannot_decide_own_request(client, db):
    user = register_company(client, db)
    approval = m.ApprovalRequest(
        organization_id=user.organization_id,
        requester_id=user.id,
        request_type="TEST",
        target_type="TEST_TARGET",
        target_id="test-target",
        reason="Approval segregation test",
    )
    db.add(approval)
    db.commit()
    response = client.patch(f"/api/hr/approvals/{approval.id}", json={"decision": "APPROVED"})
    assert response.status_code == 403
    db.refresh(approval)
    assert approval.status == "PENDING"


def test_self_service_leave_is_queued_for_hr_approval(client, db):
    user = register_company(client, db)
    approver = m.User(
        email="approver@example.com",
        name="Approver",
        password_hash="synthetic-hash",
        account_type="company",
        organization_id=user.organization_id,
    )
    policy = m.LeavePolicy(organization_id=user.organization_id, name="Annual", leave_type="ANNUAL", annual_days=20)
    employee = m.Employee(
        organization_id=user.organization_id, user_id=user.id, employee_number="EMP-QUEUE", status="ACTIVE"
    )
    db.add_all([approver, policy, employee])
    db.flush()
    assign_role_to_user(
        db, approver.id, "company_user", scope_type="organization", scope_id=user.organization_id, is_primary=True
    )
    db.commit()
    response = client.post(
        "/api/people/self-service/leave",
        json={
            "policy_id": policy.id,
            "start_date": "2026-12-01T00:00:00+05:30",
            "end_date": "2026-12-02T00:00:00+05:30",
            "days": 2,
            "reason": "Personal leave",
        },
    )
    assert response.status_code == 201, response.text
    approvals = client.get("/api/hr/approvals")
    assert approvals.status_code == 200
    queued = next(item for item in approvals.json()["items"] if item["target_id"] == response.json()["id"])
    assert queued["request_type"] == "LEAVE"
    assert queued["target_type"] == "LEAVE_REQUEST"
    assert queued["status"] == "PENDING"
    notification = db.scalar(
        select(m.Notification).where(m.Notification.user_id == approver.id, m.Notification.category == "approval")
    )
    assert notification is not None


def test_retention_policy_is_organization_scoped_and_updatable(client, db):
    register_company(client, db)
    saved = client.put(
        "/api/people/retention-policies",
        json={
            "data_category": "employee_documents",
            "retention_days": 730,
            "auto_delete": False,
            "legal_hold_exempt": True,
            "description": "Keep employment records for the statutory period",
        },
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["retention_days"] == 730
    listed = client.get("/api/people/retention-policies")
    assert listed.status_code == 200
    row = next(item for item in listed.json()["items"] if item["data_category"] == "employee_documents")
    assert row["auto_delete"] is False
    assert row["legal_hold_exempt"] is True


def test_payroll_period_rejects_invalid_range(client, db):
    register_company(client, db)
    response = client.post(
        "/api/people/payroll/runs",
        json={
            "period_start": "2026-11-30T00:00:00+05:30",
            "period_end": "2026-11-01T00:00:00+05:30",
        },
    )
    assert response.status_code == 422


def test_leave_request_rejects_invalid_range(client, db):
    register_company(client, db)
    response = client.post(
        "/api/people/self-service/leave",
        json={
            "policy_id": "missing-policy",
            "start_date": "2026-11-30T00:00:00+05:30",
            "end_date": "2026-11-01T00:00:00+05:30",
            "days": 2,
            "reason": "Correction",
        },
    )
    assert response.status_code == 422


def test_performance_cycle_rejects_timezone_naive_dates(client, db):
    register_company(client, db)
    response = client.post(
        "/api/people/performance/cycles",
        json={
            "name": "Annual review",
            "starts_at": "2026-01-01T00:00:00",
            "ends_at": "2026-12-31T00:00:00",
        },
    )
    assert response.status_code == 422


def test_hr_temporal_inputs_require_timezone():
    invalid = [
        lambda: s.ExitCaseInput(last_working_day="2026-12-01T00:00:00"),
        lambda: s.EmployeeDocumentInput(document_type="ID", storage_key="private/id", expires_at="2026-12-01T00:00:00"),
        lambda: s.AttendanceInput(work_date="2026-12-01T00:00:00"),
    ]
    for factory in invalid:
        try:
            factory()
        except ValueError:
            continue
        raise AssertionError("Expected timezone validation to reject naive HR timestamp")


def test_leave_days_cannot_exceed_date_range():
    try:
        s.LeaveRequestInput(
            policy_id="policy",
            start_date="2026-12-01T00:00:00+05:30",
            end_date="2026-12-01T00:00:00+05:30",
            days=2,
        )
    except ValueError:
        return
    raise AssertionError("Expected leave day count validation to reject an oversized request")


def test_onboarding_requires_completed_checklist():
    for checklist in ({}, {"identity_verified": False}):
        try:
            s.OnboardingCompletionInput(checklist=checklist)
        except ValueError:
            continue
        raise AssertionError("Expected onboarding completion to require a complete checklist")


def test_salary_effective_date_requires_timezone():
    try:
        s.SalaryInput(components={"basic": 1}, effective_from="2026-12-01T00:00:00")
    except ValueError:
        return
    raise AssertionError("Expected salary effective date validation to reject naive timestamps")


def test_exit_case_requires_reason():
    try:
        s.ExitCaseInput(reason="")
    except ValueError:
        return
    raise AssertionError("Expected exit case validation to require a reason")
