import base64

import pytest
from sqlalchemy import delete, select

from backend import models as m
from backend import storage
from tests.test_hr_platform import register_company

PF_INPUT = {
    "period_year": 2026,
    "period_month": 10,
    "employee_rate": 0.05,
    "employer_rate": 0.05,
    "eps_rate": 0.01,
    "rows": [{"employee_number": "E-STAT", "gross_basic_monthly": 1000}],
}


def restrict_permissions(db, user, *permissions):
    role = m.SystemRole(name="statutory_test_limited", display_name="Statutory test role")
    db.add(role)
    db.flush()
    db.execute(delete(m.UserRole).where(m.UserRole.user_id == user.id))
    user.primary_role_id = role.id
    db.add(m.UserRole(user_id=user.id, role_id=role.id, is_primary=True))
    for name in permissions:
        permission = db.scalar(select(m.Permission).where(m.Permission.name == name))
        assert permission is not None
        db.add(m.RolePermission(role_id=role.id, permission_id=permission.id))
    db.commit()


@pytest.fixture
def statutory_case(client, db):
    user = register_company(client, db)
    employee = m.Employee(organization_id=user.organization_id, user_id=user.id, employee_number="E-STAT")
    db.add(employee)
    db.commit()
    upload = {
        "employee_id": employee.id,
        "document_type": "ACKNOWLEDGEMENT",
        "file_name": "receipt.txt",
        "content_base64": base64.b64encode(b"Uploaded document, not a verified PF filing").decode(),
    }
    document = client.post("/api/statutory/documents", json=upload)
    assert document.status_code == 201, document.text
    return user, employee, upload, db.get(m.EmployeeDocument, document.json()["id"])


@pytest.mark.parametrize("prefix", ["/api/Compliance/", "/api/statutory/legacy-central/"])
@pytest.mark.parametrize(
    "operation",
    [
        "ImportFromExcel",
        "UploadStatutoryDocuments",
        "DeleteComplianceDocument",
        "Insert_UpdateLocation",
        "DownloadToDoDocumentsZip",
        "ProcessToDoActivities",
        "ExportEmployeeDetails",
    ],
)
def test_payroll_reader_cannot_bypass_target_permissions(client, db, statutory_case, prefix, operation):
    user, _, upload, document = statutory_case
    before = storage.get(document.storage_key)
    restrict_permissions(db, user, "payroll.read")
    payloads = {
        "ImportFromExcel": {**PF_INPUT, "import_type": "PF_MONTHLY", "dry_run": False},
        "UploadStatutoryDocuments": upload,
        "DeleteComplianceDocument": {"document_id": document.id},
        "Insert_UpdateLocation": [{"code": "BAD", "name": "Unauthorized location"}],
        "DownloadToDoDocumentsZip": {"document_ids": [document.id]},
        "ProcessToDoActivities": {"ids": [document.id]},
        "ExportEmployeeDetails": {},
    }
    response = client.post(prefix + operation, json=payloads[operation])
    assert response.status_code == 403, response.text
    assert "Permission required" in response.text
    db.expire_all()
    assert db.scalar(select(m.PfMonthlyBatch)) is None
    assert db.scalar(select(m.StatutoryLocation)) is None
    assert db.get(m.EmployeeDocument, document.id).status == "PENDING"
    assert storage.get(document.storage_key) == before


def test_payroll_manager_still_needs_document_permission_for_legacy_upload(client, db, statutory_case):
    user, _, upload, _ = statutory_case
    restrict_permissions(db, user, "payroll.read", "payroll.manage")
    for path in ("/api/statutory/documents", "/api/Compliance/UploadStatutoryDocuments"):
        response = client.post(path, json=upload)
        assert response.status_code == 403
    imported = client.post(
        "/api/Compliance/ImportFromExcel", json={**PF_INPUT, "import_type": "PF_MONTHLY", "dry_run": False}
    )
    assert imported.status_code == 200, imported.text
    assert imported.json()["status"] == "UPLOADED" and imported.json()["committed"] is True


@pytest.mark.parametrize("prefix", ["/api/StatutoryConfiguration/", "/api/statutory/legacy-configuration/"])
def test_configuration_manager_cannot_bypass_template_document_permissions(client, db, statutory_case, prefix):
    user, _, _, _ = statutory_case
    restrict_permissions(db, user, "organization.manage")
    payload = {
        "code": "ACK",
        "name": "Receipt template",
        "file_name": "receipt.txt",
        "content_base64": base64.b64encode(b"Receipt template").decode(),
    }
    assert client.put("/api/statutory/upload-templates", json=payload).status_code == 403
    response = client.post(prefix + "SaveUploadTemplate", json=payload)
    assert response.status_code == 403, response.text
    assert db.scalar(select(m.StatutoryConfiguration)) is None


def assert_unverified(value):
    assert value["local_only"] is True
    assert value["filing_status"] == "UNVERIFIED" and value["payment_status"] == "UNVERIFIED"
    assert value["government_filing_verified"] is False and value["provider_payment_verified"] is False


@pytest.mark.parametrize(
    "claim",
    [
        {"status": "FILED"},
        {"payment_status": "PAID"},
        {"government_filing_verified": True},
        {"provider_payment_verified": True},
        {"acknowledgement_id": "unverified-claim"},
    ],
)
def test_local_pf_transitions_reject_filing_claims_and_keep_portal_ready_pending(client, db, statutory_case, claim):
    user, _, _, document = statutory_case
    # A generic uploaded acknowledgement and a local fee/invoice cannot certify a batch.
    projection = client.post("/api/statutory/one-time/projections", json={"name": "Local fee", "amount": 100}).json()
    assert (
        client.put(
            f"/api/statutory/one-time/projections/{projection['id']}/invoice",
            json={"number": "LOCAL-1", "amount": 100, "reconciliation": "RECONCILED"},
        ).status_code
        == 200
    )
    created = client.post("/api/statutory/pf/monthly-batches", json=PF_INPUT)
    assert created.status_code == 201, created.text
    batch_id = created.json()["id"]
    path = f"/api/statutory/pf/monthly-batches/{batch_id}"
    assert client.post(path + "/portal-submission-ready").status_code == 409
    for action, before, after in (
        ("generate-working", "UPLOADED", "WORKING_GENERATED"),
        ("challan", "WORKING_GENERATED", "CHALLAN_READY"),
        ("portal-submission-ready", "CHALLAN_READY", "PORTAL_SUBMISSION_READY"),
    ):
        rejected = client.post(path + "/" + action, json=claim)
        assert rejected.status_code == 422, rejected.text
        assert client.get(path).json()["status"] == before
        accepted = client.post(path + "/" + action, json={})
        assert accepted.status_code == 200, accepted.text
        assert accepted.json()["status"] == after
        assert_unverified(accepted.json())
    details = client.get(path).json()
    assert_unverified(details)
    assert details["totals"]["challan"]["status"] == "READY_FOR_PAYMENT"
    assert details["totals"]["challan"]["provider_payment_verified"] is False
    assert_unverified(client.get(path + "/challan").json())
    assert_unverified(client.get("/api/statutory/pf/monthly-batches").json()["items"][0])
    assert_unverified(client.get("/api/statutory/pf/monthly-activities").json()["items"][0])
    for todo_path in ("/api/statutory/todo", "/api/Compliance/GetPendingToDoList"):
        pending = client.get(todo_path).json()["items"]
        batch = next(item for item in pending if item["id"] == batch_id)
        assert batch["status"] == "PORTAL_SUBMISSION_READY"
        assert_unverified(batch)
    assert client.post("/api/statutory/todo/run", json={"ids": [batch_id, document.id]}).status_code == 200
    db.expire_all()
    assert db.get(m.PfMonthlyBatch, batch_id).status == "PORTAL_SUBMISSION_READY"
    assert db.get(m.EmployeeDocument, document.id).status == "PENDING"
    assert client.post(path + "/filed", json={"acknowledgement_id": document.id}).status_code == 404


@pytest.mark.parametrize("status", ["FILED", "PAID"])
def test_pf_import_rejects_status_injection_instead_of_reporting_it_committed(client, db, status):
    register_company(client, db)
    for path in ("/api/statutory/import", "/api/Compliance/ImportFromExcel"):
        response = client.post(path, json={**PF_INPUT, "import_type": "PF_MONTHLY", "dry_run": False, "status": status})
        assert response.status_code == 422, response.text
    assert db.scalar(select(m.PfMonthlyBatch)) is None


def test_failed_validation_remains_pending_and_cross_tenant_records_are_inaccessible(client, db, statutory_case):
    user, _, upload, document = statutory_case
    failed = client.post(
        "/api/statutory/pf/monthly-batches", json={**PF_INPUT, "rows": [{**PF_INPUT["rows"][0], "employee_pf": 999}]}
    )
    assert failed.json()["status"] == "VALIDATION_FAILED"
    pending = client.get("/api/statutory/todo").json()["items"]
    assert any(item["id"] == failed.json()["id"] for item in pending)
    original_organization_id = user.organization_id
    other = m.Organization(name="Other statutory tenant", normalized_name="other statutory tenant")
    db.add(other)
    db.flush()
    user.organization_id = other.id
    db.commit()
    path = f"/api/statutory/pf/monthly-batches/{failed.json()['id']}"
    for suffix in ("generate-working", "challan", "portal-submission-ready"):
        assert client.post(path + "/" + suffix).status_code == 404
    assert client.get(path).status_code == 404
    assert client.get("/api/statutory/todo").json()["items"] == []
    assert client.post("/api/Compliance/DeleteComplianceDocument", json={"document_id": document.id}).status_code == 404
    assert client.post("/api/Compliance/UploadStatutoryDocuments", json=upload).status_code == 404
    db.expire_all()
    assert db.get(m.PfMonthlyBatch, failed.json()["id"]).organization_id == original_organization_id
    assert db.get(m.EmployeeDocument, document.id) is not None
