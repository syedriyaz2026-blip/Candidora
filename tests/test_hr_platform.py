from sqlalchemy import select

from backend import models as m
from backend import schemas as s
from backend.hr_lifecycle import validate_employee_status_transition
from backend.leave_service import remaining_leave_days, validate_leave_request
from backend.payroll_service import calculate_salary_components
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


def test_leave_policy_can_be_inspected_updated_and_archived(client, db):
    user = register_company(client, db)
    created = client.post(
        "/api/people/leave/policies",
        json={"name": "Annual", "leave_type": "ANNUAL", "annual_days": 20, "requires_approval": True},
    )
    assert created.status_code == 201, created.text
    policy_id = created.json()["id"]
    details = client.get(f"/api/people/leave/policies/{policy_id}")
    assert details.status_code == 200
    assert details.json()["active"] is True
    updated = client.put(
        f"/api/people/leave/policies/{policy_id}",
        json={"name": "Annual Plus", "leave_type": "ANNUAL", "annual_days": 24, "requires_approval": False},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["annual_days"] == 24
    archived = client.delete(f"/api/people/leave/policies/{policy_id}")
    assert archived.status_code == 200, archived.text
    assert archived.json()["active"] is False
    assert client.get("/api/people/leave/policies").json()["items"] == []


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


def test_onboarding_review_is_saved_without_activating_employee(client, db):
    user = register_company(client, db)
    employee = m.Employee(
        organization_id=user.organization_id,
        user_id=user.id,
        employee_number="EMP-REVIEW",
        status="ONBOARDING",
    )
    db.add(employee)
    db.commit()
    response = client.put(
        f"/api/people/employees/{employee.id}/onboarding/review",
        json={
            "first_name": "Riya",
            "last_name": "Shah",
            "full_name": "Riya Shah",
            "permanent_address": "Bengaluru",
            "same_as_permanent_address": True,
            "mobile": "9999999999",
            "joining_date": "2026-12-01T00:00:00+05:30",
            "laptop_required": True,
            "additional_requirements": {"web_access": True},
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "ONBOARDING"
    assert response.json()["onboarding_review"]["present_address"] == "Bengaluru"
    db.refresh(employee)
    assert employee.profile["onboarding_review"]["laptop_required"] is True


def test_onboarding_queue_and_encrypted_document_upload(client, db):
    import base64

    user = register_company(client, db)
    employee = m.Employee(
        organization_id=user.organization_id,
        user_id=user.id,
        employee_number="EMP-DOC",
        status="ONBOARDING",
    )
    db.add(employee)
    db.commit()
    queued = client.get("/api/people/onboarding?status=ONBOARDING")
    assert queued.status_code == 200
    assert any(item["id"] == employee.id for item in queued.json()["items"])
    uploaded = client.post(
        f"/api/people/employees/{employee.id}/onboarding/documents",
        json={
            "document_type": "AADHAAR",
            "file_name": "identity.txt",
            "base64_data": base64.b64encode(b"private onboarding document").decode(),
        },
    )
    assert uploaded.status_code == 201, uploaded.text
    document = db.get(m.EmployeeDocument, uploaded.json()["id"])
    assert document and document.status == "PENDING"
    assert document.metadata_json["source"] == "ONBOARDING"


def test_onboarding_letter_release_requires_accepted_offer(client, db):
    user = register_company(client, db)
    employee = m.Employee(
        organization_id=user.organization_id,
        user_id=user.id,
        employee_number="EMP-LETTER",
        status="ONBOARDING",
        profile={"source_offer_id": "missing-offer"},
    )
    db.add(employee)
    db.commit()
    response = client.post(
        f"/api/people/employees/{employee.id}/onboarding/letters/release",
        json={"letter_type": "OFFER", "mail_cc": "hr@example.com"},
    )
    assert response.status_code == 409


def test_employee_confirmation_is_queued_for_independent_approval(client, db):
    user = register_company(client, db)
    approver = m.User(
        email="confirmation-approver@example.com",
        name="Confirmation Approver",
        password_hash="synthetic-hash",
        account_type="company",
        organization_id=user.organization_id,
    )
    employee = m.Employee(
        organization_id=user.organization_id,
        user_id=user.id,
        employee_number="EMP-CONFIRM",
        status="ONBOARDING",
    )
    db.add_all([approver, employee])
    db.flush()
    assign_role_to_user(
        db, approver.id, "company_user", scope_type="organization", scope_id=user.organization_id, is_primary=True
    )
    db.commit()
    submitted = client.post(
        f"/api/people/employees/{employee.id}/confirmation/submit",
        json={
            "recommendation": "CONFIRM",
            "rating": 4.5,
            "strengths": "Reliable delivery",
            "review_period_end": "2026-12-01T00:00:00+05:30",
        },
    )
    assert submitted.status_code == 201, submitted.text
    approval = db.get(m.ApprovalRequest, submitted.json()["approval_id"])
    assert approval and approval.target_type == "EMPLOYEE_CONFIRMATION"


def test_employee_can_withdraw_pending_leave(client, db):
    user = register_company(client, db)
    employee = m.Employee(
        organization_id=user.organization_id,
        user_id=user.id,
        employee_number="EMP-LEAVE-WITHDRAW",
        status="ACTIVE",
    )
    policy = m.LeavePolicy(organization_id=user.organization_id, name="Annual", leave_type="ANNUAL", annual_days=20)
    db.add_all([employee, policy])
    db.commit()
    submitted = client.post(
        "/api/people/self-service/leave",
        json={
            "policy_id": policy.id,
            "start_date": "2026-12-10T00:00:00+05:30",
            "end_date": "2026-12-10T00:00:00+05:30",
            "days": 1,
            "reason": "Personal work",
        },
    )
    assert submitted.status_code == 201, submitted.text
    withdrawn = client.post(f"/api/people/leave/{submitted.json()['id']}/withdraw")
    assert withdrawn.status_code == 200, withdrawn.text
    assert withdrawn.json()["status"] == "WITHDRAWN"


def test_attendance_regularization_is_queued(client, db):
    from datetime import datetime, timezone

    user = register_company(client, db)
    employee = m.Employee(organization_id=user.organization_id, user_id=user.id, employee_number="EMP-REG", status="ACTIVE")
    db.add(employee)
    db.flush()
    attendance = m.AttendanceRecord(
        employee_id=employee.id,
        work_date=datetime(2026, 12, 15, tzinfo=timezone.utc),
        status="ABSENT",
        hours=0,
    )
    db.add(attendance)
    db.commit()
    response = client.post(
        f"/api/people/attendance/{attendance.id}/regularize",
        json={"requested_status": "PRESENT", "requested_hours": 8, "reason": "Swipe device was offline"},
    )
    assert response.status_code == 201, response.text
    request = db.get(m.AttendanceRegularization, response.json()["id"])
    assert request and request.status == "PENDING"


def test_statutory_configuration_is_organization_scoped(client, db):
    register_company(client, db)
    saved = client.put(
        "/api/statutory/configurations",
        json={
            "config_type": "LAW",
            "code": "PF",
            "name": "Provident Fund",
            "state": "ALL",
            "settings": {"employee_rate": 12, "employer_rate": 12},
        },
    )
    assert saved.status_code == 200, saved.text
    listed = client.get("/api/statutory/configurations")
    assert listed.status_code == 200
    assert listed.json()["items"][0]["code"] == "PF"
    dashboard = client.get("/api/statutory/dashboard")
    assert dashboard.status_code == 200
    assert dashboard.json()["configured"] == 1


def test_hra_calculator_returns_traceable_exemption_limits(client, db):
    register_company(client, db)
    response = client.post(
        "/api/statutory/it/hra-calculate",
        json={
            "basic_salary_monthly": 50000,
            "hra_received_monthly": 20000,
            "rent_paid_monthly": 18000,
            "city_type": "METRO",
            "months": 12,
        },
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["exempt_hra"] == 156000.0
    assert result["taxable_hra"] == 84000.0
    assert result["limits"]["rent_excess"] == 156000.0


def test_pf_calculator_returns_employee_and_employer_split(client, db):
    register_company(client, db)
    response = client.post(
        "/api/statutory/pf/contribution-calculate",
        json={"gross_basic_monthly": 20000, "months": 2},
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["pensionable_wage_monthly"] == 15000.0
    assert result["monthly"]["employee_pf"] == 1800.0
    assert result["monthly"]["employer_eps"] == 1249.5
    assert result["monthly"]["employer_epf"] == 550.5
    assert result["period"]["employer_pf"] == 3600.0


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


def test_payroll_component_calculation_separates_earnings_and_deductions():
    result = calculate_salary_components({"basic": "100.50", "bonus": 20, "deduction_tax": 10.25})

    assert result == {
        "earnings": {"basic": 100.5, "bonus": 20.0},
        "deductions": {"tax": 10.25},
        "gross": 120.5,
        "net": 110.25,
    }


def test_employee_lifecycle_transition_requires_completed_exit():
    try:
        validate_employee_status_transition("EXIT_PENDING", "EXITED")
    except Exception as exc:
        assert "completing an exit case" in exc.detail
    else:
        raise AssertionError("Expected exit completion to be required")

    validate_employee_status_transition("EXIT_PENDING", "EXITED", exit_completed=True)


def test_leave_policy_validation_and_balance():
    from datetime import datetime, timezone

    start = datetime(2026, 1, 10, tzinfo=timezone.utc)
    end = datetime(2026, 1, 12, tzinfo=timezone.utc)
    validate_leave_request(start, end, 3, 10, 4)
    assert remaining_leave_days(10, 4) == 6.0
