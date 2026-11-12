import base64
import csv
import io
import json
import zipfile

import pytest

from backend import models as m
from backend.statutory_service import calculate_income_tax
from tests.test_hr_platform import register_company


def test_pf_correction_configured_split_and_exports_survive_handoff(client, db):
    register_company(client, db)
    payload = {
        "period_year": 2026,
        "period_month": 10,
        "employee_rate": 0.10,
        "employer_rate": 0.10,
        "eps_rate": 0.04,
        "rows": [{"employee_number": "E-1", "gross_basic_monthly": 10000, "employee_pf": 12}],
    }
    created = client.post("/api/statutory/pf/monthly-batches", json=payload)
    assert created.status_code == 201, created.text
    batch_id = created.json()["id"]
    path = f"/api/statutory/pf/monthly-batches/{batch_id}"
    assert created.json()["status"] == "VALIDATION_FAILED"
    assert client.get(path).json()["errors"][0]["row"] == 1
    assert client.get(path).json()["input_rows"][0]["employee_pf"] == 12
    assert client.get(path).json()["totals"]["rules"]["eps_rate"] == 0.04
    assert client.post(path + "/generate-working").status_code == 409
    payload["rows"][0].pop("employee_pf")
    payload.pop("period_year")
    payload.pop("period_month")
    corrected = client.put(path, json=payload)
    assert corrected.status_code == 200, corrected.text
    assert corrected.json()["status"] == "UPLOADED"
    working = client.post(path + "/generate-working")
    assert working.json()["totals"]["employer_eps"] == 400
    assert working.json()["totals"]["employer_epf"] == 600
    assert client.put(path, json=payload).status_code == 409
    assert client.get(path + "/ecr").status_code == 200
    challan = client.post(path + "/challan")
    assert challan.json()["challan"]["employer_eps"] == 400
    assert challan.json()["challan"]["total_payable"] == 2000
    assert challan.json()["challan"]["provider_payment_verified"] is False
    assert client.get(path + "/ecr").status_code == 200
    ready = client.post(path + "/portal-submission-ready")
    assert ready.json()["local_only"] is True
    assert client.get(path + "/ecr").status_code == 200
    archive = client.get(path + "/activity-files")
    with zipfile.ZipFile(io.BytesIO(archive.content)) as bundle:
        saved = json.loads(bundle.read("pf-challan-2026-10.json"))
    assert saved["employer_eps"] == 400
    assert saved["provider_payment_verified"] is False
    assert (
        client.post(
            "/api/statutory/pf/validate-input",
            json={"rows": [{"employee_number": "E2", "gross_basic_monthly": "Infinity"}]},
        ).status_code
        == 422
    )


def test_pf_correction_and_details_are_tenant_scoped(client, db):
    register_company(client, db)
    other_org = m.Organization(name="Other company", normalized_name="other-company")
    db.add(other_org)
    db.flush()
    batch = m.PfMonthlyBatch(
        organization_id=other_org.id, period_year=2026, period_month=10, status="UPLOADED", rows=[]
    )
    db.add(batch)
    db.commit()
    path = f"/api/statutory/pf/monthly-batches/{batch.id}"
    assert client.get(path).status_code == 404
    assert client.put(path, json={"rows": [{"employee_number": "E1", "gross_basic_monthly": 10000}]}).status_code == 404


@pytest.mark.parametrize(
    "income,deductions,slabs",
    [
        (-1, 0, None),
        (float("inf"), 0, None),
        (100, -1, None),
        (100, 0, []),
        (100, 0, [{"upto": None, "rate": -0.1}]),
        (100, 0, [{"upto": None, "rate": 2}]),
        (100, 0, [{"upto": 100, "rate": 0}, {"upto": 50, "rate": 0.1}]),
        (100, 0, [{"upto": None, "rate": 0}, {"upto": 50, "rate": 0.1}]),
        (100, 0, [{"upto": 50, "rate": 0.1}]),
        (100, 0, [{"upto": None, "rate": "nan"}]),
    ],
)
def test_income_tax_rejects_invalid_or_incomplete_configuration(income, deductions, slabs):
    with pytest.raises(ValueError):
        calculate_income_tax(income, deductions, slabs)


def test_income_tax_custom_bands_are_used_without_changing_rates(client, db):
    register_company(client, db)
    response = client.post(
        "/api/statutory/it/income-tax-calculate",
        json={
            "annual_income": 1000,
            "deductions": 100,
            "slabs": [{"upto": 500, "rate": 0}, {"upto": None, "rate": 0.2}],
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["estimated_tax"] == 80
    for payload in ({"annual_income": "nan"}, {"slabs": []}, {"annual_income": -10}):
        assert client.post("/api/statutory/it/income-tax-calculate", json=payload).status_code == 422


def test_statutory_attendance_rejects_bad_hours_and_duplicate_days_atomically(client, db):
    user = register_company(client, db)
    employee = m.Employee(organization_id=user.organization_id, user_id=user.id, employee_number="E-1", status="ACTIVE")
    db.add(employee)
    db.commit()
    item = {"employee_number": "E-1", "work_date": "2026-10-01T09:00:00", "status": "PRESENT", "hours": "invalid"}
    response = client.post("/api/statutory/attendance/import", json={"rows": [item], "dry_run": False})
    assert response.status_code == 200
    assert response.json()["invalid"] == 1
    assert response.json()["committed"] is False
    item["hours"] = 8
    duplicate = {**item, "work_date": "2026-10-01T10:00:00"}
    response = client.post("/api/statutory/attendance/import", json={"rows": [item, duplicate], "dry_run": False})
    assert response.json()["invalid"] == 1
    assert db.query(m.AttendanceRecord).count() == 0
    saved = client.post("/api/statutory/attendance/import", json={"rows": [item], "dry_run": False})
    assert saved.json()["committed"] is True
    record = db.query(m.AttendanceRecord).one()
    assert record.work_date.hour == 0


def test_one_time_workflow_cannot_skip_approval_or_store_invalid_money(client, db):
    register_company(client, db)
    base = "/api/statutory/one-time/projections"
    for value in (-1, "nan", "oops", True):
        assert client.post(base, json={"name": "License", "amount": value}).status_code == 422
    created = client.post(base, json={"name": "License", "state": "APPROVED", "amount": 100})
    assert created.json()["state"] == "DRAFT"
    path = base + "/" + created.json()["id"]
    assert client.post(path + "/fees", json={"amount": -1}).status_code == 422
    assert client.put(path + "/invoice", json={"reconciliation": "PAID"}).status_code == 422
    assert client.put(path + "/invoice", json={"reconciliation": "RECONCILED"}).status_code == 422
    assert client.put(path + "/approval", json={"decision": "REJECTED"}).status_code == 422
    assert client.put(path + "/approval", json={"decision": "APPROVED"}).status_code == 200
    assert client.put(path + "/approval", json={"decision": "REJECTED", "note": "Again"}).status_code == 409


def test_generic_statutory_import_only_reports_commit_after_persistence(client, db):
    user = register_company(client, db)
    payload = {
        "import_type": "PF_MONTHLY",
        "dry_run": False,
        "rows": [{"employee_number": "E1", "gross_basic_monthly": 10000}],
    }
    assert client.post("/api/statutory/import", json=payload).status_code == 422
    assert db.query(m.PfMonthlyBatch).count() == 0
    payload.update(period_year=2026, period_month=10)
    result = client.post("/api/statutory/import", json=payload)
    assert result.status_code == 200, result.text
    assert result.json()["committed"] is True
    assert db.get(m.PfMonthlyBatch, result.json()["id"]).rows[0]["employee_number"] == "E1"
    assert client.post("/api/statutory/import", json=payload).status_code == 409
    employee = m.Employee(organization_id=user.organization_id, user_id=user.id, employee_number="E1")
    db.add(employee)
    db.commit()
    result = client.post(
        "/api/statutory/import",
        json={
            "import_type": "ATTENDANCE",
            "dry_run": False,
            "rows": [{"employee_id": employee.id, "work_date": "2026-10-01", "status": "PRESENT", "hours": 8}],
        },
    )
    assert result.status_code == 200, result.text
    assert result.json()["committed"] is True
    assert db.query(m.AttendanceRecord).one().employee_id == employee.id


def test_pf_csv_template_and_conversion_match_validation_contract(client, db):
    register_company(client, db)
    template = client.get("/api/statutory/pf/upload-template")
    rows = list(csv.DictReader(io.StringIO(template.text)))
    result = client.post("/api/statutory/pf/validate-input", json={"rows": rows})
    assert result.status_code == 200, result.text
    assert result.json()["invalid"] == 0
    converted = client.post(
        "/api/statutory/pf/convert-client-input",
        json={
            "file_name": "input.csv",
            "file_base64": base64.b64encode(b"employee_number,gross_basic_monthly\nE1,10000\n").decode(),
        },
    )
    assert converted.status_code == 200, converted.text
    text = base64.b64decode(converted.json()["content_base64"]).decode()
    result = client.post("/api/statutory/pf/validate-input", json={"rows": list(csv.DictReader(io.StringIO(text)))})
    assert result.status_code == 200, result.text
    assert result.json()["invalid"] == 0
