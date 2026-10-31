from datetime import datetime

from sqlalchemy import select

from backend import models as m
from backend import schemas as s
from backend.hr_lifecycle import validate_employee_status_transition
from backend.leave_service import remaining_leave_days, validate_leave_request
from backend.payroll_service import calculate_salary_components
from backend.performance_service import validate_performance_cycle
from backend.rbac import assign_role_to_user
from backend.statutory_service import (
    calculate_hra_values,
    calculate_pf_challan,
    calculate_pf_values,
    calculate_pf_working_totals,
    validate_pf_rows,
)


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
    register_company(client, db)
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


def test_pf_monthly_input_validation_returns_row_level_errors(client, db):
    register_company(client, db)
    response = client.post(
        "/api/statutory/pf/validate-input",
        json={
            "rows": [
                {"employee_number": "EMP-1", "gross_basic_monthly": 20000, "employee_pf": 1800},
                {"employee_number": "EMP-1", "gross_basic_monthly": 15000, "employee_pf": 1000},
            ]
        },
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["total"] == 2
    assert result["valid"] == 1
    assert result["invalid"] == 1
    assert "Duplicate employee number in upload" in result["errors"][0]["errors"]
    assert result["rows"][0]["employee_pf"] == 1800.0


def test_pf_working_and_challan_calculations_are_deterministic():
    totals = calculate_pf_working_totals([{"employee_pf": 1800, "employer_pf": 1800}, {"employee_pf": 1200, "employer_pf": 1200}])
    challan = calculate_pf_challan(totals, 2026, 10)

    assert totals == {"employees": 2, "employee_pf": 3000, "employer_pf": 3000}
    assert challan["total_payable"] == 6000.0
    assert challan["status"] == "READY_FOR_PAYMENT"


def test_pf_monthly_batch_upload_and_working_generation(client, db):
    register_company(client, db)
    uploaded = client.post(
        "/api/statutory/pf/monthly-batches",
        json={
            "period_year": 2026,
            "period_month": 10,
            "rows": [{"employee_number": "EMP-1", "gross_basic_monthly": 20000}],
        },
    )
    assert uploaded.status_code == 201, uploaded.text
    batch_id = uploaded.json()["id"]
    assert uploaded.json()["status"] == "UPLOADED"
    working = client.post(f"/api/statutory/pf/monthly-batches/{batch_id}/generate-working")
    assert working.status_code == 200, working.text
    assert working.json()["totals"] == {"employees": 1, "employee_pf": 1800.0, "employer_pf": 1800.0}
    listed = client.get("/api/statutory/pf/monthly-batches")
    assert listed.status_code == 200
    assert listed.json()["items"][0]["status"] == "WORKING_GENERATED"
    ecr = client.get(f"/api/statutory/pf/monthly-batches/{batch_id}/ecr")
    assert ecr.status_code == 200
    assert "EMPLOYEE_NUMBER" in ecr.text
    assert "EMP-1" in ecr.text
    assert "attachment" in ecr.headers["content-disposition"]
    challan = client.post(f"/api/statutory/pf/monthly-batches/{batch_id}/challan")
    assert challan.status_code == 200, challan.text
    assert challan.json()["status"] == "CHALLAN_READY"
    assert challan.json()["challan"]["total_payable"] == 3600.0


def test_pf_portal_credentials_are_stored_without_returning_secret(client, db):
    register_company(client, db)
    saved = client.put("/api/statutory/pf/portal-credentials", json={"portal": "EPFO", "username": "employer-1", "password": "very-secret"})
    assert saved.status_code == 200, saved.text
    assert "password" not in saved.json()
    listed = client.get("/api/statutory/pf/portal-credentials")
    assert listed.status_code == 200
    assert listed.json()["items"] == [{"id": saved.json()["id"], "portal": "EPFO", "username": "employer-1", "configured": True, "active": True}]


def test_salary_revision_history_and_release_lifecycle(client, db):
    user = register_company(client, db)
    employee = m.Employee(organization_id=user.organization_id, user_id=user.id, employee_number="SAL-1", status="ACTIVE")
    db.add(employee)
    db.commit()
    first = client.post(
        f"/api/people/employees/{employee.id}/salary",
        json={"currency": "INR", "components": {"basic": 50000}, "effective_from": "2026-10-01T00:00:00+05:30"},
    )
    assert first.status_code == 201, first.text
    second = client.post(
        f"/api/people/employees/{employee.id}/salary",
        json={"currency": "INR", "components": {"basic": 60000}, "effective_from": "2026-11-01T00:00:00+05:30"},
    )
    assert second.status_code == 201, second.text
    history = client.get(f"/api/people/employees/{employee.id}/salary/history")
    assert history.status_code == 200
    assert [item["status"] for item in history.json()["items"]] == ["ACTIVE", "SUPERSEDED"]
    released = client.post(f"/api/people/employees/{employee.id}/salary/{second.json()['id']}/release")
    assert released.status_code == 200, released.text
    assert released.json()["status"] == "RELEASED"


def test_statutory_holiday_save_filter_and_archive(client, db):
    register_company(client, db)
    saved = client.put(
        "/api/statutory/holidays",
        json={"holiday_date": "2026-10-02T00:00:00+05:30", "name": "Gandhi Jayanti", "state": "ALL"},
    )
    assert saved.status_code == 200, saved.text
    holiday_id = saved.json()["id"]
    listed = client.get("/api/statutory/holidays?year=2026")
    assert listed.status_code == 200
    assert listed.json()["items"][0]["name"] == "Gandhi Jayanti"
    archived = client.delete(f"/api/statutory/holidays/{holiday_id}")
    assert archived.status_code == 200
    assert archived.json()["active"] is False


def test_statutory_dashboard_includes_migrated_workflow_counts(client, db):
    user = register_company(client, db)
    db.add(m.StatutoryHoliday(organization_id=user.organization_id, holiday_date=datetime(2026, 12, 25), name="Christmas", state="ALL"))
    db.add(m.PfMonthlyBatch(organization_id=user.organization_id, period_year=2026, period_month=12, status="CHALLAN_READY", rows=[], errors=[], totals={"challan": {}}))
    db.commit()
    response = client.get("/api/statutory/dashboard")
    assert response.status_code == 200
    assert response.json()["active_holidays"] == 1
    assert response.json()["pf_batches"] == 1
    assert response.json()["pf_challans_ready"] == 1


def test_employee_bulk_import_supports_dry_run_and_commit(client, db):
    user = register_company(client, db)
    payload = {"rows": [{"user_id": user.id, "employee_number": "IMPORT-1", "employment_type": "FULL_TIME"}], "dry_run": True}
    preview = client.post("/api/people/employees/import", json=payload)
    assert preview.status_code == 200, preview.text
    assert preview.json()["valid"] == 1
    assert db.scalar(select(m.Employee).where(m.Employee.employee_number == "IMPORT-1")) is None
    payload["dry_run"] = False
    committed = client.post("/api/people/employees/import", json=payload)
    assert committed.status_code == 200, committed.text
    assert committed.json()["items"][0]["employee_number"] == "IMPORT-1"


def test_employee_benefits_profile_supports_family_and_insurance(client, db):
    user = register_company(client, db)
    employee = m.Employee(organization_id=user.organization_id, user_id=user.id, employee_number="BEN-1", status="ACTIVE")
    db.add(employee)
    db.commit()
    saved = client.put(f"/api/people/employees/{employee.id}/benefits", json={"insurance_provider": "HealthCo", "insurance_policy_number": "POL-1", "insurance_sum_insured": 500000, "family_members": [{"name": "Asha", "relationship": "SPOUSE"}]})
    assert saved.status_code == 200, saved.text
    details = client.get(f"/api/people/employees/{employee.id}/benefits")
    assert details.status_code == 200
    assert details.json()["benefits"]["family_members"][0]["relationship"] == "SPOUSE"


def test_attendance_bulk_import_supports_preview_and_commit(client, db):
    user = register_company(client, db)
    employee = m.Employee(organization_id=user.organization_id, user_id=user.id, employee_number="ATT-IMP", status="ACTIVE")
    db.add(employee)
    db.commit()
    payload = {"rows": [{"employee_id": employee.id, "work_date": "2026-10-05T00:00:00+05:30", "status": "PRESENT", "hours": 8}], "dry_run": True}
    preview = client.post("/api/people/attendance/import", json=payload)
    assert preview.status_code == 200, preview.text
    assert preview.json()["valid"] == 1
    payload["dry_run"] = False
    committed = client.post("/api/people/attendance/import", json=payload)
    assert committed.status_code == 200, committed.text
    assert committed.json()["items"][0]["status"] == "PRESENT"


def test_exit_case_can_be_withdrawn_before_decision(client, db):
    user = register_company(client, db)
    employee = m.Employee(organization_id=user.organization_id, user_id=user.id, employee_number="EXIT-WD", status="ACTIVE")
    db.add(employee)
    db.commit()
    opened = client.post(f"/api/people/employees/{employee.id}/exit", json={"reason": "Personal", "checklist": {}})
    assert opened.status_code == 201, opened.text
    withdrawn = client.post(f"/api/people/exit-cases/{opened.json()['id']}/withdraw")
    assert withdrawn.status_code == 200, withdrawn.text
    assert withdrawn.json()["status"] == "WITHDRAWN"
    assert withdrawn.json()["employee_status"] == "ACTIVE"


def test_it_declaration_submission_and_hr_review(client, db):
    user = register_company(client, db)
    employee = m.Employee(organization_id=user.organization_id, user_id=user.id, employee_number="IT-DECL", status="ACTIVE")
    db.add(employee)
    db.commit()
    submitted = client.post("/api/people/self-service/it-declarations", json={"financial_year": "2026-27", "tax_regime": "OLD", "components": {"hra": 100000, "section_80c": 150000, "section_24": 80000}})
    assert submitted.status_code == 201, submitted.text
    assert submitted.json()["total_declared"] == 330000
    listed = client.get("/api/people/it-declarations")
    assert listed.status_code == 200
    reviewed = client.post(f"/api/people/it-declarations/{submitted.json()['id']}/decision", json={"decision": "APPROVED", "note": "Proofs reviewed"})
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json()["status"] == "APPROVED"
    history = client.get("/api/people/self-service/it-declarations")
    assert history.status_code == 200
    assert history.json()["items"][0]["status"] == "APPROVED"
    form16 = client.get(f"/api/people/it-declarations/{employee.id}/form16?financial_year=2026-27")
    assert form16.status_code == 200
    assert form16.json()["approved_declaration_total"] == 330000


def test_attendance_shift_creation_and_assignment(client, db):
    user = register_company(client, db)
    employee = m.Employee(organization_id=user.organization_id, user_id=user.id, employee_number="SHIFT-EMP", status="ACTIVE")
    db.add(employee)
    db.commit()
    shift = client.post("/api/people/attendance/shifts", json={"code": "GEN", "name": "General", "start_time": "09:00", "end_time": "18:00"})
    assert shift.status_code == 201, shift.text
    assigned = client.post("/api/people/attendance/shifts/assign", json={"employee_id": employee.id, "shift_id": shift.json()["id"], "effective_from": "2026-11-01T00:00:00+05:30"})
    assert assigned.status_code == 201, assigned.text
    listed = client.get("/api/people/attendance/shifts")
    assert listed.status_code == 200
    assert listed.json()["items"][0]["code"] == "GEN"
    assignments = client.get(f"/api/people/attendance/shifts/{shift.json()['id']}/assignments")
    assert assignments.status_code == 200
    assert assignments.json()["items"][0]["employee_id"] == employee.id


def test_payroll_advance_create_list_and_release(client, db):
    user = register_company(client, db)
    employee = m.Employee(organization_id=user.organization_id, user_id=user.id, employee_number="ADV-1", status="ACTIVE")
    db.add(employee)
    db.commit()
    created = client.post("/api/people/payroll/advances", json={"employee_id": employee.id, "amount": 12000, "installments": 3, "note": "Emergency advance"})
    assert created.status_code == 201, created.text
    advance_id = created.json()["id"]
    assert created.json()["outstanding"] == 12000
    listed = client.get(f"/api/people/payroll/advances?employee_id={employee.id}")
    assert listed.status_code == 200
    assert listed.json()["items"][0]["installments"] == 3
    released = client.post(f"/api/people/payroll/advances/{advance_id}/release")
    assert released.status_code == 200, released.text
    assert released.json()["status"] == "RELEASED"


def test_payroll_adjustment_create_list_and_approve(client, db):
    user = register_company(client, db)
    employee = m.Employee(organization_id=user.organization_id, user_id=user.id, employee_number="ADJ-1", status="ACTIVE")
    db.add(employee)
    db.commit()
    created = client.post("/api/people/payroll/adjustments", json={"employee_id": employee.id, "adjustment_type": "ARREAR", "amount": 2500, "period_year": 2026, "period_month": 10, "note": "Backdated increment"})
    assert created.status_code == 201, created.text
    adjustment_id = created.json()["id"]
    listed = client.get(f"/api/people/payroll/adjustments?employee_id={employee.id}")
    assert listed.status_code == 200
    assert listed.json()["items"][0]["adjustment_type"] == "ARREAR"
    approved = client.post(f"/api/people/payroll/adjustments/{adjustment_id}/approve")
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "APPROVED"


def test_approved_payroll_adjustments_change_payroll_totals(client, db):
    user = register_company(client, db)
    employee = m.Employee(organization_id=user.organization_id, user_id=user.id, employee_number="CALC-ADJ", status="ACTIVE")
    db.add(employee)
    db.flush()
    salary = m.SalaryStructure(
        employee_id=employee.id,
        organization_id=user.organization_id,
        currency="INR",
        components={"basic": 10000},
        effective_from=datetime(2026, 10, 1),
    )
    db.add(salary)
    db.add_all([
        m.PayrollAdjustment(organization_id=user.organization_id, employee_id=employee.id, adjustment_type="ARREAR", amount=5000, period_year=2026, period_month=10, status="APPROVED"),
        m.PayrollAdjustment(organization_id=user.organization_id, employee_id=employee.id, adjustment_type="LOP", amount=1000, period_year=2026, period_month=10, status="APPROVED"),
    ])
    db.commit()
    run = client.post("/api/people/payroll/runs", json={"period_start": "2026-10-01T00:00:00+05:30", "period_end": "2026-10-31T23:59:59+05:30"})
    assert run.status_code == 201, run.text
    calculated = client.post(f"/api/people/payroll/runs/{run.json()['id']}/calculate")
    assert calculated.status_code == 200, calculated.text
    assert calculated.json()["totals"]["gross"] == 15000
    assert calculated.json()["totals"]["net"] == 14000


def test_employee_pf_profile_is_saved_and_listed(client, db):
    user = register_company(client, db)
    employee = m.Employee(organization_id=user.organization_id, user_id=user.id, employee_number="PF-EMP", status="ACTIVE")
    db.add(employee)
    db.commit()
    saved = client.put(f"/api/statutory/pf/employee-profiles/{employee.id}", json={"uan": "100012345678", "pf_number": "MH/123/456", "esi_number": "ESI-001", "pf_eligible": True})
    assert saved.status_code == 200, saved.text
    assert saved.json()["uan"] == "100012345678"
    listed = client.get("/api/statutory/pf/employee-profiles")
    assert listed.status_code == 200
    assert listed.json()["items"][0]["pf_number"] == "MH/123/456"


def test_leave_policy_configuration_rules_are_persisted(client, db):
    register_company(client, db)
    created = client.post(
        "/api/people/leave/policies",
        json={"name": "Earned Leave", "leave_type": "EARNED", "annual_days": 24, "grant_frequency": "MONTHLY", "carry_forward_days": 10, "weekend_rule": "EXCLUDE_WEEKENDS", "prorate_enabled": True, "year_end_action": "CARRY_FORWARD"},
    )
    assert created.status_code == 201, created.text
    details = client.get(f"/api/people/leave/policies/{created.json()['id']}")
    assert details.status_code == 200
    assert details.json()["grant_frequency"] == "MONTHLY"
    assert details.json()["carry_forward_days"] == 10
    assert details.json()["weekend_rule"] == "EXCLUDE_WEEKENDS"
    assert details.json()["prorate_enabled"] is True
    assert details.json()["year_end_action"] == "CARRY_FORWARD"


def test_leave_policy_excluding_weekends_limits_requested_days(client, db):
    user = register_company(client, db)
    policy = m.LeavePolicy(organization_id=user.organization_id, name="Working Days", leave_type="ANNUAL", annual_days=10, weekend_rule="EXCLUDE_WEEKENDS")
    employee = m.Employee(organization_id=user.organization_id, user_id=user.id, employee_number="LEAVE-WE", status="ACTIVE")
    db.add_all([policy, employee])
    db.commit()
    response = client.post(f"/api/people/employees/{employee.id}/leave", json={"policy_id": policy.id, "start_date": "2026-10-02T00:00:00+05:30", "end_date": "2026-10-04T00:00:00+05:30", "days": 1, "reason": "Working-day leave"})
    assert response.status_code == 201, response.text
    rejected = client.post(f"/api/people/employees/{employee.id}/leave", json={"policy_id": policy.id, "start_date": "2026-10-02T00:00:00+05:30", "end_date": "2026-10-04T00:00:00+05:30", "days": 2, "reason": "Over request"})
    assert rejected.status_code == 422


def test_prorated_leave_policy_uses_join_month_allowance(client, db):
    user = register_company(client, db)
    policy = m.LeavePolicy(organization_id=user.organization_id, name="Prorated", leave_type="ANNUAL", annual_days=12, prorate_enabled=True)
    employee = m.Employee(organization_id=user.organization_id, user_id=user.id, employee_number="LEAVE-PR", status="ACTIVE", joined_at=datetime(2026, 10, 15))
    db.add_all([policy, employee])
    db.commit()
    accepted = client.post(f"/api/people/employees/{employee.id}/leave", json={"policy_id": policy.id, "start_date": "2026-11-01T00:00:00+05:30", "end_date": "2026-11-03T00:00:00+05:30", "days": 3, "reason": "Within prorated balance"})
    assert accepted.status_code == 201, accepted.text
    rejected = client.post(f"/api/people/employees/{employee.id}/leave", json={"policy_id": policy.id, "start_date": "2026-12-01T00:00:00+05:30", "end_date": "2026-12-04T00:00:00+05:30", "days": 4, "reason": "Beyond prorated balance"})
    assert rejected.status_code == 422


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


def test_performance_cycle_requires_positive_duration():
    from datetime import datetime, timezone

    starts_at = datetime(2026, 1, 1, tzinfo=timezone.utc)
    try:
        validate_performance_cycle(starts_at, starts_at)
    except Exception as exc:
        assert "after its start" in exc.detail
    else:
        raise AssertionError("Expected performance cycle duration validation")


def test_statutory_calculators_are_transport_independent():
    hra = calculate_hra_values(50000, 20000, 18000, "METRO", 12)
    pf = calculate_pf_values(20000, 15000, True, 0.12, 0.12, 0.0833, 2)

    assert hra["exempt_hra"] == 156000.0
    assert hra["taxable_hra"] == 84000.0
    assert pf["pensionable_wage_monthly"] == 15000.0
    assert pf["period"]["employee_pf"] == 3600.0


def test_pf_row_validation_normalizes_rows_and_detects_duplicates():
    rows = [
        s.PfMonthlyInputRow(employee_number="E-1", gross_basic_monthly=20000, working_days=26),
        s.PfMonthlyInputRow(employee_number="E-1", gross_basic_monthly=20000, working_days=26),
    ]
    result = validate_pf_rows(rows, 15000, True, 0.12, 0.12)

    assert result["valid"] == 1
    assert result["invalid"] == 1
    assert "Duplicate employee number in upload" in result["errors"][0]["errors"]
