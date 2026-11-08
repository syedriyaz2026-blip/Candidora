import base64
from datetime import datetime

from fastapi.testclient import TestClient
from sqlalchemy import select

from backend import models as m
from backend.security import password_hasher


def register_company(client, db):
    response = client.post(
        "/api/auth/register",
        json={
            "email": "hr-regressions@example.com",
            "name": "HR Regression Admin",
            "password": "HR-regression-password-31415!",
            "account_type": "company",
            "organization_name": "HR Regression Ltd",
            "organization_contact_email": "people-regressions@example.com",
        },
    )
    assert response.status_code == 201, response.text
    client.headers["X-CSRF-Token"] = response.json()["csrf"]
    return db.scalar(select(m.User).where(m.User.email == "hr-regressions@example.com"))


def test_monitoring_policy_persists_and_controls_session_ingestion(client, db):
    user = register_company(client, db)
    employee = m.Employee(
        organization_id=user.organization_id,
        user_id=user.id,
        employee_number="MONITOR-1",
        status="ACTIVE",
    )
    db.add(employee)
    db.commit()

    default_policy = client.get("/api/people/monitoring/policy")
    assert default_policy.status_code == 200, default_policy.text
    policy_id = default_policy.json()["data"]["id"]
    db.expire_all()
    assert db.get(m.WorkforceMonitoringPolicy, policy_id) is not None

    device_payload = {
        "device_key": "device-key-0001",
        "name": "Work laptop",
        "platform": "windows",
        "agent_version": "1.0",
    }
    assert client.post("/api/monitoring/devices", json=device_payload).status_code == 403

    updated = client.put(
        "/api/people/monitoring/policy",
        json={
            "collection_mode": "WORK_SESSIONS",
            "consent_required": True,
            "idle_threshold_minutes": 10,
            "retention_days": 30,
            "allowed_signals": ["attendance", "work_sessions"],
        },
    )
    assert updated.status_code == 200, updated.text
    assert client.post("/api/people/monitoring/policy/publish").status_code == 200
    db.expire_all()
    persisted = db.get(m.WorkforceMonitoringPolicy, policy_id)
    assert persisted.status == "ACTIVE"
    assert persisted.retention_days == 30

    assert client.post("/api/monitoring/devices", json=device_payload).status_code == 403
    consent = client.post(
        "/api/privacy/consents",
        json={"purpose": "workforce_monitoring", "version": "2026-01", "source": "settings"},
    )
    assert consent.status_code == 201, consent.text
    registered = client.post("/api/monitoring/devices", json=device_payload)
    assert registered.status_code == 201, registered.text

    reversed_window = client.post(
        "/api/monitoring/sessions",
        json={
            "device_key": device_payload["device_key"],
            "client_event_id": "event-id-0001",
            "started_at": "2026-11-04T10:00:00+05:30",
            "ended_at": "2026-11-04T09:00:00+05:30",
            "active_minutes": 10,
        },
    )
    assert reversed_window.status_code == 422
    valid_payload = {
        "device_key": device_payload["device_key"],
        "client_event_id": "event-id-0001",
        "started_at": "2026-11-04T09:00:00+05:30",
        "ended_at": "2026-11-04T10:00:00+05:30",
        "active_minutes": 45,
    }
    recorded = client.post("/api/monitoring/sessions", json=valid_payload)
    assert recorded.status_code == 201, recorded.text
    duplicate = client.post("/api/monitoring/sessions", json=valid_payload)
    assert duplicate.status_code == 201 and duplicate.json()["data"]["duplicate"] is True

    disabled = client.put(
        "/api/people/monitoring/policy",
        json={
            "collection_mode": "ATTENDANCE_ONLY",
            "consent_required": True,
            "idle_threshold_minutes": 10,
            "retention_days": 30,
            "allowed_signals": ["attendance"],
        },
    )
    assert disabled.status_code == 200
    assert client.post("/api/people/monitoring/policy/publish").status_code == 200
    blocked = {**valid_payload, "client_event_id": "event-id-0002"}
    assert client.post("/api/monitoring/sessions", json=blocked).status_code == 403


def test_monitoring_policy_rejects_unknown_or_duplicate_signals(client, db):
    register_company(client, db)
    unknown = client.put(
        "/api/people/monitoring/policy",
        json={"collection_mode": "WORK_SESSIONS", "allowed_signals": ["screen_capture"]},
    )
    assert unknown.status_code == 422
    duplicate = client.put(
        "/api/people/monitoring/policy",
        json={"collection_mode": "WORK_SESSIONS", "allowed_signals": ["attendance", "attendance"]},
    )
    assert duplicate.status_code == 422
    direct_create = client.put(
        "/api/people/monitoring/policy",
        json={"collection_mode": "ATTENDANCE_ONLY", "allowed_signals": ["attendance"]},
    )
    assert direct_create.status_code == 200, direct_create.text
    assert direct_create.json()["data"]["version"] == 1


def test_monitoring_device_key_cannot_be_reused_across_employee_sessions(client, db):
    admin = register_company(client, db)
    first_employee = m.Employee(
        organization_id=admin.organization_id,
        user_id=admin.id,
        employee_number="MONITOR-OWNER-1",
        status="ACTIVE",
    )
    second_password = "Second-monitor-password-31415!"
    second_user = m.User(
        email="second-monitor@example.com",
        name="Second Monitor Employee",
        password_hash=password_hasher.hash(second_password),
        account_type="company",
        organization_id=admin.organization_id,
        active=True,
    )
    db.add_all([first_employee, second_user])
    db.flush()
    second_employee = m.Employee(
        organization_id=admin.organization_id,
        user_id=second_user.id,
        employee_number="MONITOR-OWNER-2",
        status="ACTIVE",
    )
    db.add(second_employee)
    db.commit()

    policy = client.put(
        "/api/people/monitoring/policy",
        json={
            "collection_mode": "WORK_SESSIONS",
            "consent_required": True,
            "idle_threshold_minutes": 15,
            "retention_days": 30,
            "allowed_signals": ["attendance", "work_sessions"],
        },
    )
    assert policy.status_code == 200, policy.text
    assert client.post("/api/people/monitoring/policy/publish").status_code == 200
    first_consent = client.post(
        "/api/privacy/consents",
        json={"purpose": "workforce_monitoring", "version": "2026-01", "source": "settings"},
    )
    assert first_consent.status_code == 201, first_consent.text
    device_payload = {
        "device_key": "shared-device-key-0001",
        "name": "Assigned work laptop",
        "platform": "windows",
        "agent_version": "1.0",
    }
    first_registration = client.post("/api/monitoring/devices", json=device_payload)
    assert first_registration.status_code == 201, first_registration.text
    first_device_id = first_registration.json()["data"]["id"]

    with TestClient(client.app) as second_client:
        login = second_client.post(
            "/api/auth/login",
            json={"email": second_user.email, "password": second_password},
        )
        assert login.status_code == 200, login.text
        second_client.headers["X-CSRF-Token"] = login.json()["csrf"]
        second_consent = second_client.post(
            "/api/privacy/consents",
            json={"purpose": "workforce_monitoring", "version": "2026-01", "source": "settings"},
        )
        assert second_consent.status_code == 201, second_consent.text
        conflict = second_client.post("/api/monitoring/devices", json=device_payload)

    assert conflict.status_code == 409
    assert conflict.json() == {"detail": "Device is already registered to another employee"}
    assert first_device_id not in conflict.text
    db.expire_all()
    devices = db.scalars(
        select(m.WorkforceDevice).where(
            m.WorkforceDevice.organization_id == admin.organization_id,
            m.WorkforceDevice.device_key == device_payload["device_key"],
        )
    ).all()
    assert len(devices) == 1
    assert devices[0].id == first_device_id
    assert devices[0].employee_id == first_employee.id


def test_hr_foundation_rejects_cross_tenant_hierarchy_references_and_duplicates(client, db):
    register_company(client, db)
    other_org = m.Organization(name="Other Org", normalized_name="other org", status="ACTIVE")
    db.add(other_org)
    db.flush()
    other_user = m.User(
        email="other-hr@example.com",
        name="Other HR",
        password_hash="not-used",
        organization_id=other_org.id,
    )
    other_unit = m.OrganizationUnit(
        organization_id=other_org.id,
        name="Other Department",
        unit_type="DEPARTMENT",
    )
    db.add_all([other_user, other_unit])
    db.commit()

    cross_parent = client.post(
        "/api/hr/units",
        json={"name": "Child", "unit_type": "TEAM", "parent_id": other_unit.id},
    )
    assert cross_parent.status_code == 422
    cross_manager = client.post(
        "/api/hr/units",
        json={"name": "Managed", "unit_type": "TEAM", "manager_user_id": other_user.id},
    )
    assert cross_manager.status_code == 422
    cross_position = client.post(
        "/api/hr/positions",
        json={"code": "CROSS", "title": "Cross tenant", "unit_id": other_unit.id},
    )
    assert cross_position.status_code == 422

    created = client.post("/api/hr/units", json={"name": "Engineering", "unit_type": "DEPARTMENT"})
    assert created.status_code == 201, created.text
    duplicate = client.post("/api/hr/units", json={"name": "Engineering", "unit_type": "DEPARTMENT"})
    assert duplicate.status_code == 409
    position = client.post(
        "/api/hr/positions",
        json={"code": "ENG-1", "title": "Engineer", "unit_id": created.json()["id"]},
    )
    assert position.status_code == 201, position.text
    duplicate_position = client.post(
        "/api/hr/positions",
        json={"code": "ENG-1", "title": "Senior engineer", "unit_id": created.json()["id"]},
    )
    assert duplicate_position.status_code == 409


def test_employee_import_rejects_duplicate_users_and_cross_tenant_relations(client, db):
    user = register_company(client, db)
    other_org = m.Organization(name="Import Other", normalized_name="import other", status="ACTIVE")
    db.add(other_org)
    db.flush()
    other_unit = m.OrganizationUnit(
        organization_id=other_org.id,
        name="Foreign unit",
        unit_type="DEPARTMENT",
    )
    db.add(other_unit)
    db.commit()

    response = client.post(
        "/api/people/employees/import",
        json={
            "dry_run": False,
            "rows": [
                {"user_id": user.id, "employee_number": "BULK-1", "unit_id": other_unit.id},
                {"user_id": user.id, "employee_number": "BULK-2"},
            ],
        },
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["invalid"] == 2 and result["valid"] == 0
    assert db.scalars(select(m.Employee).where(m.Employee.organization_id == user.organization_id)).all() == []


def test_vendor_documents_are_validated_atomic_and_redacted(client, db):
    register_company(client, db)
    vendor = client.post("/api/vendor-audits/vendors", json={"name": "Audit Vendor"})
    assert vendor.status_code == 201, vendor.text
    vendor_id = vendor.json()["id"]
    bypass = client.put(f"/api/vendor-audits/vendors/{vendor_id}", json={"status": "FINALIZED"})
    assert bypass.status_code == 422

    invalid_bulk = client.post(
        f"/api/vendor-audits/vendors/{vendor_id}/documents/bulk",
        json={
            "documents": [
                {"file_name": "valid.txt", "content_base64": "dmFsaWQ="},
                {"file_name": "invalid.txt", "content_base64": "not-base64"},
            ]
        },
    )
    assert invalid_bulk.status_code == 422
    listed = client.get("/api/vendor-audits/vendors")
    assert listed.status_code == 200
    assert listed.json()["items"][0]["documents"] == []

    added = client.post(
        f"/api/vendor-audits/vendors/{vendor_id}/documents",
        json={"file_name": "evidence.txt", "content_base64": "ZXZpZGVuY2U="},
    )
    assert added.status_code == 201, added.text
    assert "content_base64" not in added.json()
    listed_document = client.get("/api/vendor-audits/vendors").json()["items"][0]["documents"][0]
    assert "content_base64" not in listed_document
    blocked = client.post(
        f"/api/vendor-audits/vendors/{vendor_id}/documents",
        json={
            "name": "suspicious.txt",
            "document_type": "CERTIFICATE",
            "content_base64": base64.b64encode(
                b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"
            ).decode(),
        },
    )
    assert blocked.status_code == 422 and "security scanner" in blocked.json()["detail"]


def test_statutory_document_validates_logical_path_before_storage(client, db, monkeypatch):
    user = register_company(client, db)
    employee = m.Employee(
        organization_id=user.organization_id,
        user_id=user.id,
        employee_number="STAT-DOC-1",
        status="ACTIVE",
    )
    db.add(employee)
    db.commit()
    stored = []
    monkeypatch.setattr("backend.api.statutory.storage.put", lambda key, content: stored.append(key))

    response = client.post(
        "/api/statutory/documents",
        json={
            "employee_id": employee.id,
            "file_name": "evidence.txt",
            "content_base64": "ZXZpZGVuY2U=",
            "sub_directory": "../outside",
        },
    )
    assert response.status_code == 422
    assert stored == []

    invalid_template = client.put(
        "/api/statutory/upload-templates",
        json={"code": "INVALID", "name": "Invalid", "content_base64": "not-base64"},
    )
    assert invalid_template.status_code == 422


def test_leave_policy_without_approval_auto_approves_and_resets_annual_usage(client, db):
    user = register_company(client, db)
    employee = m.Employee(
        organization_id=user.organization_id,
        user_id=user.id,
        employee_number="LEAVE-AUTO-1",
        status="ACTIVE",
    )
    db.add(employee)
    db.commit()
    policy_response = client.post(
        "/api/people/leave/policies",
        json={
            "name": "Automatic annual leave",
            "leave_type": "ANNUAL",
            "annual_days": 1,
            "requires_approval": False,
        },
    )
    assert policy_response.status_code == 201, policy_response.text
    policy_id = policy_response.json()["id"]
    db.add(
        m.LeaveRequest(
            employee_id=employee.id,
            policy_id=policy_id,
            start_date=datetime(2026, 11, 4),
            end_date=datetime(2026, 11, 4),
            days=1,
            status="APPROVED",
        )
    )
    db.commit()

    requested = client.post(
        "/api/people/self-service/leave",
        json={
            "policy_id": policy_id,
            "start_date": "2027-11-04T09:00:00+05:30",
            "end_date": "2027-11-04T18:00:00+05:30",
            "days": 1,
            "reason": "Automatic policy",
        },
    )
    assert requested.status_code == 201, requested.text
    assert requested.json()["status"] == "APPROVED"
    assert (
        db.scalar(
            select(m.ApprovalRequest).where(
                m.ApprovalRequest.target_type == "LEAVE_REQUEST",
                m.ApprovalRequest.target_id == requested.json()["id"],
            )
        )
        is None
    )


def test_payroll_formula_overflow_returns_validation_error(client, db):
    register_company(client, db)
    response = client.post(
        "/api/people/payroll/formula/evaluate",
        json={"formula": "1e308 ** 10", "values": {}},
    )
    assert response.status_code == 422
    assert response.json()["detail"] == "Formula arithmetic is invalid"


def test_withdrawing_leave_closes_its_pending_approval(client, db):
    user = register_company(client, db)
    employee = m.Employee(
        organization_id=user.organization_id,
        user_id=user.id,
        employee_number="LEAVE-WITHDRAW-1",
        status="ACTIVE",
    )
    policy = m.LeavePolicy(
        organization_id=user.organization_id,
        name="Approval leave",
        leave_type="ANNUAL",
        annual_days=12,
        requires_approval=True,
    )
    db.add_all([employee, policy])
    db.commit()
    requested = client.post(
        "/api/people/self-service/leave",
        json={
            "policy_id": policy.id,
            "start_date": "2027-11-10T09:00:00+05:30",
            "end_date": "2027-11-10T18:00:00+05:30",
            "days": 1,
            "reason": "Planned leave",
        },
    )
    assert requested.status_code == 201, requested.text
    leave_id = requested.json()["id"]
    approval = db.scalar(
        select(m.ApprovalRequest).where(
            m.ApprovalRequest.target_type == "LEAVE_REQUEST",
            m.ApprovalRequest.target_id == leave_id,
        )
    )
    assert approval and approval.status == "PENDING"

    withdrawn = client.post(f"/api/people/leave/{leave_id}/withdraw")
    assert withdrawn.status_code == 200, withdrawn.text
    db.refresh(approval)
    assert approval.status == "CANCELLED"
    assert approval.decision_note == "Withdrawn by employee"
