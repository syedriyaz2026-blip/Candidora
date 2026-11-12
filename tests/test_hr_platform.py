import base64
import io
import zipfile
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


def test_dynamic_form_submission_validation_and_transition(client, db):
    register_company(client, db)
    created = client.put(
        "/api/forms",
        json={
            "code": "EXPENSE",
            "name": "Expense claim",
            "fields": [{"name": "amount", "type": "number", "required": True}],
            "transitions": [{"name": "APPROVED"}],
        },
    )
    assert created.status_code == 200, created.text
    form_id = created.json()["id"]
    fields = client.get(f"/api/forms/{form_id}/fields")
    assert fields.status_code == 200, fields.text
    assert fields.json()["items"][0]["name"] == "amount"
    assert client.get(f"/api/forms/{form_id}/validations").status_code == 200
    assert client.get(f"/api/forms/{form_id}/transitions").json()["items"][0]["name"] == "APPROVED"
    self_service_forms = client.get("/api/people/self-service/hr-forms")
    assert self_service_forms.status_code == 200
    assert self_service_forms.json()["items"][0]["code"] == "EXPENSE"
    invalid = client.post(f"/api/forms/{form_id}/submissions", json={"values": {}})
    assert invalid.status_code == 422
    submitted = client.post(f"/api/forms/{form_id}/submissions", json={"values": {"amount": 1250}})
    assert submitted.status_code == 201, submitted.text
    submission_id = submitted.json()["id"]
    transitioned = client.post(
        f"/api/forms/submissions/{submission_id}/transition", json={"transition": "APPROVED", "note": "Checked"}
    )
    assert transitioned.status_code == 200, transitioned.text
    assert transitioned.json()["status"] == "APPROVED"


def test_employee_assets_projects_and_document_upload_lifecycle(client, db):
    user = register_company(client, db)
    employee = m.Employee(
        organization_id=user.organization_id, user_id=user.id, employee_number="HRMS-DETAILS", status="ACTIVE"
    )
    db.add(employee)
    db.commit()
    asset = client.post(
        f"/api/people/employees/{employee.id}/assets",
        json={
            "employee_id": employee.id,
            "asset_code": "LAP-001",
            "asset_type": "Laptop",
            "description": "Development laptop",
            "issued_at": "2026-11-01T00:00:00+05:30",
        },
    )
    assert asset.status_code == 201, asset.text
    returned = client.post(f"/api/people/employees/assets/{asset.json()['id']}/return")
    assert returned.status_code == 200 and returned.json()["status"] == "RETURNED"
    project = client.post(
        f"/api/people/employees/{employee.id}/projects",
        json={
            "employee_id": employee.id,
            "project_code": "P-1",
            "project_name": "Migration",
            "role": "Engineer",
            "starts_at": "2026-11-01T00:00:00+05:30",
        },
    )
    assert project.status_code == 201, project.text
    removed = client.delete(f"/api/people/employees/projects/{project.json()['id']}")
    assert removed.status_code == 200 and removed.json()["status"] == "REMOVED"
    uploaded = client.post(
        f"/api/people/employees/{employee.id}/documents/upload",
        json={"document_type": "ID", "file_name": "id.txt", "base64_data": "aGVsbG8="},
    )
    assert uploaded.status_code == 201, uploaded.text
    downloaded = client.get(f"/api/people/employees/{employee.id}/documents/{uploaded.json()['id']}/download")
    assert downloaded.status_code == 200 and downloaded.content == b"hello"
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("passport.txt", "passport")
        bundle.writestr("address.txt", "address")
    bulk = client.post(
        f"/api/people/employees/{employee.id}/documents/bulk-upload",
        json={
            "document_type": "SUPPORTING",
            "file_name": "documents.zip",
            "base64_data": base64.b64encode(archive.getvalue()).decode(),
        },
    )
    assert bulk.status_code == 201, bulk.text
    assert bulk.json()["count"] == 2
    infected_archive = io.BytesIO()
    with zipfile.ZipFile(infected_archive, "w") as bundle:
        bundle.writestr(
            "suspicious.txt",
            b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*",
        )
    infected = client.post(
        f"/api/people/employees/{employee.id}/documents/bulk-upload",
        json={
            "document_type": "SUPPORTING",
            "file_name": "infected.zip",
            "base64_data": base64.b64encode(infected_archive.getvalue()).decode(),
        },
    )
    assert infected.status_code == 422 and "security scanner" in infected.json()["detail"]
    listed = client.get("/api/people/document-center")
    assert listed.status_code == 200 and len(listed.json()["items"]) == 3
    deleted = client.delete(f"/api/people/documents/{uploaded.json()['id']}")
    assert deleted.status_code == 200 and deleted.json()["status"] == "DELETED"


def test_employee_profile_card_sections_are_scoped_and_lifecycle_managed(client, db):
    user = register_company(client, db)
    employee = m.Employee(
        organization_id=user.organization_id, user_id=user.id, employee_number="PROFILE-CARDS", status="ACTIVE"
    )
    db.add(employee)
    db.commit()
    saved = client.put(
        f"/api/people/employees/{employee.id}/profile-sections/bank",
        json={"account_number": "LOCAL-001", "ifsc": "TEST0001"},
    )
    assert saved.status_code == 200, saved.text
    loaded = client.get(f"/api/people/employees/{employee.id}/profile-sections/bank")
    assert loaded.status_code == 200 and loaded.json()["data"]["account_number"] == "LOCAL-001"
    deleted = client.delete(f"/api/people/employees/{employee.id}/profile-sections/bank")
    assert deleted.status_code == 200 and deleted.json()["data"] == {}
    transfer = client.post(
        f"/api/people/employees/{employee.id}/transfers",
        json={"effective_at": "2026-11-15T00:00:00+05:30", "reason": "Career move"},
    )
    assert transfer.status_code == 201, transfer.text
    history = client.get(f"/api/people/employees/{employee.id}/transfers")
    assert history.status_code == 200 and history.json()["items"][0]["reason"] == "Career move"
    transaction_id = history.json()["items"][0]["transaction_id"]
    changed = client.put(
        f"/api/people/employees/{employee.id}/transfers/{transaction_id}",
        json={"effective_at": "2026-11-20T00:00:00+05:30", "reason": "Updated move"},
    )
    assert changed.status_code == 200 and changed.json()["transaction"]["reason"] == "Updated move"
    removed_transaction = client.delete(f"/api/people/employees/{employee.id}/transfers/{transaction_id}")
    assert removed_transaction.status_code == 200 and removed_transaction.json()["status"] == "DELETED"


def test_self_service_pre_onboarding_profile_and_document_flow(client, db):
    user = register_company(client, db)
    employee = m.Employee(
        organization_id=user.organization_id,
        user_id=user.id,
        employee_number="SELF-ONBOARDING",
        status="ONBOARDING",
    )
    db.add(employee)
    db.commit()

    saved = client.put(
        "/api/people/self-service/onboarding",
        json={
            "first_name": "Riya",
            "last_name": "Shah",
            "full_name": "Riya Shah",
            "permanent_address": "Bengaluru",
            "same_as_permanent_address": True,
            "joining_date": "2026-12-01T00:00:00+05:30",
            "laptop_required": True,
        },
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["review"]["present_address"] == "Bengaluru"

    section = client.put(
        "/api/people/self-service/profile-sections/family",
        json={"members": [{"name": "Parent", "relationship": "PARENT"}]},
    )
    assert section.status_code == 200, section.text
    loaded = client.get("/api/people/self-service/profile-sections/family")
    assert loaded.status_code == 200 and loaded.json()["data"]["members"][0]["relationship"] == "PARENT"

    uploaded = client.post(
        "/api/people/self-service/onboarding/documents",
        json={
            "document_type": "IDENTITY",
            "file_name": "identity.txt",
            "base64_data": base64.b64encode(b"identity-document").decode(),
        },
    )
    assert uploaded.status_code == 201, uploaded.text
    assert db.scalar(select(m.EmployeeDocument).where(m.EmployeeDocument.employee_id == employee.id))
    blocked = client.post(
        "/api/people/self-service/onboarding/documents",
        json={
            "document_type": "IDENTITY",
            "file_name": "suspicious.txt",
            "base64_data": base64.b64encode(
                b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"
            ).decode(),
        },
    )
    assert blocked.status_code == 422 and "security scanner" in blocked.json()["detail"]

    reimbursement = client.post(
        "/api/people/self-service/reimbursements",
        json={"amount": 1250, "period_year": 2026, "period_month": 12, "note": "Joining travel expense"},
    )
    assert reimbursement.status_code == 201, reimbursement.text
    assert reimbursement.json()["status"] == "PENDING"
    reimbursement_list = client.get("/api/people/self-service/reimbursements")
    assert reimbursement_list.status_code == 200 and len(reimbursement_list.json()["items"]) == 1

    employee.status = "ACTIVE"
    db.commit()
    locked = client.put(
        "/api/people/self-service/onboarding",
        json={"first_name": "Updated", "full_name": "Updated Name"},
    )
    assert locked.status_code == 409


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
    history = client.get(f"/api/people/leave/employees/{employee.id}/history")
    assert history.status_code == 200 and history.json()["items"][0]["days"] == 2
    summary = client.get(f"/api/people/leave/employees/{employee.id}/summary")
    assert summary.status_code == 200 and summary.json()["pending_days"] == 2
    encashment = client.post(
        "/api/people/leave/encashments",
        json={"employee_id": employee.id, "policy_id": policy.id, "leave_year": 2026, "days": 3, "daily_rate": 2500},
    )
    assert encashment.status_code == 201, encashment.text
    assert encashment.json()["amount"] == 7500
    decided_encashment = client.post(
        f"/api/people/leave/encashments/{encashment.json()['id']}/decision",
        json={"decision": "APPROVED", "note": "Approved for payroll"},
    )
    assert decided_encashment.status_code == 200 and decided_encashment.json()["status"] == "APPROVED"
    batch = client.post(
        "/api/people/leave/grants/batch",
        json={
            "items": [
                {
                    "employee_id": employee.id,
                    "policy_id": policy.id,
                    "grant_year": 2026,
                    "days": 2,
                    "reason": "Correction",
                }
            ]
        },
    )
    assert batch.status_code == 201 and batch.json()["count"] == 1
    rollback = client.post("/api/people/leave/grants/rollback", json={"grant_year": 2026, "policy_id": policy.id})
    assert rollback.status_code == 200 and rollback.json()["rolled_back"] == 1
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


def test_leave_calendar_returns_approved_leave_and_holidays(client, db):
    user = register_company(client, db)
    employee = m.Employee(
        organization_id=user.organization_id, user_id=user.id, employee_number="CAL-1", status="ACTIVE"
    )
    policy = m.LeavePolicy(organization_id=user.organization_id, name="Annual", leave_type="Annual", annual_days=20)
    db.add_all([employee, policy])
    db.flush()
    db.add(
        m.LeaveRequest(
            employee_id=employee.id,
            policy_id=policy.id,
            start_date=datetime(2026, 5, 4),
            end_date=datetime(2026, 5, 5),
            days=2,
            status="APPROVED",
            reason="Vacation",
        )
    )
    db.add(
        m.StatutoryHoliday(
            organization_id=user.organization_id, holiday_date=datetime(2026, 5, 1), name="Labour Day", state="ALL"
        )
    )
    db.commit()
    response = client.get("/api/people/leave/calendar?year=2026")
    assert response.status_code == 200, response.text
    assert response.json()["leave"][0]["employee_number"] == "CAL-1"
    assert response.json()["holidays"][0]["name"] == "Labour Day"


def test_compliance_todo_returns_pending_local_work(client, db):
    user = register_company(client, db)
    employee = m.Employee(
        organization_id=user.organization_id, user_id=user.id, employee_number="TODO-1", status="ACTIVE"
    )
    db.add(employee)
    db.flush()
    db.add(
        m.EmployeeDocument(
            employee_id=employee.id,
            organization_id=user.organization_id,
            document_type="PAN",
            storage_key="local/pan",
            status="PENDING",
        )
    )
    db.commit()
    response = client.get("/api/people/compliance/todo")
    assert response.status_code == 200, response.text
    assert response.json()["items"][0]["type"] == "DOCUMENT_REVIEW"


def test_compliance_todo_job_uses_local_worker_queue(client, db):
    register_company(client, db)
    started = client.post("/api/people/compliance/todo/jobs")
    assert started.status_code == 202, started.text
    job_id = started.json()["job_id"]
    from workers.runner import execute_task

    execute_task(job_id)
    status = client.get(f"/api/people/compliance/todo/jobs/{job_id}")
    assert status.status_code == 200, status.text
    assert status.json()["status"] == "COMPLETED"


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
    declined_missing = client.post("/api/people/offers/missing-offer/decline", json={"reason": "No longer needed"})
    assert declined_missing.status_code == 404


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


def test_confirmed_employee_letter_can_be_released_once(client, db):
    user = register_company(client, db)
    employee = m.Employee(
        organization_id=user.organization_id,
        user_id=user.id,
        employee_number="EMP-LETTER",
        status="ACTIVE",
        profile={"confirmation_decision": "CONFIRM"},
    )
    db.add(employee)
    db.commit()
    released = client.post(
        f"/api/people/employees/{employee.id}/confirmation/letters/release",
        json={"letter_type": "CONFIRMATION", "note": "Approved"},
    )
    assert released.status_code == 200, released.text
    duplicate = client.post(
        f"/api/people/employees/{employee.id}/confirmation/letters/release", json={"letter_type": "CONFIRMATION"}
    )
    assert duplicate.status_code == 409
    report = client.get("/api/people/confirmation/report")
    assert report.status_code == 200
    assert report.json()["decisions"]["CONFIRM"] == 1
    assert report.json()["letters_released"] == 1
    available = client.get("/api/people/self-service/confirmation/letters")
    assert available.status_code == 200
    assert available.json()["items"][0]["letter_type"] == "CONFIRMATION"
    signed = client.post("/api/people/self-service/confirmation/letters/CONFIRMATION/sign", json={})
    assert signed.status_code == 200, signed.text
    assert signed.json()["signed_by"] == user.id
    duplicate_sign = client.post("/api/people/self-service/confirmation/letters/CONFIRMATION/sign", json={})
    assert duplicate_sign.status_code == 409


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
    employee = m.Employee(
        organization_id=user.organization_id, user_id=user.id, employee_number="EMP-REG", status="ACTIVE"
    )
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
    hierarchy = client.put(
        "/api/statutory/configurations",
        json={
            "config_type": "HIERARCHY",
            "code": "REGION",
            "name": "Regional hierarchy",
            "settings": {"parents": ["STATE"]},
        },
    )
    assert hierarchy.status_code == 200, hierarchy.text
    assert any(
        item["config_type"] == "HIERARCHY" for item in client.get("/api/statutory/configurations").json()["items"]
    )
    dashboard = client.get("/api/statutory/dashboard")
    assert dashboard.status_code == 200
    assert dashboard.json()["configured"] == 2


def test_statutory_configuration_mapping_and_archive_are_local(client, db):
    register_company(client, db)
    saved = client.put(
        "/api/statutory/configurations",
        json={"config_type": "HIERARCHY", "code": "STATE", "name": "State mapping", "settings": {}},
    )
    assert saved.status_code == 200, saved.text
    configuration_id = saved.json()["id"]
    mapped = client.put(
        "/api/statutory/configuration-mappings",
        json={"configuration_id": configuration_id, "mappings": [{"location_code": "BLR", "state": "KA"}]},
    )
    assert mapped.status_code == 200, mapped.text
    assert client.get("/api/statutory/configuration-mappings").json()["items"][0]["mappings"][0]["state"] == "KA"
    archived = client.delete(f"/api/statutory/configurations/{configuration_id}")
    assert archived.status_code == 200
    assert archived.json()["active"] is False


def test_statutory_configuration_bulk_archive_is_organization_scoped(client, db):
    register_company(client, db)
    first = client.put(
        "/api/statutory/configurations",
        json={"config_type": "LAW", "code": "ESI", "name": "Employee State Insurance", "settings": {}},
    )
    second = client.put(
        "/api/statutory/configurations",
        json={"config_type": "ACT", "code": "ACT-1", "name": "Local Act", "settings": {}},
    )
    result = client.post(
        "/api/statutory/configurations/bulk-archive", json={"ids": [first.json()["id"], second.json()["id"], "missing"]}
    )
    assert result.status_code == 200
    assert result.json()["count"] == 2
    listed = client.get("/api/statutory/configurations")
    assert all(item["active"] is False for item in listed.json()["items"])


def test_statutory_upload_template_lifecycle_is_local(client, db):
    register_company(client, db)
    saved = client.put(
        "/api/statutory/upload-templates",
        json={
            "code": "PF_IMPORT",
            "name": "PF import template",
            "file_name": "pf.csv",
            "content_type": "text/csv",
            "content_base64": "ZW1wbG95ZWVfbnVtYmVyLGJhc2ljCg==",
        },
    )
    assert saved.status_code == 200, saved.text
    blocked = client.put(
        "/api/statutory/upload-templates",
        json={
            "code": "MALWARE",
            "name": "Blocked template",
            "file_name": "suspicious.txt",
            "content_base64": base64.b64encode(
                b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"
            ).decode(),
        },
    )
    assert blocked.status_code == 422 and "security scanner" in blocked.json()["detail"]
    template_id = saved.json()["id"]
    listed = client.get("/api/statutory/upload-templates")
    assert listed.status_code == 200
    assert listed.json()["items"][0]["file_name"] == "pf.csv"
    detail = client.get(f"/api/statutory/upload-templates/{template_id}")
    assert detail.json()["settings"]["content_base64"].startswith("ZW1wbG95")
    archived = client.delete(f"/api/statutory/upload-templates/{template_id}")
    assert archived.status_code == 200


def test_statutory_register_report_configuration_copy_and_preview_are_local(client, db):
    register_company(client, db)
    source = client.put(
        "/api/statutory/register-configurations",
        json={
            "config_type": "REGISTER",
            "code": "PF_REG",
            "name": "PF register",
            "settings": {"columns": ["employee_number"], "preview_rows": [{"employee_number": "E1"}]},
        },
    )
    target = client.put(
        "/api/statutory/register-configurations",
        json={"config_type": "REGISTER", "code": "PF_REG_COPY", "name": "PF register copy", "settings": {}},
    )
    assert source.status_code == 200 and target.status_code == 200
    copied = client.post(
        "/api/statutory/register-configurations/copy",
        json={"source_id": source.json()["id"], "target_id": target.json()["id"]},
    )
    assert copied.status_code == 200
    preview = client.post(
        f"/api/statutory/register-configurations/{target.json()['id']}/preview", json={"filters": {"year": 2026}}
    )
    assert preview.status_code == 200
    assert preview.json()["columns"] == ["employee_number"]


def test_statutory_report_subheader_lifecycle_is_local(client, db):
    register_company(client, db)
    report = client.put(
        "/api/statutory/register-configurations",
        json={"config_type": "REPORT", "code": "PF_REPORT", "name": "PF report", "settings": {}},
    )
    assert report.status_code == 200
    configuration_id = report.json()["id"]
    saved = client.put(
        f"/api/statutory/register-configurations/{configuration_id}/subheaders",
        json={"items": [{"id": "h1", "label": "Employee summary"}]},
    )
    assert saved.status_code == 200
    assert (
        client.get(f"/api/statutory/register-configurations/{configuration_id}/subheaders").json()["items"][0]["label"]
        == "Employee summary"
    )
    deleted = client.delete(f"/api/statutory/register-configurations/{configuration_id}/subheaders/h1")
    assert deleted.status_code == 200


def test_statutory_company_law_details_and_central_view_are_local(client, db):
    register_company(client, db)
    saved = client.put(
        "/api/statutory/company-law-details",
        json={
            "location_id": "loc-1",
            "location_code": "BLR",
            "location_name": "Bengaluru",
            "state": "KA",
            "financial_year": 2026,
            "laws": [{"code": "PF", "enabled": True}],
        },
    )
    assert saved.status_code == 200, saved.text
    listed = client.get("/api/statutory/company-law-details?location_id=loc-1")
    assert listed.status_code == 200, listed.text
    assert listed.json()["items"][0]["laws"][0]["code"] == "PF"
    central = client.get("/api/statutory/statutory-central?financial_year=2026")
    assert central.status_code == 200
    assert central.json()["items"][0]["location_code"] == "BLR"


def test_admin_calendar_uses_local_holidays_and_approved_leave(client, db):
    user = register_company(client, db)
    assign_role_to_user(db, user.id, "super_admin", is_primary=True)
    employee = m.Employee(
        organization_id=user.organization_id, user_id=user.id, employee_number="EMP-CAL", status="ACTIVE"
    )
    db.add(employee)
    db.add(
        m.StatutoryHoliday(
            organization_id=user.organization_id,
            holiday_date=datetime(2026, 12, 25),
            name="Local holiday",
            state="ALL",
            active=True,
        )
    )
    db.commit()
    calendar = client.get("/api/admin/calendar?year=2026&month=12")
    assert calendar.status_code == 200, calendar.text
    assert any(item["type"] == "HOLIDAY" for item in calendar.json()["items"])


def test_statutory_todo_list_and_run_are_local(client, db):
    register_company(client, db)
    todo = client.get("/api/statutory/todo")
    assert todo.status_code == 200
    run = client.post("/api/statutory/todo/run", json={})
    assert run.status_code == 200
    assert "processed_ids" in run.json()


def test_statutory_location_import_preview_and_commit_are_local(client, db):
    register_company(client, db)
    rows = [{"code": "MUM", "name": "Mumbai", "state": "MH", "address": "Local office", "active": True}]
    preview = client.post("/api/statutory/locations/import", json={"rows": rows, "dry_run": True})
    assert preview.status_code == 200
    assert preview.json()["committed"] is False
    committed = client.post("/api/statutory/locations/import", json={"rows": rows, "dry_run": False})
    assert committed.status_code == 200
    assert committed.json()["committed"] is True
    assert client.get("/api/statutory/locations").json()["items"][0]["code"] == "MUM"


def test_statutory_attendance_import_preview_and_commit_are_local(client, db):
    user = register_company(client, db)
    employee = m.Employee(
        organization_id=user.organization_id, user_id=user.id, employee_number="EMP-ATT-IMP", status="ACTIVE"
    )
    db.add(employee)
    db.commit()
    rows = [
        {
            "employee_number": "EMP-ATT-IMP",
            "work_date": "2026-11-01T00:00:00+00:00",
            "status": "PRESENT",
            "hours": 8,
            "note": "Local statutory import",
        }
    ]
    preview = client.post("/api/statutory/attendance/import", json={"rows": rows, "dry_run": True})
    assert preview.status_code == 200
    assert preview.json()["committed"] is False
    committed = client.post("/api/statutory/attendance/import", json={"rows": rows, "dry_run": False})
    assert committed.status_code == 200, committed.text
    assert committed.json()["committed"] is True
    record = db.scalar(select(m.AttendanceRecord).where(m.AttendanceRecord.employee_id == employee.id))
    assert record and record.source == "STATUTORY_IMPORT"


def test_statutory_document_zip_and_payroll_migration_details_are_local(client, db):
    user = register_company(client, db)
    employee = m.Employee(
        organization_id=user.organization_id, user_id=user.id, employee_number="EMP-DOC-ZIP", status="ACTIVE"
    )
    db.add(employee)
    db.commit()
    uploaded = client.post(
        "/api/statutory/documents",
        json={
            "employee_id": employee.id,
            "document_type": "PF_NOTICE",
            "file_name": "notice.txt",
            "content_base64": base64.b64encode(b"local notice").decode(),
        },
    )
    assert uploaded.status_code == 201, uploaded.text
    archive = client.post("/api/statutory/documents/download-zip", json={"document_ids": [uploaded.json()["id"]]})
    assert archive.status_code == 200
    assert archive.headers["content-type"] == "application/zip"
    migration = client.get("/api/statutory/payroll-migration-details")
    assert migration.status_code == 200
    assert "items" in migration.json()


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


def test_it_calculator_components_are_available_locally(client, db):
    register_company(client, db)
    response = client.post("/api/statutory/it/components", json=[{"amount": "120000"}])
    assert response.status_code == 200, response.text
    items = response.json()["items"]
    assert items and items[0]["category"] == "HRA"
    assert items[0]["amount"] == "120000"
    components = client.post("/api/statutory/it/components", json=[])
    assert components.status_code == 200, components.text
    assert {item["category"] for item in components.json()["items"]} >= {"HRA", "SECTION_80C", "SECTION_24"}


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


def test_geofence_error_is_recorded_in_local_audit(client, db):
    user = register_company(client, db)
    db.add(m.Employee(organization_id=user.organization_id, user_id=user.id, employee_number="GEO-1", status="ACTIVE"))
    db.commit()
    recorded = client.post(
        "/api/people/attendance/geofence-errors",
        json={"latitude": 12.97, "longitude": 77.59, "message": "Outside office perimeter"},
    )
    assert recorded.status_code == 201
    errors = client.get("/api/people/attendance/geofence-errors")
    assert errors.status_code == 200 and errors.json()["items"][0]["detail"]["message"] == "Outside office perimeter"


def test_pf_working_and_challan_calculations_are_deterministic():
    totals = calculate_pf_working_totals(
        [{"employee_pf": 1800, "employer_pf": 1800}, {"employee_pf": 1200, "employer_pf": 1200}]
    )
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
    assert working.json()["totals"] == {
        "employees": 1,
        "employee_pf": 1800.0,
        "employer_pf": 1800.0,
        "employer_eps": 1249.5,
        "employer_epf": 550.5,
    }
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
    portal_ready = client.post(f"/api/statutory/pf/monthly-batches/{batch_id}/portal-submission-ready")
    assert portal_ready.status_code == 200, portal_ready.text
    assert portal_ready.json() == {
        "id": batch_id,
        "status": "PORTAL_SUBMISSION_READY",
        "local_only": True,
        "filing_status": "UNVERIFIED",
        "payment_status": "UNVERIFIED",
        "government_filing_verified": False,
        "provider_payment_verified": False,
    }
    years = client.get("/api/statutory/payroll-financial-years")
    assert years.status_code == 200 and years.json()["items"][0]["label"] == "2026-27"
    months = client.get("/api/statutory/payroll-months?financial_year=2026")
    assert months.status_code == 200 and months.json()["items"][0]["month"] == 10


def test_pf_portal_credentials_are_stored_without_returning_secret(client, db):
    register_company(client, db)
    saved = client.put(
        "/api/statutory/pf/portal-credentials",
        json={"portal": "EPFO", "username": "employer-1", "password": "very-secret"},
    )
    assert saved.status_code == 200, saved.text
    assert "password" not in saved.json()
    listed = client.get("/api/statutory/pf/portal-credentials")
    assert listed.status_code == 200
    assert listed.json()["items"] == [
        {"id": saved.json()["id"], "portal": "EPFO", "username": "employer-1", "configured": True, "active": True}
    ]


def test_salary_revision_history_and_release_lifecycle(client, db):
    user = register_company(client, db)
    employee = m.Employee(
        organization_id=user.organization_id, user_id=user.id, employee_number="SAL-1", status="ACTIVE"
    )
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
    ctc = client.get(f"/api/people/employees/{employee.id}/ctc")
    assert ctc.status_code == 200, ctc.text
    assert ctc.json()["monthly_gross"] == 60000
    assert ctc.json()["annual_ctc"] == 720000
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


def test_statutory_financial_year_and_location_exclusion_lifecycle_is_local(client, db):
    register_company(client, db)
    location = client.put(
        "/api/statutory/locations",
        json={"code": "BLR", "name": "Bengaluru", "state": "KA", "address": "Local office", "active": True},
    )
    assert location.status_code == 200
    location_id = location.json()["id"]
    saved_year = client.put("/api/statutory/financial-years", json={"start_year": 2026, "active": True})
    assert saved_year.status_code == 200
    assert any(row["start_year"] == 2026 for row in client.get("/api/statutory/financial-years").json()["items"])
    excluded = client.put(
        "/api/statutory/location-exclusions",
        json={"location_id": location_id, "excluded": True, "reason": "No establishment registration"},
    )
    assert excluded.status_code == 200
    exclusions = client.get("/api/statutory/location-exclusions")
    assert exclusions.status_code == 200, exclusions.text
    item = next(row for row in exclusions.json()["items"] if row["location_id"] == location_id)
    assert item["excluded"] is True
    assert item["reason"] == "No establishment registration"


def test_employee_mandatory_activity_status_is_local_and_organization_scoped(client, db):
    user = register_company(client, db)
    employee = m.Employee(
        organization_id=user.organization_id,
        user_id=user.id,
        employee_number="EMP-MANDATORY",
        status="ACTIVE",
        profile={},
    )
    db.add(employee)
    db.commit()
    saved = client.put(
        f"/api/people/employees/{employee.id}/mandatory-activity-status",
        json={
            "items": [{"code": "KYC", "name": "KYC verification", "status": "COMPLETED", "note": "Verified locally"}]
        },
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["complete"] is True
    listed = client.get(f"/api/people/employees/{employee.id}/mandatory-activity-status")
    assert listed.status_code == 200
    assert listed.json()["items"][0]["code"] == "KYC"


def test_employee_dynamic_parameters_and_internal_external_classification_are_local(client, db):
    user = register_company(client, db)
    employee = m.Employee(
        organization_id=user.organization_id,
        user_id=user.id,
        employee_number="EMP-DYNAMIC",
        status="ACTIVE",
        employment_type="CONTRACT",
        profile={},
    )
    db.add(employee)
    db.commit()
    saved = client.post(
        f"/api/people/employees/{employee.id}/custom-parameters", json={"badge_color": "blue", "legacy_code": "L-1"}
    )
    assert saved.status_code == 200
    assert (
        client.get(f"/api/people/employees/{employee.id}/custom-parameters").json()["parameters"]["legacy_code"]
        == "L-1"
    )
    classification = client.get(f"/api/people/employees/{employee.id}/internal-external")
    assert classification.status_code == 200
    assert classification.json()["classification"] == "EXTERNAL"


def test_employee_salary_data_current_and_effective_date_views_are_local(client, db):
    user = register_company(client, db)
    employee = m.Employee(
        organization_id=user.organization_id, user_id=user.id, employee_number="EMP-SAL-DATA", status="ACTIVE"
    )
    db.add(employee)
    db.commit()
    saved = client.post(
        f"/api/people/employees/{employee.id}/salary",
        json={
            "currency": "INR",
            "components": {"basic": 50000, "deduction_tax": 5000},
            "effective_from": "2026-01-01T00:00:00+00:00",
        },
    )
    assert saved.status_code == 201, saved.text
    listed = client.get(f"/api/people/employees/{employee.id}/salary-data")
    assert listed.status_code == 200
    assert listed.json()["items"][0]["components"]["basic"] == 50000
    current = client.get(f"/api/people/employees/{employee.id}/salary-data/current")
    assert current.json()["current"]["id"] == listed.json()["items"][0]["id"]


def test_employee_final_update_commits_profile_and_status_locally(client, db):
    user = register_company(client, db)
    employee = m.Employee(
        organization_id=user.organization_id,
        user_id=user.id,
        employee_number="EMP-FINAL",
        status="ONBOARDING",
        profile={},
    )
    db.add(employee)
    db.commit()
    result = client.post(
        f"/api/people/employees/{employee.id}/final-update",
        json={"profile": {"bank_account_last4": "1234"}, "status": "ACTIVE"},
    )
    assert result.status_code == 200, result.text
    assert result.json()["status"] == "ACTIVE"
    assert result.json()["profile"]["bank_account_last4"] == "1234"


def test_employee_master_dropdowns_and_series_are_local(client, db):
    user = register_company(client, db)
    db.add(
        m.Employee(organization_id=user.organization_id, user_id=user.id, employee_number="EMP0007", status="ACTIVE")
    )
    db.commit()
    dropdowns = client.get("/api/people/employees/master-dropdowns")
    assert dropdowns.status_code == 200
    assert "statuses" in dropdowns.json()
    series = client.get("/api/people/employees/series?prefix=EMP")
    assert series.status_code == 200
    assert series.json()["next_employee_number"] == "EMP0008"


def test_statutory_dashboard_includes_migrated_workflow_counts(client, db):
    user = register_company(client, db)
    db.add(
        m.StatutoryHoliday(
            organization_id=user.organization_id, holiday_date=datetime(2026, 12, 25), name="Christmas", state="ALL"
        )
    )
    db.add(
        m.PfMonthlyBatch(
            organization_id=user.organization_id,
            period_year=2026,
            period_month=12,
            status="CHALLAN_READY",
            rows=[],
            errors=[],
            totals={"challan": {}},
        )
    )
    db.commit()
    response = client.get("/api/statutory/dashboard")
    assert response.status_code == 200
    assert response.json()["active_holidays"] == 1
    assert response.json()["pf_batches"] == 1


def test_published_statutory_items_are_organization_scoped(client, db):
    user = register_company(client, db)
    db.add(
        m.StatutoryHoliday(
            organization_id=user.organization_id,
            holiday_date=datetime(2026, 12, 25),
            name="Local holiday",
            state="ALL",
            active=True,
        )
    )
    db.commit()
    response = client.get("/api/statutory/published-items?from_date=2026-12-01T00:00:00Z&to_date=2026-12-31T23:59:59Z")
    assert response.status_code == 200, response.text
    assert response.json()["items"][0]["type"] == "HOLIDAY"


def test_legacy_statutory_dashboard_compatibility_reports_are_local(client, db):
    register_company(client, db)
    dashboard = client.post(
        "/api/statutory/compliance-dashboard", json=[{"CompanyID": "legacy-company", "finid": "2026"}]
    )
    assert dashboard.status_code == 200, dashboard.text
    assert dashboard.json()[0]["status"] == 1
    garn = client.post("/api/statutory/garn-report", json=[{"companyID": "legacy-company", "finyear": "2026"}])
    assert garn.status_code == 200, garn.text
    assert garn.json()[0]["status"] in {0, 1}
    registers = client.post("/api/statutory/registers", json=[])
    assert registers.status_code == 200, registers.text
    assert registers.json()[0]["status"] == 1
    calendar = client.post("/api/statutory/status-calendar", json=[{"year": 2026}])
    assert calendar.status_code == 200, calendar.text
    assert calendar.json()[0]["data"]["year"] == 2026
    login = client.post("/api/statutory/validate-login", json=[])
    assert login.status_code == 200, login.text
    assert login.json()[0]["local_only"] is True


def test_statutory_document_catalog_upload_and_download_are_organization_scoped(client, db):
    user = register_company(client, db)
    employee = m.Employee(
        user_id=user.id,
        organization_id=user.organization_id,
        employee_number="STAT-001",
        status="ACTIVE",
        employment_type="FULL_TIME",
    )
    db.add(employee)
    db.commit()
    uploaded = client.post(
        "/api/statutory/documents",
        json={
            "employee_id": employee.id,
            "document_type": "PF_NOTICE",
            "file_name": "notice.txt",
            "sub_directory": "statutory/2026",
            "content_base64": base64.b64encode(b"local statutory notice").decode(),
        },
    )
    assert uploaded.status_code == 201, uploaded.text
    document_id = uploaded.json()["id"]
    listed = client.get("/api/statutory/documents")
    assert listed.status_code == 200
    assert listed.json()["items"][0]["document_type"] == "PF_NOTICE"
    file_list = client.post("/api/statutory/documents/list-files", json={"sub_directory": "statutory/2026"})
    assert file_list.status_code == 200 and file_list.json()["items"][0]["file_name"] == "notice.txt"
    details = client.get(f"/api/statutory/documents/{document_id}")
    assert details.status_code == 200
    downloaded = client.get(f"/api/statutory/documents/{document_id}/download")
    assert downloaded.status_code == 200
    assert downloaded.content == b"local statutory notice"
    deleted = client.delete(f"/api/statutory/documents/{document_id}")
    assert deleted.status_code == 200
    assert client.get(f"/api/statutory/documents/{document_id}").status_code == 404


def test_payroll_component_catalog_is_local_and_organization_scoped(client, db):
    register_company(client, db)
    saved = client.put(
        "/api/people/payroll/components", json={"code": "HRA", "name": "House Rent Allowance", "formula": "basic * 0.4"}
    )
    assert saved.status_code == 200, saved.text
    listed = client.get("/api/people/payroll/components")
    assert listed.status_code == 200 and listed.json()["items"][0]["code"] == "HRA"
    assert listed.json()["local_only"] is True


def test_payroll_month_data_and_logs_are_local(client, db):
    register_company(client, db)
    created = client.post(
        "/api/people/payroll/runs",
        json={"period_start": "2026-11-01T00:00:00+05:30", "period_end": "2026-11-30T23:59:59+05:30"},
    )
    assert created.status_code == 201, created.text
    run_id = created.json()["id"]
    months = client.get("/api/people/payroll/month-data?period_year=2026&period_month=11")
    assert months.status_code == 200 and months.json()["items"][0]["id"] == run_id
    logs = client.get(f"/api/people/payroll/month-logs?run_id={run_id}")
    assert logs.status_code == 200 and logs.json()["local_only"] is True
    locked = client.post(
        f"/api/people/payroll/runs/{run_id}/property-action",
        json={"action_type": "LOCK_PAYROLL", "remarks": "Payroll input closed"},
    )
    assert locked.status_code == 200 and locked.json()["property"]["active"] is True
    released = client.post(
        f"/api/people/payroll/runs/{run_id}/property-action", json={"action_type": "RELEASE_PAYROLL"}
    )
    assert released.status_code == 200 and released.json()["property"]["active"] is False


def test_employee_bulk_import_supports_dry_run_and_commit(client, db):
    user = register_company(client, db)
    template = client.get("/api/people/employees/import-template")
    assert template.status_code == 200 and "employee_number" in template.text
    assert "attachment" in template.headers.get("content-disposition", "")
    payload = {
        "rows": [{"user_id": user.id, "employee_number": "IMPORT-1", "employment_type": "FULL_TIME"}],
        "dry_run": True,
    }
    preview = client.post("/api/people/employees/import", json=payload)
    assert preview.status_code == 200, preview.text
    assert preview.json()["valid"] == 1
    assert db.scalar(select(m.Employee).where(m.Employee.employee_number == "IMPORT-1")) is None
    payload["dry_run"] = False
    committed = client.post("/api/people/employees/import", json=payload)
    assert committed.status_code == 200, committed.text
    assert committed.json()["items"][0]["employee_number"] == "IMPORT-1"


def test_employee_spreadsheet_import_supports_csv_preview(client, db):
    user = register_company(client, db)
    csv_data = f"user_id,employee_number,employment_type\n{user.id},CSV-IMPORT-1,FULL_TIME\n".encode()
    response = client.post(
        "/api/people/employees/import-spreadsheet",
        json={"file_name": "employees.csv", "base64_data": base64.b64encode(csv_data).decode(), "dry_run": True},
    )
    assert response.status_code == 200, response.text
    assert response.json()["valid"] == 1 and response.json()["dry_run"] is True


def test_employee_spreadsheet_import_supports_xlsx_preview(client, db):
    user = register_company(client, db)
    workbook = io.BytesIO()
    with zipfile.ZipFile(workbook, "w") as archive:
        archive.writestr(
            "xl/worksheets/sheet1.xml",
            f"""<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData><row><c><v>user_id</v></c><c><v>employee_number</v></c><c><v>employment_type</v></c></row><row><c><v>{user.id}</v></c><c><v>XLSX-IMPORT-1</v></c><c><v>FULL_TIME</v></c></row></sheetData></worksheet>""",
        )
    response = client.post(
        "/api/people/employees/import-spreadsheet",
        json={
            "file_name": "employees.xlsx",
            "base64_data": base64.b64encode(workbook.getvalue()).decode(),
            "dry_run": True,
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["valid"] == 1


def test_employee_benefits_profile_supports_family_and_insurance(client, db):
    user = register_company(client, db)
    employee = m.Employee(
        organization_id=user.organization_id, user_id=user.id, employee_number="BEN-1", status="ACTIVE"
    )
    db.add(employee)
    db.commit()
    saved = client.put(
        f"/api/people/employees/{employee.id}/benefits",
        json={
            "insurance_provider": "HealthCo",
            "insurance_policy_number": "POL-1",
            "insurance_sum_insured": 500000,
            "family_members": [{"name": "Asha", "relationship": "SPOUSE"}],
        },
    )
    assert saved.status_code == 200, saved.text
    details = client.get(f"/api/people/employees/{employee.id}/benefits")
    assert details.status_code == 200
    assert details.json()["benefits"]["family_members"][0]["relationship"] == "SPOUSE"
    insurance = client.get(f"/api/people/employees/{employee.id}/insurance")
    assert insurance.status_code == 200 and insurance.json()["insurance"]["final_status"] == "DRAFT"
    finalized = client.post(f"/api/people/employees/{employee.id}/insurance/finalize")
    assert finalized.status_code == 200 and finalized.json()["final_status"] == "FINAL"


def test_company_details_are_local_and_organization_scoped(client, db):
    user = register_company(client, db)
    details = client.get("/api/hr/company/details")
    assert details.status_code == 200 and details.json()["name"]
    updated = client.put(
        "/api/hr/company/details",
        json={
            "name": "Updated Local Company",
            "industry": "Technology",
            "location": "Bengaluru",
            "contact_email": "ops@example.com",
            "contact_phone": "12345",
            "metadata": {"source": "local"},
        },
    )
    assert updated.status_code == 200 and updated.json()["name"] == "Updated Local Company"
    assert db.get(m.Organization, user.organization_id).name == "Updated Local Company"
    listed = client.get("/api/hr/company/list")
    assert listed.status_code == 200 and listed.json()["total"] == 1
    deputed = client.get("/api/hr/company/deputed")
    assert deputed.status_code == 200 and deputed.json()["items"][0]["id"] == user.organization_id
    deputed_saved = client.put("/api/hr/company/deputed", json={"details": {"code": "DEPUTED-LOCAL", "state": "KA"}})
    assert deputed_saved.status_code == 200 and deputed_saved.json()["deputed_company"]["code"] == "DEPUTED-LOCAL"
    assert client.get("/api/hr/company/deputed").json()["items"][0]["details"]["state"] == "KA"
    tabs = client.get("/api/hr/company/tabs")
    assert tabs.status_code == 200 and "details" in tabs.json()["tabs"]
    saved_tabs = client.put("/api/hr/company/tabs", json={"tabs": ["details", "payroll"]})
    assert saved_tabs.status_code == 200 and saved_tabs.json()["tabs"] == ["details", "payroll"]
    client_id = client.get("/api/hr/company/client-id")
    assert client_id.status_code == 200 and client_id.json()["client_id"] == user.organization_id
    connection = client.get("/api/hr/company/connection-test")
    assert connection.status_code == 200 and connection.json()["database"] == "local"
    history = client.get("/api/hr/company/ess-log-history")
    assert history.status_code == 200 and history.json()["items"]
    head_office = client.get("/api/hr/company/head-office")
    assert head_office.status_code == 200 and head_office.json()["head_office"] == {}
    saved_head_office = client.put(
        "/api/hr/company/head-office", json={"head_office": {"name": "Bengaluru HQ", "address": "MG Road"}}
    )
    assert saved_head_office.status_code == 200 and saved_head_office.json()["head_office"]["name"] == "Bengaluru HQ"


def test_attendance_bulk_import_supports_preview_and_commit(client, db):
    user = register_company(client, db)
    employee = m.Employee(
        organization_id=user.organization_id, user_id=user.id, employee_number="ATT-IMP", status="ACTIVE"
    )
    db.add(employee)
    db.commit()
    payload = {
        "rows": [
            {"employee_id": employee.id, "work_date": "2026-10-05T00:00:00+05:30", "status": "PRESENT", "hours": 8}
        ],
        "dry_run": True,
    }
    preview = client.post("/api/people/attendance/import", json=payload)
    assert preview.status_code == 200, preview.text
    assert preview.json()["valid"] == 1
    payload["dry_run"] = False
    committed = client.post("/api/people/attendance/import", json=payload)
    assert committed.status_code == 200, committed.text
    report = client.get("/api/people/reports/attendance?from_date=2026-10-01&to_date=2026-11-01")
    assert report.status_code == 200, report.text
    assert len(report.json()["items"]) == 1
    exported = client.get("/api/people/reports/attendance/export?from_date=2026-10-01&to_date=2026-11-01")
    assert exported.status_code == 200
    assert "employee_number,work_date,status,hours,source,note" in exported.text
    assert committed.json()["items"][0]["status"] == "PRESENT"


def test_prohance_attendance_integration_uses_local_import(client, db):
    user = register_company(client, db)
    employee = m.Employee(
        organization_id=user.organization_id, user_id=user.id, employee_number="PROHANCE-1", status="ACTIVE"
    )
    db.add(employee)
    db.commit()
    response = client.post(
        "/api/people/attendance/integrations/prohance",
        json={
            "rows": [
                {"employee_id": employee.id, "work_date": "2026-11-05T00:00:00+05:30", "status": "PRESENT", "hours": 8}
            ]
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["items"][0]["employee_id"] == employee.id
    latest = client.get("/api/people/attendance/integrations/prohance/last-update")
    assert latest.status_code == 200 and latest.json()["last_update"]


def test_report_catalog_exposes_local_hr_reports(client, db):
    register_company(client, db)
    response = client.get("/api/people/reports/catalog")
    assert response.status_code == 200
    assert {item["id"] for item in response.json()["items"]} >= {
        "WORKFORCE",
        "ATTENDANCE",
        "LEAVE_BALANCE",
        "REIMBURSEMENTS",
        "NEW_JOINEES",
        "HEADCOUNT",
        "SALARY_REVISIONS",
        "LOANS",
        "ADVANCES",
        "CONFIRMATION",
        "ATTENDANCE_REGULARIZATIONS",
    }
    modules = client.post("/api/people/reports/modules", json=[])
    assert modules.status_code == 200
    columns = client.post("/api/people/reports/columns", json={"report_id": "ATTENDANCE"})
    assert columns.status_code == 200 and "work_date" in columns.json()["columns"]
    saved = client.put(
        "/api/people/reports/formats",
        json={"report_id": "ATTENDANCE", "name": "Attendance export", "columns": ["employee_number", "work_date"]},
    )
    assert saved.status_code == 200
    formats = client.get("/api/people/reports/formats")
    assert formats.status_code == 200 and formats.json()["items"][0]["name"] == "Attendance export"
    exported = client.get("/api/people/reports/data/WORKFORCE/export")
    assert exported.status_code == 200 and "report_id" in exported.text
    assert "attachment" in exported.headers.get("content-disposition", "")
    reimbursement_report = client.get("/api/people/reports/data/REIMBURSEMENTS")
    assert reimbursement_report.status_code == 200 and reimbursement_report.json()["items"] == []
    filtered_attendance = client.get("/api/people/reports/data/ATTENDANCE?from_date=2026-01-01&to_date=2026-01-31")
    assert filtered_attendance.status_code == 200
    filtered_export = client.get("/api/people/reports/data/ATTENDANCE/export?from_date=2026-01-01&to_date=2026-01-31")
    assert filtered_export.status_code == 200
    new_joinees = client.get("/api/people/reports/data/NEW_JOINEES?from_date=2026-01-01&to_date=2026-01-31")
    assert new_joinees.status_code == 200 and new_joinees.json()["items"] == []
    headcount = client.get("/api/people/reports/data/HEADCOUNT")
    assert headcount.status_code == 200 and headcount.json()["items"] == []
    salary_revisions = client.get("/api/people/reports/data/SALARY_REVISIONS?from_date=2026-01-01&to_date=2026-01-31")
    assert salary_revisions.status_code == 200 and salary_revisions.json()["items"] == []
    loans = client.get("/api/people/reports/data/LOANS")
    assert loans.status_code == 200 and loans.json()["items"] == []
    advances = client.get("/api/people/reports/data/ADVANCES")
    assert advances.status_code == 200 and advances.json()["items"] == []
    confirmation = client.get("/api/people/reports/data/CONFIRMATION")
    assert confirmation.status_code == 200 and confirmation.json()["total_employees"] == 0
    regularizations = client.get("/api/people/reports/data/ATTENDANCE_REGULARIZATIONS")
    assert regularizations.status_code == 200 and regularizations.json()["items"] == []


def test_vendor_audit_activity_and_comment_workflow_is_local(client, db):
    register_company(client, db)
    created = client.post("/api/vendor-audits/vendors", json={"name": "Local Benefits Vendor"})
    assert created.status_code == 201
    vendor_id = created.json()["id"]
    activity = client.post(
        f"/api/vendor-audits/vendors/{vendor_id}/activities",
        json={"name": "Verify insurance certificate", "due_date": "2026-12-01"},
    )
    assert activity.status_code == 201
    activity_id = activity.json()["id"]
    comment = client.post(
        f"/api/vendor-audits/vendors/{vendor_id}/comments", json={"text": "Certificate requested from vendor"}
    )
    assert comment.status_code == 201
    completed = client.post(
        f"/api/vendor-audits/vendors/{vendor_id}/activities/{activity_id}/decision",
        json={"decision": "COMPLETED"},
    )
    assert completed.status_code == 200 and completed.json()["status"] == "COMPLETED"
    activities = client.get(f"/api/vendor-audits/vendors/{vendor_id}/activities")
    assert activities.status_code == 200 and activities.json()["pending"] == 0
    assert (
        client.post(f"/api/vendor-audits/vendors/{vendor_id}/review", json={"decision": "APPROVED"}).status_code == 200
    )
    assert client.post(f"/api/vendor-audits/vendors/{vendor_id}/finalize").status_code == 200


def test_employee_clock_in_out_is_local_and_audited(client, db):
    user = register_company(client, db)
    employee = m.Employee(
        organization_id=user.organization_id, user_id=user.id, employee_number="CLOCK-1", status="ACTIVE"
    )
    db.add(employee)
    db.commit()
    clock_in = client.post("/api/people/self-service/attendance/clock", json={})
    assert clock_in.status_code == 200 and clock_in.json()["clocked_in"] is True
    clock_out = client.post("/api/people/self-service/attendance/clock", json={})
    assert clock_out.status_code == 200 and clock_out.json()["clocked_in"] is False
    duty = client.get("/api/people/self-service/duty-overview")
    assert duty.status_code == 200 and duty.json()["clocked_in"] is False
    dashboard = client.get("/api/people/self-service/dashboard")
    assert dashboard.status_code == 200 and dashboard.json()["employee"]["employee_number"] == "CLOCK-1"
    photo = client.get("/api/people/self-service/photo")
    assert photo.status_code == 200 and photo.json()["photo"] is None
    photo_by_number = client.get("/api/people/self-service/photo/CLOCK-1")
    assert photo_by_number.status_code == 200 and photo_by_number.json()["employee_id"] == employee.id
    requests = client.get("/api/people/self-service/my-requests")
    assert requests.status_code == 200 and requests.json()["leave"] == []
    finance = client.get("/api/people/self-service/finance-overview")
    assert finance.status_code == 200 and finance.json()["gross_total"] == 0
    direct = m.Employee(
        organization_id=user.organization_id,
        user_id=user.id,
        employee_number="CLOCK-2",
        status="ACTIVE",
        manager_id=employee.id,
    )
    unrelated = m.Employee(
        organization_id=user.organization_id, user_id=user.id, employee_number="CLOCK-3", status="ACTIVE"
    )
    db.add_all([direct, unrelated])
    db.commit()
    team = client.get("/api/people/self-service/team-overview")
    assert team.status_code == 200
    assert [item["employee_number"] for item in team.json()["items"]] == ["CLOCK-2"]
    review = client.get("/api/people/self-service/team-attendance-review")
    assert review.status_code == 200 and review.json()["attendance"] == []
    reportees = client.get("/api/people/self-service/team-reportees")
    assert reportees.status_code == 200 and reportees.json()["items"][0]["employee_number"] == "CLOCK-2"
    joinee = m.Employee(
        organization_id=user.organization_id,
        user_id=user.id,
        employee_number="CLOCK-JOIN",
        status="ACTIVE",
        joined_at=m.utcnow(),
    )
    db.add(joinee)
    db.commit()
    new_joinees = client.get("/api/people/self-service/new-joinees")
    assert new_joinees.status_code == 200 and any(
        item["employee_number"] == "CLOCK-JOIN" for item in new_joinees.json()["items"]
    )
    assert all("profile" not in item for item in new_joinees.json()["items"])
    birthday = m.Employee(
        organization_id=user.organization_id,
        user_id=user.id,
        employee_number="CLOCK-BDAY",
        status="ACTIVE",
        profile={"birthday": "1990-11-01"},
    )
    db.add(birthday)
    db.commit()
    birthdays = client.get("/api/people/self-service/birthday-wishes")
    assert birthdays.status_code == 200 and birthdays.json()["items"][0]["employee_number"] == "CLOCK-BDAY"
    wished = client.post(f"/api/people/self-service/birthday-wishes/{birthday.id}", json={"message": "Happy birthday!"})
    assert wished.status_code == 201
    anniversary = m.Employee(
        organization_id=user.organization_id,
        user_id=user.id,
        employee_number="CLOCK-ANN",
        status="ACTIVE",
        joined_at=m.utcnow(),
    )
    db.add(anniversary)
    db.commit()
    celebrations = client.get("/api/people/self-service/celebrations")
    assert celebrations.status_code == 200
    assert any(item["event_type"] == "WORK_ANNIVERSARY" for item in celebrations.json()["items"])
    anniversary_wish = client.post(
        f"/api/people/self-service/celebrations/WORK_ANNIVERSARY/{anniversary.id}/wish",
        json={"message": "Happy work anniversary!"},
    )
    assert anniversary_wish.status_code == 201
    submitted = client.post(
        "/api/people/self-service/time-tracker",
        json={
            "work_date": "2026-11-01T00:00:00+05:30",
            "start_at": "2026-11-01T09:00:00+05:30",
            "end_at": "2026-11-01T17:00:00+05:30",
            "hours": 8,
            "description": "Client work",
        },
    )
    assert submitted.status_code == 201
    queue = client.get("/api/people/attendance/time-tracker")
    assert queue.status_code == 200 and len(queue.json()["items"]) == 1
    decision = client.post(
        f"/api/people/attendance/time-tracker/{submitted.json()['id']}/decision",
        json={"decision": "APPROVED", "note": "Reviewed"},
    )
    assert decision.status_code == 200 and decision.json()["status"] == "APPROVED"


def test_manager_release_workflow_reassigns_employees_locally(client, db):
    user = register_company(client, db)
    manager = m.Employee(
        organization_id=user.organization_id, user_id=user.id, employee_number="MGR-1", status="ACTIVE"
    )
    employee = m.Employee(
        organization_id=user.organization_id,
        user_id=user.id,
        employee_number="REL-1",
        status="ACTIVE",
        manager_id=manager.id,
    )
    replacement = m.Employee(
        organization_id=user.organization_id, user_id=user.id, employee_number="MGR-2", status="ACTIVE"
    )
    db.add_all([manager, employee, replacement])
    db.commit()
    listed = client.get("/api/people/release-workflow/employees")
    assert listed.status_code == 200 and any(row["employee_number"] == "REL-1" for row in listed.json()["items"])
    released = client.post("/api/people/release-workflow/release", json={"employee_ids": [employee.id]})
    assert released.status_code == 200 and released.json()["count"] == 1
    db.refresh(employee)
    assert employee.manager_id is None
    assigned = client.post(
        "/api/people/release-workflow/assign", json={"employee_ids": [employee.id], "manager_id": replacement.id}
    )
    assert assigned.status_code == 200 and assigned.json()["manager_id"] == replacement.id
    db.refresh(employee)
    assert employee.manager_id == replacement.id


def test_onboarding_reference_data_and_submission_validation_are_local(client, db):
    user = register_company(client, db)
    employee = m.Employee(
        organization_id=user.organization_id,
        user_id=user.id,
        employee_number="PRE-1",
        status="ONBOARDING",
        profile={"onboarding_review": {"full_name": "Pre Onboard"}},
    )
    db.add(employee)
    db.commit()
    references = client.get("/api/people/onboarding/reference-data")
    assert references.status_code == 200 and "INDIAN" in references.json()["nationalities"]
    invalid = client.get(f"/api/people/employees/{employee.id}/onboarding/validation")
    assert invalid.status_code == 200 and invalid.json()["valid"] is False
    employee.profile = {
        "onboarding_review": {
            "full_name": "Pre Onboard",
            "date_of_birth": "1990-01-01",
            "gender": "F",
            "present_address": "A",
            "permanent_address": "A",
        }
    }
    db.commit()
    valid = client.get(f"/api/people/employees/{employee.id}/onboarding/validation")
    assert valid.status_code == 200 and valid.json()["valid"] is True


def test_exit_case_can_be_withdrawn_before_decision(client, db):
    user = register_company(client, db)
    employee = m.Employee(
        organization_id=user.organization_id, user_id=user.id, employee_number="EXIT-WD", status="ACTIVE"
    )
    db.add(employee)
    db.commit()
    opened = client.post(f"/api/people/employees/{employee.id}/exit", json={"reason": "Personal", "checklist": {}})
    assert opened.status_code == 201, opened.text
    withdrawn = client.post(f"/api/people/exit-cases/{opened.json()['id']}/withdraw")
    assert withdrawn.status_code == 200, withdrawn.text
    assert withdrawn.json()["status"] == "WITHDRAWN"
    assert withdrawn.json()["employee_status"] == "ACTIVE"


def test_final_settlement_details_and_lock_are_local(client, db):
    user = register_company(client, db)
    employee = m.Employee(
        organization_id=user.organization_id, user_id=user.id, employee_number="EXIT-FNF", status="ACTIVE"
    )
    db.add(employee)
    db.commit()
    opened = client.post(f"/api/people/employees/{employee.id}/exit", json={"reason": "Personal", "checklist": {}})
    assert opened.status_code == 201, opened.text
    case_id = opened.json()["id"]
    saved = client.put(
        f"/api/people/exit-cases/{case_id}/final-settlement",
        json={
            "final_salary": 50000,
            "gratuity": 10000,
            "bonus": 5000,
            "notice_pay": 0,
            "deductions": 5000,
            "notes": "Reviewed",
        },
    )
    assert saved.status_code == 200 and saved.json()["settlement"]["net"] == 60000
    locked = client.post(f"/api/people/exit-cases/{case_id}/final-settlement/lock", json={"locked": True})
    assert locked.status_code == 200 and locked.json()["locked"] is True
    rejected = client.put(f"/api/people/exit-cases/{case_id}/final-settlement", json={"bonus": 1})
    assert rejected.status_code == 409
    report = client.get(f"/api/people/exit-cases/{case_id}/final-settlement/report")
    assert report.status_code == 200 and report.json()["local_only"] is True


def test_vendor_audit_register_review_documents_and_compliance_are_local(client, db):
    register_company(client, db)
    created = client.post("/api/vendor-audits/vendors", json={"name": "Local Facilities Vendor", "code": "V-001"})
    assert created.status_code == 201
    vendor_id = created.json()["id"]
    document = client.post(
        f"/api/vendor-audits/vendors/{vendor_id}/documents",
        json={"file_name": "license.pdf", "document_type": "LICENSE", "content_base64": "ZW1wdHk="},
    )
    assert document.status_code == 201 and "content_base64" not in document.json()
    comment = client.post(f"/api/vendor-audits/vendors/{vendor_id}/comments", json={"text": "Reviewed locally"})
    assert comment.status_code == 201
    compliance = client.put(f"/api/vendor-audits/compliance/{vendor_id}", json={"license_status": "VALID"})
    assert compliance.status_code == 200 and compliance.json()["compliance"]["license_status"] == "VALID"
    reviewed = client.post(f"/api/vendor-audits/vendors/{vendor_id}/review", json={"decision": "APPROVED"})
    assert reviewed.status_code == 200
    finalized = client.post(f"/api/vendor-audits/vendors/{vendor_id}/finalize")
    assert finalized.status_code == 200 and finalized.json()["status"] == "FINALIZED"
    schedule = client.post("/api/vendor-audits/schedules", json={"vendor_id": vendor_id, "scheduled_for": "2026-12-01"})
    assert schedule.status_code == 201
    dashboard = client.get("/api/vendor-audits/dashboard")
    assert dashboard.status_code == 200 and dashboard.json()["finalized"] == 1


def test_it_declaration_submission_and_hr_review(client, db):
    user = register_company(client, db)
    employee = m.Employee(
        organization_id=user.organization_id, user_id=user.id, employee_number="IT-DECL", status="ACTIVE"
    )
    db.add(employee)
    db.commit()
    tabs = client.put(
        f"/api/people/it-declarations/{employee.id}/tax-tabs",
        json={"financial_year": "2026-27", "tax_regime": "OLD", "components": {"section_80c": 100000}},
    )
    assert tabs.status_code == 200, tabs.text
    rent = client.put(
        f"/api/people/it-declarations/{employee.id}/rent-override",
        json={"financial_year": "2026-27", "rent_paid_monthly": 15000},
    )
    assert rent.status_code == 200 and rent.json()["rent_paid_monthly"] == 15000
    loaded_tabs = client.get(f"/api/people/it-declarations/{employee.id}/tax-tabs?financial_year=2026-27")
    assert loaded_tabs.status_code == 200 and loaded_tabs.json()["components"]["rent_paid_monthly"] == 15000
    submitted = client.post(
        "/api/people/self-service/it-declarations",
        json={
            "financial_year": "2026-27",
            "tax_regime": "OLD",
            "components": {"hra": 100000, "section_80c": 150000, "section_24": 80000},
        },
    )
    assert submitted.status_code == 201, submitted.text
    assert submitted.json()["total_declared"] == 330000
    listed = client.get("/api/people/it-declarations")
    assert listed.status_code == 200
    reviewed = client.post(
        f"/api/people/it-declarations/{submitted.json()['id']}/decision",
        json={"decision": "APPROVED", "note": "Proofs reviewed"},
    )
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json()["status"] == "APPROVED"
    history = client.get("/api/people/self-service/it-declarations")
    assert history.status_code == 200
    assert history.json()["items"][0]["status"] == "APPROVED"
    proof = client.post(
        "/api/people/self-service/it-declarations/proofs",
        json={
            "declaration_id": submitted.json()["id"],
            "component": "section_80c",
            "file_name": "receipt.txt",
            "content_base64": base64.b64encode(b"proof receipt").decode(),
            "vouched_amount": 150000,
        },
    )
    assert proof.status_code == 201, proof.text
    blocked_proof = client.post(
        "/api/people/self-service/it-declarations/proofs",
        json={
            "declaration_id": submitted.json()["id"],
            "component": "section_80c",
            "file_name": "suspicious.txt",
            "content_base64": base64.b64encode(
                b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"
            ).decode(),
            "vouched_amount": 150000,
        },
    )
    assert blocked_proof.status_code == 422 and "security scanner" in blocked_proof.json()["detail"]
    proof_zip = client.get(f"/api/people/it-declarations/{submitted.json()['id']}/proofs/download")
    assert proof_zip.status_code == 200 and proof_zip.headers["content-type"] == "application/zip"
    released = client.post(
        "/api/people/payroll/income-tax/it-release",
        json={"declaration_id": submitted.json()["id"], "note": "Released for payroll"},
    )
    assert released.status_code == 200, released.text
    assert released.json()["status"] == "RELEASED"
    exported = client.get(f"/api/people/self-service/it-declarations/{submitted.json()['id']}/download")
    assert exported.status_code == 200 and "FINANCIAL_YEAR" in exported.text
    notified = client.post(f"/api/people/self-service/it-declarations/{submitted.json()['id']}/mail")
    assert notified.status_code == 200 and notified.json()["status"] == "QUEUED"
    form16 = client.get(f"/api/people/it-declarations/{employee.id}/form16?financial_year=2026-27")
    assert form16.status_code == 200
    assert form16.json()["approved_declaration_total"] == 330000


def test_attendance_shift_creation_and_assignment(client, db):
    user = register_company(client, db)
    employee = m.Employee(
        organization_id=user.organization_id, user_id=user.id, employee_number="SHIFT-EMP", status="ACTIVE"
    )
    db.add(employee)
    db.commit()
    shift = client.post(
        "/api/people/attendance/shifts",
        json={"code": "GEN", "name": "General", "start_time": "09:00", "end_time": "18:00"},
    )
    assert shift.status_code == 201, shift.text
    assigned = client.post(
        "/api/people/attendance/shifts/assign",
        json={
            "employee_id": employee.id,
            "shift_id": shift.json()["id"],
            "effective_from": "2026-11-01T00:00:00+05:30",
        },
    )
    assert assigned.status_code == 201, assigned.text
    listed = client.get("/api/people/attendance/shifts")
    assert listed.status_code == 200
    assert listed.json()["items"][0]["code"] == "GEN"
    assignments = client.get(f"/api/people/attendance/shifts/{shift.json()['id']}/assignments")
    assert assignments.status_code == 200
    plans = client.get("/api/people/attendance/production-plans")
    assert plans.status_code == 200 and plans.json()["items"][0]["production_plan_id"] == shift.json()["id"]
    details = client.get(f"/api/people/attendance/production-plans/{shift.json()['id']}/shifts")
    assert details.status_code == 200 and details.json()["items"][0]["shift_id"] == shift.json()["id"]
    archived = client.delete(f"/api/people/attendance/shifts/{shift.json()['id']}")
    assert archived.status_code == 200 and archived.json()["active"] is False
    plan = client.post(
        "/api/people/attendance/production-plans",
        json={"code": "NIGHT", "name": "Night", "start_time": "21:00", "end_time": "06:00"},
    )
    assert plan.status_code == 201
    changed = client.put(
        f"/api/people/attendance/production-plans/{plan.json()['id']}",
        json={"code": "NIGHT", "name": "Night Updated", "start_time": "22:00", "end_time": "07:00"},
    )
    assert changed.status_code == 200 and changed.json()["name"] == "Night Updated"
    removed = client.delete(f"/api/people/attendance/production-plans/{plan.json()['id']}")
    assert removed.status_code == 200 and removed.json()["active"] is False
    employee_shifts = client.get(f"/api/people/attendance/employees/{employee.id}/shifts")
    assert employee_shifts.status_code == 200 and employee_shifts.json()["items"]
    copied_employee = m.Employee(
        organization_id=user.organization_id, user_id=user.id, employee_number="SHIFT-COPY", status="ACTIVE"
    )
    db.add(copied_employee)
    db.commit()
    copied = client.post(
        "/api/people/attendance/shifts/copy",
        json={
            "source_employee_id": employee.id,
            "target_employee_id": copied_employee.id,
            "effective_from": "2026-11-01T00:00:00+05:30",
        },
    )
    assert copied.status_code == 201 and copied.json()["created_ids"]
    assert assignments.json()["items"][0]["employee_id"] == employee.id


def test_payroll_advance_create_list_and_release(client, db):
    user = register_company(client, db)
    employee = m.Employee(
        organization_id=user.organization_id, user_id=user.id, employee_number="ADV-1", status="ACTIVE"
    )
    db.add(employee)
    db.commit()
    created = client.post(
        "/api/people/payroll/advances",
        json={"employee_id": employee.id, "amount": 12000, "installments": 3, "note": "Emergency advance"},
    )
    assert created.status_code == 201, created.text
    advance_id = created.json()["id"]
    assert created.json()["outstanding"] == 12000
    listed = client.get(f"/api/people/payroll/advances?employee_id={employee.id}")
    assert listed.status_code == 200
    assert listed.json()["items"][0]["installments"] == 3
    released = client.post(f"/api/people/payroll/advances/{advance_id}/release")
    assert released.status_code == 200, released.text
    assert released.json()["status"] == "RELEASED"


def test_payroll_advance_update_and_delete_before_release(client, db):
    user = register_company(client, db)
    employee = m.Employee(
        organization_id=user.organization_id, user_id=user.id, employee_number="ADV-EDIT", status="ACTIVE"
    )
    db.add(employee)
    db.commit()
    created = client.post(
        "/api/people/payroll/advances",
        json={"employee_id": employee.id, "amount": 5000, "installments": 2, "note": "Initial"},
    )
    assert created.status_code == 201, created.text
    advance_id = created.json()["id"]
    updated = client.put(
        f"/api/people/payroll/advances/{advance_id}",
        json={"employee_id": employee.id, "amount": 7000, "installments": 3, "note": "Updated"},
    )
    assert updated.status_code == 200 and updated.json()["amount"] == 7000
    deleted = client.delete(f"/api/people/payroll/advances/{advance_id}")
    assert deleted.status_code == 200 and deleted.json()["status"] == "DELETED"


def test_payroll_loan_create_list_and_decision(client, db):
    user = register_company(client, db)
    employee = m.Employee(
        organization_id=user.organization_id, user_id=user.id, employee_number="LOAN-1", status="ACTIVE"
    )
    db.add(employee)
    db.commit()
    created = client.post(
        "/api/people/payroll/loans",
        json={
            "employee_id": employee.id,
            "principal": 50000,
            "installments": 10,
            "interest_rate": 8.5,
            "note": "Education loan",
        },
    )
    assert created.status_code == 201, created.text
    loan_id = created.json()["id"]
    listed = client.get(f"/api/people/payroll/loans?employee_id={employee.id}")
    assert listed.status_code == 200 and listed.json()["items"][0]["principal"] == 50000
    decided = client.post(
        f"/api/people/payroll/loans/{loan_id}/decision", json={"decision": "APPROVED", "note": "Approved"}
    )
    assert decided.status_code == 200 and decided.json()["status"] == "APPROVED"


def test_payroll_service_enablement_and_tax_regime(client, db):
    user = register_company(client, db)
    employee = m.Employee(
        organization_id=user.organization_id, user_id=user.id, employee_number="SERVICE-1", status="ACTIVE"
    )
    db.add(employee)
    db.commit()
    enabled = client.patch(
        f"/api/people/payroll/services/enable/fbp/{employee.id}", json={"employee_id": employee.id, "enabled": True}
    )
    assert enabled.status_code == 200 and enabled.json()["enabled"] is True
    regime = client.patch(
        f"/api/people/payroll/services/tax-regime/{employee.id}",
        json={"financial_year": "2026-27", "tax_regime": "NEW", "components": {}},
    )
    assert regime.status_code == 200 and regime.json()["tax_regime"] == "NEW"
    listed = client.get(f"/api/people/payroll/services?employee_id={employee.id}")
    assert (
        listed.status_code == 200
        and listed.json()["items"][0]["fbp_enabled"] is True
        and listed.json()["items"][0]["tax_regime"] == "NEW"
    )


def test_pf_upload_template_and_validation_error_report(client, db):
    user = register_company(client, db)
    db.add(
        m.Employee(
            user_id=user.id,
            organization_id=user.organization_id,
            employee_number="EXPORT-1",
            status="ACTIVE",
            employment_type="FULL_TIME",
            profile={"email": "export@example.com"},
        )
    )
    db.commit()
    template = client.get("/api/statutory/pf/upload-template")
    assert template.status_code == 200 and "employee_number" in template.text
    types = client.get("/api/statutory/import-types")
    assert types.status_code == 200 and types.json()["items"][0]["code"] == "PF_MONTHLY"
    invalid = {
        "rows": [{"employee_number": "PF-ERR", "gross_basic_monthly": 10000, "working_days": 26, "employee_pf": 1}],
        "wage_ceiling": 15000,
        "employee_rate": 0.12,
        "employer_rate": 0.12,
        "eps_rate": 0.0833,
        "use_ceiling": True,
    }
    report = client.post("/api/statutory/pf/validation-error-report", json=invalid)
    assert report.status_code == 200 and "employee_number" in report.text
    export = client.get("/api/statutory/employee-details-export?status=CURRENT")
    assert export.status_code == 200 and "EXPORT-1" in export.text
    preview = client.post(
        "/api/statutory/import",
        json={
            "import_type": "PF_MONTHLY",
            "rows": [{"employee_number": "EXPORT-1", "gross_basic_monthly": 10000}],
            "dry_run": True,
        },
    )
    assert preview.status_code == 200 and preview.json()["valid"] == 1 and preview.json()["committed"] is False
    committed = client.post(
        "/api/statutory/import",
        json={
            "import_type": "PF_MONTHLY",
            "period_year": 2026,
            "period_month": 10,
            "rows": [{"employee_number": "EXPORT-1", "gross_basic_monthly": 10000}],
            "dry_run": False,
        },
    )
    assert committed.status_code == 200 and committed.json()["committed"] is True


def test_pf_monthly_activity_and_challan_output(client, db):
    register_company(client, db)
    rows = [{"employee_number": "PF-ACT", "gross_basic_monthly": 10000, "working_days": 26}]
    created = client.post(
        "/api/statutory/pf/monthly-batches",
        json={
            "period_year": 2026,
            "period_month": 11,
            "rows": rows,
            "wage_ceiling": 15000,
            "employee_rate": 0.12,
            "employer_rate": 0.12,
            "eps_rate": 0.0833,
            "use_ceiling": True,
        },
    )
    assert created.status_code == 201, created.text
    batch_id = created.json()["id"]
    working = client.post(f"/api/statutory/pf/monthly-batches/{batch_id}/generate-working")
    assert working.status_code == 200, working.text
    challan = client.post(f"/api/statutory/pf/monthly-batches/{batch_id}/challan")
    assert challan.status_code == 200, challan.text
    activities = client.get("/api/statutory/pf/monthly-activities")
    assert activities.status_code == 200 and activities.json()["items"][0]["challan_ready"] is True
    output = client.get(f"/api/statutory/pf/monthly-batches/{batch_id}/challan")
    assert output.status_code == 200 and output.json()["challan"]["status"] == "READY_FOR_PAYMENT"
    files = client.get(f"/api/statutory/pf/monthly-batches/{batch_id}/activity-files")
    assert (
        files.status_code == 200
        and files.headers["content-type"].startswith("application/zip")
        and len(files.content) > 50
    )


def test_exit_checklist_retrieval_and_update(client, db):
    user = register_company(client, db)
    employee = m.Employee(
        organization_id=user.organization_id, user_id=user.id, employee_number="EXIT-CHECK", status="ACTIVE"
    )
    db.add(employee)
    db.commit()
    opened = client.post(f"/api/people/employees/{employee.id}/exit", json={"reason": "Role change", "checklist": {}})
    assert opened.status_code == 201, opened.text
    case_id = opened.json()["id"]
    updated = client.put(
        f"/api/people/exit-cases/{case_id}/checklist",
        json={"manager": {"assets_returned": True}, "department": {"access_revoked": False}},
    )
    assert updated.status_code == 200 and updated.json()["checklist"]["manager"]["assets_returned"] is True
    early_relief = client.post(
        f"/api/people/exit-cases/{case_id}/early-relief",
        json={"last_working_day": "2026-11-15T00:00:00", "reason": "Approved handover"},
    )
    assert early_relief.status_code == 200 and "early_relief" in early_relief.json()
    loaded = client.get(f"/api/people/exit-cases/{case_id}/checklist")
    assert loaded.status_code == 200 and "department" in loaded.json()["checklist"]
    case = db.get(m.ExitCase, case_id)
    case.status = "APPROVED"
    db.commit()
    released = client.post(
        f"/api/people/exit-cases/{case_id}/relieving-letter/release", json={"note": "Released after approval"}
    )
    assert released.status_code == 200 and released.json()["letter"]["status"] == "RELEASED"
    report = client.get("/api/people/exit-cases/report")
    assert (
        report.status_code == 200
        and report.json()["summary"]["total"] == 1
        and report.json()["summary"]["relieving_letters"] == 1
    )
    saved_manager = client.put(
        "/api/people/separation/checklists/manager",
        json={"items": [{"code": "ASSET_RETURN", "label": "Return assets"}]},
    )
    assert saved_manager.status_code == 200 and saved_manager.json()["items"][0]["code"] == "ASSET_RETURN"
    saved_triggers = client.put("/api/people/separation/checklist-triggers", json={"triggers": {"ON_APPROVAL": True}})
    assert saved_triggers.status_code == 200
    checklists = client.get("/api/people/separation/checklists")
    assert checklists.status_code == 200 and checklists.json()["manager"][0]["label"] == "Return assets"


def test_employee_self_service_performance_submission(client, db):
    user = register_company(client, db)
    employee = m.Employee(
        organization_id=user.organization_id, user_id=user.id, employee_number="PMS-SELF", status="ACTIVE"
    )
    db.add(employee)
    db.commit()
    cycle = client.post(
        "/api/people/performance/cycles",
        json={"name": "FY26 Review", "starts_at": "2026-01-01T00:00:00+05:30", "ends_at": "2026-12-31T23:59:59+05:30"},
    )
    assert cycle.status_code == 201, cycle.text
    review = client.post(
        f"/api/people/employees/{employee.id}/performance?cycle_id={cycle.json()['id']}",
        json={"goals": {}, "rating": None, "status": "DRAFT"},
    )
    assert review.status_code == 201, review.text
    submitted = client.post(
        f"/api/people/self-service/performance/{review.json()['id']}/submit",
        json={"goals": {"delivery": "Completed"}, "rating": 4, "status": "SUBMITTED"},
    )
    assert submitted.status_code == 200 and submitted.json()["status"] == "SUBMITTED"
    calendar = client.get(f"/api/people/employees/{employee.id}/performance/calendar")
    assert calendar.status_code == 200 and calendar.json()["items"][0]["cycle_name"] == "FY26 Review"
    kpi = client.get(f"/api/people/employees/{employee.id}/performance/kpi-kra?cycle_id={cycle.json()['id']}")
    assert kpi.status_code == 200 and kpi.json()["items"][0]["goals"]["delivery"] == "Completed"
    reviewer_calendar = client.get("/api/people/performance/reviewer-calendar")
    assert (
        reviewer_calendar.status_code == 200 and reviewer_calendar.json()["items"][0]["employee_number"] == "PMS-SELF"
    )
    ratings = client.get("/api/people/performance/rating-list")
    assert ratings.status_code == 200 and ratings.json()["items"][-1]["label"] == "Outstanding"
    reviewer_submit = client.post(
        f"/api/people/performance/reviews/{review.json()['id']}/reviewer-submit",
        json={"goals": {"delivery": "Reviewed"}, "rating": 4.5, "status": "ACKNOWLEDGED"},
    )
    assert reviewer_submit.status_code == 200 and reviewer_submit.json()["status"] == "ACKNOWLEDGED"


def test_self_service_payslip_export_is_employee_scoped(client, db):
    user = register_company(client, db)
    employee = m.Employee(
        organization_id=user.organization_id, user_id=user.id, employee_number="PAY-EXPORT", status="ACTIVE"
    )
    db.add(employee)
    db.commit()
    run = m.PayrollRun(
        organization_id=user.organization_id,
        period_start=datetime(2026, 11, 1),
        period_end=datetime(2026, 11, 30),
        status="APPROVED",
    )
    db.add(run)
    db.flush()
    db.add(
        m.PayrollEntry(
            payroll_run_id=run.id,
            employee_id=employee.id,
            gross=10000,
            net=8500,
            earnings={"basic": 10000},
            deductions={"tax": 1500},
        )
    )
    db.commit()
    exported = client.get("/api/people/self-service/payslips/export")
    assert exported.status_code == 200 and "PAY-EXPORT" in exported.text and "8500" in exported.text
    years = client.get("/api/people/self-service/payslips/financial-years")
    assert years.status_code == 200 and years.json()["items"] == [2026]


def test_self_service_document_catalog_groups_metadata(client, db):
    user = register_company(client, db)
    employee = m.Employee(
        organization_id=user.organization_id, user_id=user.id, employee_number="DOC-CATALOG", status="ACTIVE"
    )
    db.add(employee)
    db.commit()
    client.post(
        f"/api/people/employees/{employee.id}/documents",
        json={
            "document_type": "PAYSLIP",
            "storage_key": "payslip-2026",
            "metadata_json": {"category": "PAYSLIP", "year": 2026},
        },
    )
    catalog = client.get("/api/people/self-service/documents/catalog")
    assert (
        catalog.status_code == 200 and catalog.json()["categories"] == ["PAYSLIP"] and catalog.json()["years"] == [2026]
    )
    uploaded = client.post(
        f"/api/people/employees/{employee.id}/documents/upload",
        json={
            "document_type": "ID",
            "file_name": "id.txt",
            "base64_data": base64.b64encode(b"self-service document").decode(),
        },
    )
    assert uploaded.status_code == 201, uploaded.text
    downloaded = client.get(f"/api/people/self-service/documents/{uploaded.json()['id']}/download")
    assert downloaded.status_code == 200 and downloaded.content == b"self-service document"


def test_employee_paged_search_and_pagination(client, db):
    user = register_company(client, db)
    db.add_all(
        [
            m.Employee(
                organization_id=user.organization_id, user_id=user.id, employee_number="PAGE-001", status="ACTIVE"
            ),
            m.Employee(
                organization_id=user.organization_id, user_id=user.id, employee_number="PAGE-002", status="ONBOARDING"
            ),
            m.Employee(
                organization_id=user.organization_id, user_id=user.id, employee_number="OTHER-003", status="ACTIVE"
            ),
        ]
    )
    db.commit()
    result = client.get("/api/people/employees/paged?page=1&page_size=1&search=PAGE")
    assert (
        result.status_code == 200
        and result.json()["total"] == 2
        and len(result.json()["items"]) == 1
        and result.json()["pages"] == 2
    )


def test_employee_attendance_calendar_date_range(client, db):
    user = register_company(client, db)
    employee = m.Employee(
        organization_id=user.organization_id, user_id=user.id, employee_number="ATT-CALENDAR", status="ACTIVE"
    )
    db.add(employee)
    db.commit()
    for day in (1, 15, 30):
        db.add(
            m.AttendanceRecord(
                employee_id=employee.id, work_date=datetime(2026, 11, day), status="PRESENT", hours=8, note="Local"
            )
        )
    db.commit()
    calendar = client.get(
        f"/api/people/employees/{employee.id}/attendance/calendar?from_date=2026-11-10T00:00:00&to_date=2026-11-20T23:59:59"
    )
    assert (
        calendar.status_code == 200
        and len(calendar.json()["items"]) == 1
        and calendar.json()["items"][0]["work_date"].startswith("2026-11-15")
    )
    attendance_id = calendar.json()["items"][0]["id"]
    updated = client.patch(
        f"/api/people/attendance/{attendance_id}", json={"status": "HALF_DAY", "hours": 4, "note": "Corrected by HR"}
    )
    assert updated.status_code == 200 and updated.json()["status"] == "HALF_DAY" and updated.json()["hours"] == 4


def test_dynamic_report_execution_catalog(client, db):
    user = register_company(client, db)
    employee = m.Employee(
        organization_id=user.organization_id, user_id=user.id, employee_number="REPORT-DYN", status="ACTIVE"
    )
    db.add(employee)
    db.commit()
    workforce = client.get("/api/people/reports/data/WORKFORCE")
    assert workforce.status_code == 200 and workforce.json()["employee_status"]["ACTIVE"] == 1
    attendance_report = client.get("/api/people/reports/data/ATTENDANCE")
    assert attendance_report.status_code == 200 and "items" in attendance_report.json()
    leave_report = client.get("/api/people/reports/data/LEAVE_BALANCE")
    assert leave_report.status_code == 200 and leave_report.json()["report_id"] == "LEAVE_BALANCE"
    catalog = client.get("/api/people/reports/catalog")
    assert catalog.status_code == 200
    catalog_items = {item["id"]: item for item in catalog.json()["items"]}
    assert catalog_items["PAYROLL"]["path"] == "/people/reports/data/PAYROLL"
    assert client.get("/api/people/reports/data/UNKNOWN").status_code == 404


def test_lookup_values_are_organization_scoped(client, db):
    user = register_company(client, db)
    unit = m.OrganizationUnit(
        organization_id=user.organization_id, name="People", code="PEOPLE", unit_type="DEPARTMENT"
    )
    db.add(unit)
    db.commit()
    response = client.get("/api/hr/lookup-values?vendor_id=9&company_id=77&statutory_financial_year=2026")
    assert response.status_code == 200
    payload = response.json()
    assert payload["organization_id"] == user.organization_id
    assert payload["vendor_id"] == 9 and payload["company_id"] == 77
    assert payload["units"][0]["code"] == "PEOPLE"
    assert "FULL_TIME" in payload["employment_types"]


def test_payroll_adjustment_create_list_and_approve(client, db):
    user = register_company(client, db)
    employee = m.Employee(
        organization_id=user.organization_id, user_id=user.id, employee_number="ADJ-1", status="ACTIVE"
    )
    db.add(employee)
    db.commit()
    created = client.post(
        "/api/people/payroll/adjustments",
        json={
            "employee_id": employee.id,
            "adjustment_type": "ARREAR",
            "amount": 2500,
            "period_year": 2026,
            "period_month": 10,
            "note": "Backdated increment",
        },
    )
    assert created.status_code == 201, created.text
    adjustment_id = created.json()["id"]
    listed = client.get(f"/api/people/payroll/adjustments?employee_id={employee.id}")
    assert listed.status_code == 200
    assert listed.json()["items"][0]["adjustment_type"] == "ARREAR"
    approved = client.post(f"/api/people/payroll/adjustments/{adjustment_id}/approve")
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "APPROVED"


def test_payroll_adjustment_update_and_delete_pending(client, db):
    user = register_company(client, db)
    employee = m.Employee(
        organization_id=user.organization_id, user_id=user.id, employee_number="ADJ-EDIT", status="ACTIVE"
    )
    db.add(employee)
    db.commit()
    created = client.post(
        "/api/people/payroll/adjustments",
        json={
            "employee_id": employee.id,
            "adjustment_type": "REIMBURSEMENT",
            "amount": 1200,
            "period_year": 2026,
            "period_month": 10,
            "note": "Travel",
        },
    )
    assert created.status_code == 201, created.text
    adjustment_id = created.json()["id"]
    updated = client.put(
        f"/api/people/payroll/adjustments/{adjustment_id}",
        json={
            "employee_id": employee.id,
            "adjustment_type": "REIMBURSEMENT",
            "amount": 1500,
            "period_year": 2026,
            "period_month": 11,
            "note": "Updated travel",
        },
    )
    assert updated.status_code == 200 and updated.json()["amount"] == 1500
    deleted = client.delete(f"/api/people/payroll/adjustments/{adjustment_id}")
    assert deleted.status_code == 200 and deleted.json()["status"] == "DELETED"


def test_payroll_flexi_allocation_components_and_decision(client, db):
    user = register_company(client, db)
    employee = m.Employee(
        organization_id=user.organization_id, user_id=user.id, employee_number="FLEXI-1", status="ACTIVE"
    )
    db.add(employee)
    db.commit()
    components = client.get("/api/people/payroll/flexi/components")
    assert components.status_code == 200
    assert "MEAL" in {item["code"] for item in components.json()["items"]}
    created = client.post(
        "/api/people/payroll/flexi/allocations",
        json={
            "employee_id": employee.id,
            "component": "MEAL",
            "amount": 1800,
            "period_year": 2026,
            "period_month": 10,
            "note": "Monthly meal benefit",
        },
    )
    assert created.status_code == 201, created.text
    allocation_id = created.json()["id"]
    listed = client.get(f"/api/people/payroll/flexi/allocations?employee_id={employee.id}")
    assert listed.status_code == 200 and listed.json()["items"][0]["component"] == "MEAL"
    decided = client.post(
        f"/api/people/payroll/flexi/allocations/{allocation_id}/decision",
        json={"decision": "APPROVED", "note": "Approved"},
    )
    assert decided.status_code == 200 and decided.json()["status"] == "APPROVED"


def test_approved_payroll_adjustments_change_payroll_totals(client, db):
    user = register_company(client, db)
    employee = m.Employee(
        organization_id=user.organization_id, user_id=user.id, employee_number="CALC-ADJ", status="ACTIVE"
    )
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
    db.add_all(
        [
            m.PayrollAdjustment(
                organization_id=user.organization_id,
                employee_id=employee.id,
                adjustment_type="ARREAR",
                amount=5000,
                period_year=2026,
                period_month=10,
                status="APPROVED",
            ),
            m.PayrollAdjustment(
                organization_id=user.organization_id,
                employee_id=employee.id,
                adjustment_type="LOP",
                amount=1000,
                period_year=2026,
                period_month=10,
                status="APPROVED",
            ),
        ]
    )
    db.commit()
    run = client.post(
        "/api/people/payroll/runs",
        json={"period_start": "2026-10-01T00:00:00+05:30", "period_end": "2026-10-31T23:59:59+05:30"},
    )
    assert run.status_code == 201, run.text
    calculated = client.post(f"/api/people/payroll/runs/{run.json()['id']}/calculate")
    assert calculated.status_code == 200, calculated.text
    assert calculated.json()["totals"]["gross"] == 15000
    assert calculated.json()["totals"]["net"] == 14000
    progress = client.get(f"/api/people/payroll/runs/{run.json()['id']}/progress")
    assert progress.status_code == 200
    assert progress.json()["calculated_entries"] == 1
    salary_card = client.post("/api/people/payroll/salary-card/employees", json={"employee_ids": [employee.id]})
    assert salary_card.status_code == 200
    assert salary_card.json()["items"][0]["employee_number"] == "CALC-ADJ"
    salary_details = client.post("/api/people/payroll/salary-card/details", json={"employee_id": employee.id})
    assert salary_details.status_code == 200
    assert salary_details.json()["items"][0]["salary"][0]["components"]["basic"] == 10000


def test_payroll_formula_evaluation_is_safe_and_local(client, db):
    register_company(client, db)
    result = client.post(
        "/api/people/payroll/formula/evaluate",
        json={"formula": "basic + hra * 0.5", "values": {"basic": 10000, "hra": 4000}},
    )
    assert result.status_code == 200
    assert result.json()["value"] == 12000
    unsafe = client.post(
        "/api/people/payroll/formula/evaluate", json={"formula": "__import__('os').system('whoami')", "values": {}}
    )
    assert unsafe.status_code == 422


def test_income_tax_estimate_uses_local_configurable_slabs(client, db):
    register_company(client, db)
    result = client.post(
        "/api/statutory/it/income-tax-calculate",
        json={
            "annual_income": 1000000,
            "deductions": 100000,
            "slabs": [{"upto": 500000, "rate": 0}, {"upto": 1000000, "rate": 0.1}, {"upto": None, "rate": 0.2}],
        },
    )
    assert result.status_code == 200, result.text
    assert result.json()["taxable_income"] == 900000
    assert result.json()["estimated_tax"] == 40000
    assert result.json()["local_only"] is True


def test_employee_pf_profile_is_saved_and_listed(client, db):
    user = register_company(client, db)
    employee = m.Employee(
        organization_id=user.organization_id, user_id=user.id, employee_number="PF-EMP", status="ACTIVE"
    )
    db.add(employee)
    db.commit()
    saved = client.put(
        f"/api/statutory/pf/employee-profiles/{employee.id}",
        json={"uan": "100012345678", "pf_number": "MH/123/456", "esi_number": "ESI-001", "pf_eligible": True},
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["uan"] == "100012345678"
    listed = client.get("/api/statutory/pf/employee-profiles")
    assert listed.status_code == 200
    assert listed.json()["items"][0]["pf_number"] == "MH/123/456"


def test_leave_policy_configuration_rules_are_persisted(client, db):
    register_company(client, db)
    created = client.post(
        "/api/people/leave/policies",
        json={
            "name": "Earned Leave",
            "leave_type": "EARNED",
            "annual_days": 24,
            "grant_frequency": "MONTHLY",
            "carry_forward_days": 10,
            "weekend_rule": "EXCLUDE_WEEKENDS",
            "prorate_enabled": True,
            "year_end_action": "CARRY_FORWARD",
        },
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
    policy = m.LeavePolicy(
        organization_id=user.organization_id,
        name="Working Days",
        leave_type="ANNUAL",
        annual_days=10,
        weekend_rule="EXCLUDE_WEEKENDS",
    )
    employee = m.Employee(
        organization_id=user.organization_id, user_id=user.id, employee_number="LEAVE-WE", status="ACTIVE"
    )
    db.add_all([policy, employee])
    db.commit()
    response = client.post(
        f"/api/people/employees/{employee.id}/leave",
        json={
            "policy_id": policy.id,
            "start_date": "2026-10-02T00:00:00+05:30",
            "end_date": "2026-10-04T00:00:00+05:30",
            "days": 1,
            "reason": "Working-day leave",
        },
    )
    assert response.status_code == 201, response.text
    rejected = client.post(
        f"/api/people/employees/{employee.id}/leave",
        json={
            "policy_id": policy.id,
            "start_date": "2026-10-02T00:00:00+05:30",
            "end_date": "2026-10-04T00:00:00+05:30",
            "days": 2,
            "reason": "Over request",
        },
    )
    assert rejected.status_code == 422


def test_prorated_leave_policy_uses_join_month_allowance(client, db):
    user = register_company(client, db)
    policy = m.LeavePolicy(
        organization_id=user.organization_id, name="Prorated", leave_type="ANNUAL", annual_days=12, prorate_enabled=True
    )
    employee = m.Employee(
        organization_id=user.organization_id,
        user_id=user.id,
        employee_number="LEAVE-PR",
        status="ACTIVE",
        joined_at=datetime(2026, 10, 15),
    )
    db.add_all([policy, employee])
    db.commit()
    accepted = client.post(
        f"/api/people/employees/{employee.id}/leave",
        json={
            "policy_id": policy.id,
            "start_date": "2026-11-01T00:00:00+05:30",
            "end_date": "2026-11-03T00:00:00+05:30",
            "days": 3,
            "reason": "Within prorated balance",
        },
    )
    assert accepted.status_code == 201, accepted.text
    rejected = client.post(
        f"/api/people/employees/{employee.id}/leave",
        json={
            "policy_id": policy.id,
            "start_date": "2026-12-01T00:00:00+05:30",
            "end_date": "2026-12-04T00:00:00+05:30",
            "days": 4,
            "reason": "Beyond prorated balance",
        },
    )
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


def test_admin_leave_transactions_reports_and_settings_are_local(client, db):
    user = register_company(client, db)
    employee = db.scalar(select(m.Employee).where(m.Employee.organization_id == user.organization_id))
    if not employee:
        employee = m.Employee(
            organization_id=user.organization_id,
            user_id=user.id,
            employee_number="ADM-LEAVE",
            status="ACTIVE",
            profile={},
        )
        db.add(employee)
        db.flush()
    policy = m.LeavePolicy(
        organization_id=user.organization_id, name="Admin Annual", leave_type="ANNUAL", annual_days=20
    )
    db.add(policy)
    db.flush()
    leave = m.LeaveRequest(
        employee_id=employee.id,
        policy_id=policy.id,
        start_date=datetime(2026, 6, 1),
        end_date=datetime(2026, 6, 2),
        days=2,
        status="PENDING",
        reason="Initial",
    )
    db.add(leave)
    db.commit()
    updated = client.put(
        f"/api/people/leave/requests/{leave.id}/admin", json={"status": "APPROVED", "reason": "Updated"}
    )
    assert updated.status_code == 200 and updated.json()["status"] == "APPROVED"
    report = client.get("/api/people/leave/reports/consolidated?status=APPROVED")
    assert report.status_code == 200 and report.json()["items"][0]["days"] == 2
    saved = client.put(
        "/api/people/leave/admin-settings",
        json={
            "categories": [{"code": "CASUAL"}],
            "schemes": [{"name": "Standard"}],
            "options": {"year": 2026, "allow_only_current_year": False},
        },
    )
    assert saved.status_code == 200
    assert client.get("/api/people/leave/admin-settings").json()["options"]["year"] == 2026
    removed = client.delete(f"/api/people/leave/requests/{leave.id}/admin")
    assert removed.status_code == 200 and removed.json()["removed"] is True


def test_purchase_order_register_employees_and_attachments_are_local(client, db):
    user = register_company(client, db)
    employee = m.Employee(
        organization_id=user.organization_id, user_id=user.id, employee_number="PO-EMP", status="ACTIVE"
    )
    db.add(employee)
    db.commit()
    created = client.post(
        "/api/people/purchase-orders", json={"po_number": "PO-001", "vendor": "Local Vendor", "status": "OPEN"}
    )
    assert created.status_code == 201, created.text
    po = created.json()
    assigned = client.post(
        f"/api/people/purchase-orders/{po['id']}/employees", json={"employee_id": employee.id, "role": "Consultant"}
    )
    assert assigned.status_code == 200 and assigned.json()["employee_number"] == "PO-EMP"
    attachment = client.post(
        f"/api/people/purchase-orders/{po['id']}/attachments",
        json={"file_name": "contract.pdf", "content_base64": "cGRm"},
    )
    assert attachment.status_code == 200 and attachment.json()["file_name"] == "contract.pdf"
    blocked_attachment = client.post(
        f"/api/people/purchase-orders/{po['id']}/attachments",
        json={
            "file_name": "suspicious.txt",
            "content_base64": base64.b64encode(
                b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"
            ).decode(),
        },
    )
    assert blocked_attachment.status_code == 422 and "security scanner" in blocked_attachment.json()["detail"]
    detail = client.get(f"/api/people/purchase-orders/{po['id']}")
    assert detail.status_code == 200 and len(detail.json()["employees"]) == 1 and len(detail.json()["attachments"]) == 1
    assert client.delete(f"/api/people/purchase-orders/{po['id']}").json()["deleted"] is True


def test_one_time_statutory_projection_fee_approval_and_invoice_are_local(client, db):
    register_company(client, db)
    created = client.post("/api/statutory/one-time/projections", json={"name": "Factory license", "amount": 12500})
    assert created.status_code == 201, created.text
    projection = created.json()
    fee = client.post(
        f"/api/statutory/one-time/projections/{projection['id']}/fees",
        json={"fee_type": "LICENSE", "amount": 1200, "reference": "LIC-1"},
    )
    assert fee.status_code == 200 and fee.json()["amount"] == 1200
    invoice = client.put(
        f"/api/statutory/one-time/projections/{projection['id']}/invoice",
        json={"number": "INV-1", "amount": 12500, "reconciliation": "RECONCILED"},
    )
    assert invoice.status_code == 200 and invoice.json()["reconciliation"] == "RECONCILED"
    approved = client.put(
        f"/api/statutory/one-time/projections/{projection['id']}/approval",
        json={"decision": "APPROVED", "note": "Reviewed"},
    )
    assert approved.status_code == 200 and approved.json()["state"] == "APPROVED"
    loaded = client.get(f"/api/statutory/one-time/projections/{projection['id']}")
    assert loaded.status_code == 200 and len(loaded.json()["fees"]) == 1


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


def test_legacy_statutory_configuration_masters_are_local_and_organization_scoped(client, db):
    register_company(client, db)
    saved = client.post(
        "/api/StatutoryConfiguration/SaveLawMaster",
        json={"code": "PF-LAW", "name": "Provident Fund", "state": "ALL", "settings": {"effective_year": 2026}},
    )
    assert saved.status_code == 200
    row = saved.json()["items"][0]
    listed = client.post("/api/StatutoryConfiguration/GetLawMasters", json={})
    assert listed.status_code == 200
    assert any(item["id"] == row["id"] for item in listed.json()["items"])
    deleted = client.post("/api/StatutoryConfiguration/DeleteCheckedLawMasters", json=[{"id": row["id"]}])
    assert deleted.status_code == 200
    assert deleted.json()["count"] == 1
    import_types = client.get("/api/Compliance/GetImportType")
    assert import_types.status_code == 200
    assert import_types.json()["local_only"] is True


def test_all_legacy_statutory_configuration_families_are_local(client, db):
    register_company(client, db)
    created = {}
    for operation, code in [
        ("SaveEstablishmentType", "EST-1"),
        ("SaveLawMaster", "LAW-1"),
        ("SaveActMaster", "ACT-1"),
        ("SaveFormMaster", "FORM-1"),
        ("SaveHierarchy", "HIER-1"),
    ]:
        response = client.post(
            f"/api/StatutoryConfiguration/{operation}",
            json={"code": code, "name": operation, "state": "ALL", "settings": {}},
        )
        assert response.status_code == 200, response.text
        created[code] = response.json()["items"][0]["id"]
    for operation in [
        "GetEstablishmentTypes",
        "GetLawMasters",
        "GetActMasters",
        "GetFormMasters",
        "GetHierarchyList",
        "GetHierarchyTypes",
        "GetParentHierarchyOptions",
    ]:
        response = client.post(f"/api/StatutoryConfiguration/{operation}", json={})
        assert response.status_code == 200, response.text
        assert response.json()["local_only"] is True
    mapping = client.post(
        "/api/StatutoryConfiguration/SaveActLawMappings",
        json={"id": created["ACT-1"], "mappings": [{"law_code": "LAW-1"}]},
    )
    assert mapping.status_code == 200
    hierarchy = client.post("/api/StatutoryConfiguration/GetHierarchyById", json={"id": created["HIER-1"]})
    assert hierarchy.status_code == 200
    template = client.post(
        "/api/StatutoryConfiguration/SaveUploadTemplateDocument",
        json={"code": "TPL-1", "name": "Local template", "content_base64": "Y29sdW1uXG4="},
    )
    assert template.status_code == 200
    template_id = template.json()["id"]
    assert client.post("/api/StatutoryConfiguration/GetUploadTemplateDocuments", json={}).status_code == 200
    assert (
        client.post("/api/StatutoryConfiguration/GetUploadTemplateDocumentById", json={"id": template_id}).status_code
        == 200
    )
    report = client.post(
        "/api/StatutoryConfiguration/SaveRegisterReportConfiguration",
        json={"code": "REPORT-1", "name": "Local report", "config_type": "REPORT"},
    )
    assert report.status_code == 200
    report_id = report.json()["id"]
    assert client.post("/api/StatutoryConfiguration/GetRegisterReportConfiguration", json={}).status_code == 200
    assert (
        client.post(
            "/api/StatutoryConfiguration/SaveReportSubHeader",
            json={"configuration_id": report_id, "id": "SUB-1", "label": "Header"},
        ).status_code
        == 200
    )
    assert (
        client.post("/api/StatutoryConfiguration/GetReportSubHeaders", json={"configuration_id": report_id}).status_code
        == 200
    )


def test_legacy_statutory_central_workflows_are_local(client, db):
    register_company(client, db)
    location = client.post(
        "/api/Compliance/Insert_UpdateLocation", json=[{"code": "LEG-BLR", "name": "Legacy Bengaluru", "state": "KA"}]
    )
    assert location.status_code == 200, location.text
    assert client.get("/api/Compliance/GetImportType").status_code == 200
    assert client.get("/api/Compliance/GenerateImportTemplate").status_code == 200
    assert client.get("/api/Compliance/GetLocationsWithDetails_StatutoryCentral").status_code == 200
    assert client.get("/api/Compliance/GetPendingToDoList").status_code == 200
    assert client.get("/api/Compliance/GetPendingActivity_ToDoList").status_code == 200
    assert client.get("/api/Compliance/GetPayrollFinYear").status_code == 200
    assert client.get("/api/Compliance/GetPayrollMonths?financial_year=2026").status_code == 200
    assert client.get("/api/Compliance/GetHolidayList?year=2026").status_code == 200
    assert client.get("/api/Compliance/FetchPayrollMigrationDetails").status_code == 200
    assert client.post("/api/Compliance/ProcessToDoActivities", json={}).status_code == 200
    assert client.post("/api/Compliance/GetManualAttendanceTemplate", json=[]).status_code == 200
    assert (
        client.post(
            "/api/Compliance/UploadManualStatutoryAttendanceFromExcel",
            json={"rows": [{"employee_number": "UNKNOWN", "work_date": "2026-01-01", "status": "PRESENT"}]},
        ).status_code
        == 200
    )
    holiday = client.post(
        "/api/Compliance/CreateOrUpdateHolidayList",
        json=[{"date": "2026-01-26T00:00:00Z", "name": "Republic Day", "state": "ALL"}],
    )
    assert holiday.status_code == 200, holiday.text
    assert (
        client.post(
            "/api/Compliance/MarkLocationsAsExcludedForPayrolls",
            json=[{"location_id": location.json()["items"][0]["id"], "excluded": True}],
        ).status_code
        == 200
    )
