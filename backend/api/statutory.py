import base64
import binascii
import copy
import csv
import io
import json
import math
import zipfile
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import ValidationError
from sqlalchemy import select

from backend import models as m
from backend import schemas as s
from backend import storage, storage_manifest
from backend.config import settings
from backend.db import get_db
from backend.hr_access import organization_id_for
from backend.security import audit, encrypt, require_permission
from backend.statutory_service import (
    calculate_hra_values,
    calculate_income_tax,
    calculate_pf_challan,
    calculate_pf_values,
    calculate_pf_working_totals,
    nonnegative_amount,
    validate_pf_rows,
)
from backend.upload_security import scan_upload

router = APIRouter(prefix="/api/statutory", tags=["Statutory compliance"])
legacy_compliance_router = APIRouter(prefix="/api/Compliance", tags=["Legacy statutory compatibility"])
legacy_configuration_router = APIRouter(prefix="/api/StatutoryConfiguration", tags=["Legacy statutory compatibility"])


def _pf_verification_state():
    # These APIs prepare local artifacts only. Neither credentials, an ECR,
    # an invoice nor a generic document upload verifies a government filing.
    return {
        "local_only": True,
        "filing_status": "UNVERIFIED",
        "payment_status": "UNVERIFIED",
        "government_filing_verified": False,
        "provider_payment_verified": False,
    }


@router.get("/locations")
def statutory_locations(user=Depends(require_permission("organization.manage")), db=Depends(get_db)):
    rows = db.scalars(
        select(m.StatutoryLocation)
        .where(m.StatutoryLocation.organization_id == organization_id_for(user), m.StatutoryLocation.active.is_(True))
        .order_by(m.StatutoryLocation.name)
    ).all()
    return {
        "items": [
            {"id": x.id, "code": x.code, "name": x.name, "state": x.state, "address": x.address, "active": x.active}
            for x in rows
        ]
    }


@router.put("/locations")
def save_statutory_location(
    data: s.StatutoryLocationInput, user=Depends(require_permission("organization.manage")), db=Depends(get_db)
):
    organization_id = organization_id_for(user)
    row = db.scalar(
        select(m.StatutoryLocation).where(
            m.StatutoryLocation.organization_id == organization_id, m.StatutoryLocation.code == data.code
        )
    )
    if row is None:
        row = m.StatutoryLocation(organization_id=organization_id, code=data.code)
        db.add(row)
    row.name, row.state, row.address, row.active = data.name, data.state, data.address, data.active
    audit(db, user.id, "statutory.location.saved", row.id, code=row.code)
    db.commit()
    db.refresh(row)
    return {
        "id": row.id,
        "code": row.code,
        "name": row.name,
        "state": row.state,
        "address": row.address,
        "active": row.active,
    }


@router.delete("/locations/{location_id}")
def archive_statutory_location(
    location_id: str, user=Depends(require_permission("organization.manage")), db=Depends(get_db)
):
    row = db.scalar(
        select(m.StatutoryLocation).where(
            m.StatutoryLocation.id == location_id, m.StatutoryLocation.organization_id == organization_id_for(user)
        )
    )
    if not row:
        raise HTTPException(404, "Statutory location not found")
    row.active = False
    audit(db, user.id, "statutory.location.archived", row.id)
    db.commit()
    return {"id": row.id, "active": row.active}


@router.post("/it/hra-calculate")
def calculate_hra(data: s.HraCalculationInput, user=Depends(require_permission("payroll.read"))):
    """Calculate the three-way HRA exemption limit used by the IT calculator."""
    return calculate_hra_values(
        data.basic_salary_monthly, data.hra_received_monthly, data.rent_paid_monthly, data.city_type, data.months
    )


@router.post("/it/income-tax-calculate")
def calculate_income_tax_endpoint(data: dict, user=Depends(require_permission("payroll.read"))):
    try:
        result = calculate_income_tax(data.get("annual_income", 0), data.get("deductions", 0), data.get("slabs"))
    except (TypeError, ValueError, KeyError) as exc:
        raise HTTPException(422, str(exc)) from None
    return result


@router.post("/it/components")
def it_components(data: list[dict], user=Depends(require_permission("payroll.read")), db=Depends(get_db)):
    """Return local, organization-scoped IT declaration components for the ESS calculator."""
    rows = db.scalars(
        select(m.StatutoryConfiguration)
        .where(
            m.StatutoryConfiguration.organization_id == organization_id_for(user),
            m.StatutoryConfiguration.config_type == "IT_COMPONENT",
        )
        .order_by(m.StatutoryConfiguration.name)
    ).all()
    configured = [
        {
            "description": row.name,
            "tooltip": row.description or "",
            "category": row.code,
            "categoryid": index + 1,
            "itemid": row.id,
            "amount": (data[index].get("amount", "0") if index < len(data) else "0"),
            "isEditable": 1,
            "maxlimit": row.value or "",
        }
        for index, row in enumerate(rows)
    ]
    if configured:
        return {"items": configured}
    defaults = [
        ("House Rent Allowance", "HRA", "Enter annual HRA received"),
        ("Section 80C Investments", "SECTION_80C", "Eligible investments and savings"),
        ("Home Loan Interest", "SECTION_24", "Interest paid on housing loan"),
    ]
    return {
        "items": [
            {
                "description": name,
                "tooltip": tip,
                "category": code,
                "categoryid": index + 1,
                "itemid": index + 1,
                "amount": data[index].get("amount", "0") if index < len(data) else "0",
                "isEditable": 1,
                "maxlimit": "",
            }
            for index, (name, code, tip) in enumerate(defaults)
        ]
    }


@router.post("/pf/contribution-calculate")
def calculate_pf_contribution(data: s.PfContributionInput, user=Depends(require_permission("payroll.read"))):
    """Calculate an auditable monthly PF/EPS split used by PF processing."""
    return calculate_pf_values(
        data.gross_basic_monthly,
        data.wage_ceiling,
        data.use_ceiling,
        data.employee_rate,
        data.employer_rate,
        data.eps_rate,
        data.months,
    )


@router.post("/pf/validate-input")
def validate_pf_input(data: s.PfMonthlyValidationInput, user=Depends(require_permission("payroll.read"))):
    """Validate monthly PF upload rows and return reviewable row-level errors."""
    if not math.isfinite(data.wage_ceiling):
        raise HTTPException(422, "wage_ceiling must be finite")
    if any(
        value is not None and not math.isfinite(value)
        for row in data.rows
        for value in (row.gross_basic_monthly, row.employee_pf, row.employer_pf)
    ):
        raise HTTPException(422, "PF wages and contributions must be finite")
    return validate_pf_rows(
        data.rows, data.wage_ceiling, data.use_ceiling, data.employee_rate, data.employer_rate, data.eps_rate
    )


@router.get("/pf/upload-template")
def pf_upload_template(user=Depends(require_permission("payroll.read"))):
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["employee_number", "uan", "gross_basic_monthly", "working_days"])
    writer.writerow(["EMP-001", "100000000000", "15000", "26"])
    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=pf-upload-template.csv"},
    )


@router.post("/pf/convert-client-input")
def convert_client_pf_input(
    data: s.PfClientInputConversionInput, user=Depends(require_permission("payroll.manage")), db=Depends(get_db)
):
    """Convert a client CSV into the standard local PF upload format.

    The legacy endpoint accepted Excel and delegated mapping to a service. This
    implementation deliberately supports CSV only so conversion stays local,
    deterministic, and dependency-free; validation is performed by the normal
    PF upload endpoint afterwards.
    """
    if "/" in data.file_name or "\\" in data.file_name or data.file_name in {".", ".."}:
        raise HTTPException(422, "File name must not contain a path")
    try:
        raw = base64.b64decode(data.file_base64, validate=True)
        text = raw.decode("utf-8-sig")
    except (binascii.Error, UnicodeDecodeError) as exc:
        raise HTTPException(422, "file_base64 must contain a valid UTF-8 CSV") from exc
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise HTTPException(422, "CSV must contain a header row")
    mapping = data.column_mapping or {}
    standard = ["employee_number", "uan", "gross_basic_monthly", "working_days"]
    missing = [
        key for key in ("employee_number", "gross_basic_monthly") if mapping.get(key, key) not in reader.fieldnames
    ]
    if missing:
        raise HTTPException(422, f"CSV is missing required PF columns: {', '.join(missing)}")
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=standard)
    writer.writeheader()
    count = 0
    for row in reader:
        writer.writerow(
            {key: row.get(mapping.get(key, key), "") or ("26" if key == "working_days" else "") for key in standard}
        )
        count += 1
    audit(db, user.id, "statutory.pf.client_input.converted", data.file_name, rows=count)
    return {
        "file_name": "pf-converted.csv",
        "rows": count,
        "content_base64": base64.b64encode(output.getvalue().encode("utf-8")).decode("ascii"),
        "local_only": True,
    }


@router.get("/import-types")
def statutory_import_types(user=Depends(require_permission("payroll.read"))):
    """List statutory spreadsheet types supported by the local application."""
    return {
        "items": [
            {
                "code": "PF_MONTHLY",
                "name": "PF monthly contribution batch",
                "template_path": "/statutory/pf/upload-template",
                "format": "CSV/XLSX",
                "local_only": True,
            },
            {
                "code": "STATUTORY_LOCATION",
                "name": "Statutory location master",
                "template_path": "/statutory/location-import-template",
                "format": "CSV/XLSX",
                "local_only": True,
            },
        ]
    }


@router.get("/location-import-template")
def location_import_template(user=Depends(require_permission("organizations.read"))):
    output = io.StringIO(newline="")
    csv.writer(output).writerow(["code", "name", "state", "address", "active"])
    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="statutory-location-template.csv"'},
    )


@router.get("/attendance-import-template")
def statutory_attendance_import_template(user=Depends(require_permission("payroll.read"))):
    output = io.StringIO(newline="")
    csv.writer(output).writerow(["employee_number", "work_date", "status", "hours", "note"])
    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="statutory-attendance-template.csv"'},
    )


@router.post("/attendance/import")
def import_statutory_attendance(data: dict, user=Depends(require_permission("payroll.manage")), db=Depends(get_db)):
    rows = data.get("rows")
    if not isinstance(rows, list) or not rows or len(rows) > 5000:
        raise HTTPException(422, "rows must be a non-empty list of at most 5000 records")
    organization_id = organization_id_for(user)
    employees = {
        employee.employee_number: employee
        for employee in db.scalars(select(m.Employee).where(m.Employee.organization_id == organization_id)).all()
    }
    errors = []
    prepared = []
    allowed = {"PRESENT", "ABSENT", "LEAVE", "HOLIDAY", "HALF_DAY"}
    for index, item in enumerate(rows):
        if not isinstance(item, dict):
            errors.append({"row": index + 1, "error": "Each row must be an object"})
            continue
        employee = employees.get(str(item.get("employee_number") or ""))
        status = str(item.get("status") or "").upper()
        if not employee:
            errors.append({"row": index + 1, "error": "Unknown employee_number"})
            continue
        if status not in allowed:
            errors.append({"row": index + 1, "error": "Invalid attendance status"})
            continue
        try:
            work_date = datetime.fromisoformat(str(item.get("work_date")).replace("Z", "+00:00")).replace(tzinfo=None)
        except (TypeError, ValueError):
            errors.append({"row": index + 1, "error": "work_date must be ISO-8601"})
            continue
        try:
            hours = nonnegative_amount(item.get("hours", 0), "hours")
            if hours > 24:
                raise ValueError("hours cannot exceed 24")
        except ValueError as exc:
            errors.append({"row": index + 1, "error": str(exc)})
            continue
        # Attendance is keyed by calendar day, not the supplied clock time.
        work_date = work_date.replace(hour=0, minute=0, second=0, microsecond=0)
        if any(existing.id == employee.id and day == work_date for existing, day, *_ in prepared):
            errors.append({"row": index + 1, "error": "Duplicate employee and work date"})
            continue
        prepared.append((employee, work_date, status, hours, str(item.get("note") or "")))
    if errors or bool(data.get("dry_run", True)):
        return {
            "valid": len(prepared),
            "invalid": len(errors),
            "errors": errors,
            "committed": False,
            "local_only": True,
        }
    for employee, work_date, status, hours, note in prepared:
        record = db.scalar(
            select(m.AttendanceRecord).where(
                m.AttendanceRecord.employee_id == employee.id, m.AttendanceRecord.work_date == work_date
            )
        )
        if record is None:
            record = m.AttendanceRecord(employee_id=employee.id, work_date=work_date)
            db.add(record)
        record.status = status
        record.hours = hours
        record.note = note
        record.source = "STATUTORY_IMPORT"
    audit(db, user.id, "statutory.attendance.imported", organization_id, rows=len(prepared))
    db.commit()
    return {"valid": len(prepared), "invalid": 0, "errors": [], "committed": True, "local_only": True}


@router.post("/locations/import")
def import_statutory_locations(data: dict, user=Depends(require_permission("organization.manage")), db=Depends(get_db)):
    rows = data.get("rows")
    if not isinstance(rows, list) or not rows or len(rows) > 5000:
        raise HTTPException(422, "rows must be a non-empty list of at most 5000 records")
    errors = []
    for index, item in enumerate(rows):
        if (
            not isinstance(item, dict)
            or not str(item.get("code") or "").strip()
            or not str(item.get("name") or "").strip()
        ):
            errors.append({"row": index + 1, "error": "code and name are required"})
    if errors or bool(data.get("dry_run", True)):
        return {
            "valid": len(rows) - len(errors),
            "invalid": len(errors),
            "errors": errors,
            "committed": False,
            "local_only": True,
        }
    organization_id = organization_id_for(user)
    saved = []
    for item in rows:
        code = str(item["code"]).strip()
        row = db.scalar(
            select(m.StatutoryLocation).where(
                m.StatutoryLocation.organization_id == organization_id, m.StatutoryLocation.code == code
            )
        )
        if row is None:
            row = m.StatutoryLocation(organization_id=organization_id, code=code)
            db.add(row)
        row.name = str(item["name"]).strip()
        row.state = str(item.get("state") or "")
        row.address = str(item.get("address") or "")
        row.active = bool(item.get("active", True))
        saved.append(row.code)
    audit(db, user.id, "statutory.locations.imported", organization_id, rows=len(saved))
    db.commit()
    return {"valid": len(saved), "invalid": 0, "errors": [], "committed": True, "codes": saved, "local_only": True}


@router.get("/employee-details-export")
def export_employee_details(status: str = "ALL", user=Depends(require_permission("reports.read")), db=Depends(get_db)):
    """Export organization-scoped employee master details as local CSV."""
    query = select(m.Employee).where(m.Employee.organization_id == organization_id_for(user))
    normalized = status.upper()
    if normalized in {"CURRENT", "ACTIVE"}:
        query = query.where(m.Employee.status.in_(["ACTIVE", "ONBOARDING"]))
    elif normalized in {"PAST", "EXITED"}:
        query = query.where(m.Employee.status.in_(["EXITED", "EXIT_PENDING"]))
    elif normalized != "ALL":
        raise HTTPException(422, "status must be CURRENT, PAST, or ALL")
    rows = db.scalars(query.order_by(m.Employee.employee_number)).all()
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["employee_id", "employee_number", "status", "employment_type", "joined_at", "email"])
    for row in rows:
        writer.writerow(
            [
                row.id,
                row.employee_number,
                row.status,
                row.employment_type,
                row.joined_at.isoformat() if row.joined_at else "",
                (row.profile or {}).get("email", ""),
            ]
        )
    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="employee-details.csv"'},
    )


@router.post("/import")
def statutory_import(data: dict, user=Depends(require_permission("payroll.manage")), db=Depends(get_db)):
    """Preview or commit a supported local statutory import payload."""
    import_type = str(data.get("import_type") or "").strip().upper()
    rows = data.get("rows")
    if import_type not in {"PF_MONTHLY", "ATTENDANCE"}:
        raise HTTPException(422, "import_type must be PF_MONTHLY or ATTENDANCE")
    if import_type == "PF_MONTHLY" and set(data).intersection(
        {
            "status",
            "filing_status",
            "payment_status",
            "government_filing_verified",
            "provider_payment_verified",
            "acknowledgement_id",
            "acknowledgement",
        }
    ):
        raise HTTPException(
            422, "PF import prepares local records; filing, payment and acknowledgement claims are not accepted"
        )
    if not isinstance(rows, list) or not rows:
        raise HTTPException(422, "rows must be a non-empty list")
    if len(rows) > 5000:
        raise HTTPException(422, "rows cannot exceed 5000 records")
    dry_run = bool(data.get("dry_run", True))
    if import_type == "ATTENDANCE":
        employees = {
            employee.id: employee.employee_number
            for employee in db.scalars(
                select(m.Employee).where(m.Employee.organization_id == organization_id_for(user))
            ).all()
        }
        normalized = [
            {**row, "employee_number": row.get("employee_number") or employees.get(row.get("employee_id"), "")}
            if isinstance(row, dict)
            else row
            for row in rows
        ]
        return {
            "import_type": import_type,
            **import_statutory_attendance({"rows": normalized, "dry_run": dry_run}, user=user, db=db),
        }
    payload = {key: data[key] for key in s.PfMonthlyBatchInput.model_fields if key in data}
    try:
        validated = s.PfMonthlyValidationInput.model_validate(
            {key: value for key, value in payload.items() if key not in {"period_year", "period_month"}}
        )
        validation = validate_pf_input(validated, user)
        if validation["invalid"] or dry_run:
            return {"import_type": import_type, **validation, "committed": False, "local_only": True}
        batch_input = s.PfMonthlyBatchInput.model_validate(payload)
    except ValidationError as exc:
        raise HTTPException(422, str(exc)) from None
    batch = upload_pf_batch(batch_input, user=user, db=db)
    return {"import_type": import_type, **batch, "errors": [], "committed": True, "local_only": True}


@router.post("/pf/validation-error-report")
def pf_validation_error_report(data: s.PfMonthlyValidationInput, user=Depends(require_permission("payroll.read"))):
    validation = validate_pf_input(data, user)
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["row", "employee_number", "errors"])
    for item in validation.get("errors", []):
        writer.writerow([item.get("row", ""), item.get("employee_number", ""), "; ".join(item.get("errors", []))])
    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=pf-validation-errors.csv"},
    )


@router.post("/pf/monthly-batches", status_code=201)
def upload_pf_batch(
    data: s.PfMonthlyBatchInput, user=Depends(require_permission("payroll.manage")), db=Depends(get_db)
):
    organization_id = organization_id_for(user)
    existing = db.scalar(
        select(m.PfMonthlyBatch).where(
            m.PfMonthlyBatch.organization_id == organization_id,
            m.PfMonthlyBatch.period_year == data.period_year,
            m.PfMonthlyBatch.period_month == data.period_month,
        )
    )
    if existing:
        raise HTTPException(409, "A PF batch already exists for this period")
    validation = validate_pf_input(data, user)
    batch = m.PfMonthlyBatch(
        organization_id=organization_id,
        period_year=data.period_year,
        period_month=data.period_month,
        status="UPLOADED" if not validation["errors"] else "VALIDATION_FAILED",
        rows=validation["rows"],
        errors=validation["errors"],
        totals={
            "rules": data.model_dump(exclude={"rows", "period_year", "period_month"}),
            "input_rows": [row.model_dump() for row in data.rows],
        },
    )
    db.add(batch)
    audit(
        db,
        user.id,
        "statutory.pf.batch.uploaded",
        batch.id,
        period_year=data.period_year,
        period_month=data.period_month,
        invalid=validation["invalid"],
    )
    db.commit()
    db.refresh(batch)
    return {
        "id": batch.id,
        "status": batch.status,
        "total": validation["total"],
        "valid": validation["valid"],
        "invalid": validation["invalid"],
    }


@router.post("/pf/monthly-batches/{batch_id}/generate-working")
def generate_pf_working(
    batch_id: str,
    data: s.Input | None = None,
    user=Depends(require_permission("payroll.manage")),
    db=Depends(get_db),
):
    batch = db.scalar(
        select(m.PfMonthlyBatch).where(
            m.PfMonthlyBatch.id == batch_id, m.PfMonthlyBatch.organization_id == organization_id_for(user)
        )
    )
    if not batch:
        raise HTTPException(404, "PF batch not found")
    if batch.status != "UPLOADED":
        raise HTTPException(409, "Only a validated uploaded batch can generate PF working")
    rows = batch.rows or []
    totals = calculate_pf_working_totals(rows)
    batch.totals = {**(batch.totals or {}), **totals}
    batch.status = "WORKING_GENERATED"
    audit(db, user.id, "statutory.pf.working.generated", batch.id, **totals)
    db.commit()
    return {"id": batch.id, "status": batch.status, "totals": totals, **_pf_verification_state()}


@router.get("/pf/monthly-batches/{batch_id}")
def pf_batch_details(batch_id: str, user=Depends(require_permission("payroll.read")), db=Depends(get_db)):
    batch = db.scalar(
        select(m.PfMonthlyBatch).where(
            m.PfMonthlyBatch.id == batch_id, m.PfMonthlyBatch.organization_id == organization_id_for(user)
        )
    )
    if not batch:
        raise HTTPException(404, "PF batch not found")
    return {
        "id": batch.id,
        "period_year": batch.period_year,
        "period_month": batch.period_month,
        "status": batch.status,
        "rows": batch.rows or [],
        "errors": batch.errors or [],
        "totals": batch.totals or {},
        "input_rows": (batch.totals or {}).get("input_rows", batch.rows or []),
        **_pf_verification_state(),
    }


@router.put("/pf/monthly-batches/{batch_id}")
def correct_pf_batch(
    batch_id: str,
    data: s.PfMonthlyValidationInput,
    user=Depends(require_permission("payroll.manage")),
    db=Depends(get_db),
):
    batch = db.scalar(
        select(m.PfMonthlyBatch)
        .where(m.PfMonthlyBatch.id == batch_id, m.PfMonthlyBatch.organization_id == organization_id_for(user))
        .with_for_update()
    )
    if not batch:
        raise HTTPException(404, "PF batch not found")
    if batch.status not in {"UPLOADED", "VALIDATION_FAILED"}:
        raise HTTPException(409, "Generated PF working cannot be replaced")
    validation = validate_pf_input(data, user)
    batch.rows, batch.errors = validation["rows"], validation["errors"]
    batch.totals = {"rules": data.model_dump(exclude={"rows"}), "input_rows": [row.model_dump() for row in data.rows]}
    batch.status = "VALIDATION_FAILED" if validation["invalid"] else "UPLOADED"
    audit(db, user.id, "statutory.pf.batch.corrected", batch.id, invalid=validation["invalid"])
    db.commit()
    return {"id": batch.id, "status": batch.status, **validation, "local_only": True}


@router.get("/pf/monthly-batches")
def pf_batches(user=Depends(require_permission("payroll.read")), db=Depends(get_db)):
    rows = db.scalars(
        select(m.PfMonthlyBatch)
        .where(m.PfMonthlyBatch.organization_id == organization_id_for(user))
        .order_by(m.PfMonthlyBatch.period_year.desc(), m.PfMonthlyBatch.period_month.desc())
    ).all()
    return {
        "items": [
            {
                "id": row.id,
                "period_year": row.period_year,
                "period_month": row.period_month,
                "status": row.status,
                "errors": len(row.errors or []),
                "totals": row.totals,
                **_pf_verification_state(),
            }
            for row in rows
        ]
    }


@router.get("/pf/monthly-activities")
def pf_monthly_activities(user=Depends(require_permission("payroll.read")), db=Depends(get_db)):
    rows = db.scalars(
        select(m.PfMonthlyBatch)
        .where(m.PfMonthlyBatch.organization_id == organization_id_for(user))
        .order_by(m.PfMonthlyBatch.period_year.desc(), m.PfMonthlyBatch.period_month.desc())
    ).all()
    return {
        "items": [
            {
                "id": row.id,
                "period": f"{row.period_year}-{row.period_month:02d}",
                "status": row.status,
                "employee_count": len(row.rows or []),
                "errors": len(row.errors or []),
                "working_ready": row.status in {"WORKING_GENERATED", "CHALLAN_READY", "PORTAL_SUBMISSION_READY"},
                "challan_ready": row.status in {"CHALLAN_READY", "PORTAL_SUBMISSION_READY"},
                **_pf_verification_state(),
            }
            for row in rows
        ]
    }


@router.get("/pf/monthly-batches/{batch_id}/ecr")
def download_pf_ecr(batch_id: str, user=Depends(require_permission("payroll.read")), db=Depends(get_db)):
    batch = db.scalar(
        select(m.PfMonthlyBatch).where(
            m.PfMonthlyBatch.id == batch_id, m.PfMonthlyBatch.organization_id == organization_id_for(user)
        )
    )
    if not batch:
        raise HTTPException(404, "PF batch not found")
    if batch.status not in {"WORKING_GENERATED", "CHALLAN_READY", "PORTAL_SUBMISSION_READY"}:
        raise HTTPException(409, "PF working must be generated before ECR export")
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["UAN", "EMPLOYEE_NUMBER", "PENSIONABLE_WAGE", "EMPLOYEE_PF", "EMPLOYER_PF"])
    for row in batch.rows or []:
        writer.writerow(
            [
                row.get("uan") or "",
                row["employee_number"],
                f"{row['pensionable_wage']:.2f}",
                f"{row['employee_pf']:.2f}",
                f"{row['employer_pf']:.2f}",
            ]
        )
    filename = f"pf-ecr-{batch.period_year}-{batch.period_month:02d}.csv"
    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/pf/monthly-batches/{batch_id}/challan")
def prepare_pf_challan(
    batch_id: str,
    data: s.Input | None = None,
    user=Depends(require_permission("payroll.manage")),
    db=Depends(get_db),
):
    batch = db.scalar(
        select(m.PfMonthlyBatch).where(
            m.PfMonthlyBatch.id == batch_id, m.PfMonthlyBatch.organization_id == organization_id_for(user)
        )
    )
    if not batch:
        raise HTTPException(404, "PF batch not found")
    if batch.status != "WORKING_GENERATED":
        raise HTTPException(409, "PF working must be generated before challan preparation")
    totals = batch.totals or {}
    challan = calculate_pf_challan(totals, batch.period_year, batch.period_month)
    batch.totals = {**totals, "challan": challan}
    batch.status = "CHALLAN_READY"
    audit(db, user.id, "statutory.pf.challan.prepared", batch.id, total_payable=challan["total_payable"])
    db.commit()
    return {"id": batch.id, "status": batch.status, "challan": challan, **_pf_verification_state()}


@router.get("/pf/monthly-batches/{batch_id}/challan")
def get_pf_challan(batch_id: str, user=Depends(require_permission("payroll.read")), db=Depends(get_db)):
    batch = db.scalar(
        select(m.PfMonthlyBatch).where(
            m.PfMonthlyBatch.id == batch_id, m.PfMonthlyBatch.organization_id == organization_id_for(user)
        )
    )
    if not batch:
        raise HTTPException(404, "PF batch not found")
    challan = (batch.totals or {}).get("challan")
    if not challan:
        raise HTTPException(409, "Prepare the challan before retrieving output")
    return {
        "id": batch.id,
        "period_year": batch.period_year,
        "period_month": batch.period_month,
        "challan": challan,
        **_pf_verification_state(),
    }


@router.get("/pf/monthly-batches/{batch_id}/activity-files")
def download_pf_activity_files(batch_id: str, user=Depends(require_permission("payroll.read")), db=Depends(get_db)):
    batch = db.scalar(
        select(m.PfMonthlyBatch).where(
            m.PfMonthlyBatch.id == batch_id, m.PfMonthlyBatch.organization_id == organization_id_for(user)
        )
    )
    if not batch:
        raise HTTPException(404, "PF batch not found")
    if batch.status not in {"CHALLAN_READY", "PORTAL_SUBMISSION_READY"}:
        raise HTTPException(409, "Prepare the challan before downloading activity files")
    ecr = io.StringIO(newline="")
    writer = csv.writer(ecr)
    writer.writerow(["UAN", "EMPLOYEE_NUMBER", "PENSIONABLE_WAGE", "EMPLOYEE_PF", "EMPLOYER_PF"])
    for row in batch.rows or []:
        writer.writerow(
            [
                row.get("uan") or "",
                row["employee_number"],
                f"{row['pensionable_wage']:.2f}",
                f"{row['employee_pf']:.2f}",
                f"{row['employer_pf']:.2f}",
            ]
        )
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as bundle:
        bundle.writestr(f"pf-ecr-{batch.period_year}-{batch.period_month:02d}.csv", ecr.getvalue())
        bundle.writestr(
            f"pf-challan-{batch.period_year}-{batch.period_month:02d}.json",
            json.dumps((batch.totals or {}).get("challan", {}), sort_keys=True),
        )
    return Response(
        content=archive.getvalue(),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="pf-activity-{batch.period_year}-{batch.period_month:02d}.zip"'
        },
    )


@router.post("/pf/monthly-batches/{batch_id}/portal-submission-ready")
def mark_pf_portal_submission_ready(
    batch_id: str,
    data: s.Input | None = None,
    user=Depends(require_permission("payroll.manage")),
    db=Depends(get_db),
):
    """Mark a locally prepared batch ready for a separately controlled portal operator."""
    batch = db.scalar(
        select(m.PfMonthlyBatch).where(
            m.PfMonthlyBatch.id == batch_id, m.PfMonthlyBatch.organization_id == organization_id_for(user)
        )
    )
    if not batch:
        raise HTTPException(404, "PF batch not found")
    if batch.status != "CHALLAN_READY":
        raise HTTPException(409, "Prepare the challan before marking portal submission ready")
    batch.status = "PORTAL_SUBMISSION_READY"
    audit(db, user.id, "statutory.pf.portal_submission_ready", batch.id, local_only=True)
    db.commit()
    return {"id": batch.id, "status": batch.status, **_pf_verification_state()}


@router.put("/pf/portal-credentials")
def save_pf_portal_credentials(
    data: s.PfPortalCredentialInput, user=Depends(require_permission("organization.manage")), db=Depends(get_db)
):
    organization_id = organization_id_for(user)
    credential = db.scalar(
        select(m.PfPortalCredential).where(
            m.PfPortalCredential.organization_id == organization_id, m.PfPortalCredential.portal == data.portal
        )
    )
    if not credential:
        credential = m.PfPortalCredential(organization_id=organization_id, portal=data.portal)
        db.add(credential)
    credential.username = data.username
    credential.encrypted_secret = encrypt({"password": data.password})
    credential.active = True
    audit(
        db, user.id, "statutory.pf.portal_credentials.saved", credential.id, portal=data.portal, username=data.username
    )
    db.commit()
    return {
        "id": credential.id,
        "portal": credential.portal,
        "username": credential.username,
        "active": credential.active,
    }


@router.get("/pf/portal-credentials")
def get_pf_portal_credentials(user=Depends(require_permission("organization.manage")), db=Depends(get_db)):
    rows = db.scalars(
        select(m.PfPortalCredential).where(
            m.PfPortalCredential.organization_id == organization_id_for(user), m.PfPortalCredential.active.is_(True)
        )
    ).all()
    return {
        "items": [
            {
                "id": row.id,
                "portal": row.portal,
                "username": row.username,
                "configured": bool(row.encrypted_secret),
                "active": row.active,
            }
            for row in rows
        ]
    }


@router.get("/pf/employee-profiles")
def employee_pf_profiles(user=Depends(require_permission("payroll.read")), db=Depends(get_db)):
    rows = db.scalars(
        select(m.EmployeeStatutoryProfile).where(
            m.EmployeeStatutoryProfile.organization_id == organization_id_for(user),
            m.EmployeeStatutoryProfile.active.is_(True),
        )
    ).all()
    return {
        "items": [
            {
                "id": row.id,
                "employee_id": row.employee_id,
                "uan": row.uan,
                "pf_number": row.pf_number,
                "esi_number": row.esi_number,
                "pf_eligible": row.pf_eligible,
            }
            for row in rows
        ]
    }


@router.put("/pf/employee-profiles/{employee_id}")
def save_employee_pf_profile(
    employee_id: str,
    data: s.EmployeeStatutoryProfileInput,
    user=Depends(require_permission("payroll.manage")),
    db=Depends(get_db),
):
    organization_id = organization_id_for(user)
    employee = db.scalar(
        select(m.Employee).where(m.Employee.id == employee_id, m.Employee.organization_id == organization_id)
    )
    if not employee:
        raise HTTPException(404, "Employee not found")
    row = db.scalar(
        select(m.EmployeeStatutoryProfile).where(
            m.EmployeeStatutoryProfile.organization_id == organization_id,
            m.EmployeeStatutoryProfile.employee_id == employee_id,
        )
    )
    if not row:
        row = m.EmployeeStatutoryProfile(organization_id=organization_id, employee_id=employee_id)
        db.add(row)
    for key, value in data.model_dump().items():
        setattr(row, key, value)
    audit(
        db,
        user.id,
        "statutory.employee_pf_profile.saved",
        row.id,
        employee_id=employee_id,
        pf_eligible=data.pf_eligible,
    )
    db.commit()
    db.refresh(row)
    return {
        "id": row.id,
        "employee_id": row.employee_id,
        "uan": row.uan,
        "pf_number": row.pf_number,
        "esi_number": row.esi_number,
        "pf_eligible": row.pf_eligible,
    }


@router.get("/configurations")
def configurations(user=Depends(require_permission("documents.read")), db=Depends(get_db)):
    rows = db.scalars(
        select(m.StatutoryConfiguration)
        .where(m.StatutoryConfiguration.organization_id == organization_id_for(user))
        .order_by(m.StatutoryConfiguration.config_type, m.StatutoryConfiguration.name)
    ).all()
    return {
        "items": [
            {
                "id": x.id,
                "config_type": x.config_type,
                "code": x.code,
                "name": x.name,
                "state": x.state,
                "settings": x.settings,
                "active": x.active,
            }
            for x in rows
        ]
    }


@router.get("/holidays")
def holidays(year: int | None = None, user=Depends(require_permission("documents.read")), db=Depends(get_db)):
    query = select(m.StatutoryHoliday).where(m.StatutoryHoliday.organization_id == organization_id_for(user))
    if year is not None:
        query = query.where(
            m.StatutoryHoliday.holiday_date >= f"{year}-01-01", m.StatutoryHoliday.holiday_date < f"{year + 1}-01-01"
        )
    rows = db.scalars(query.order_by(m.StatutoryHoliday.holiday_date, m.StatutoryHoliday.name)).all()
    return {
        "items": [
            {
                "id": row.id,
                "holiday_date": row.holiday_date.isoformat(),
                "name": row.name,
                "state": row.state,
                "active": row.active,
            }
            for row in rows
        ]
    }


@router.get("/calendar")
def statutory_calendar(year: int | None = None, user=Depends(require_permission("reports.read")), db=Depends(get_db)):
    calendar_year = year or datetime.utcnow().year
    holidays = db.scalars(
        select(m.StatutoryHoliday)
        .where(
            m.StatutoryHoliday.organization_id == organization_id_for(user),
            m.StatutoryHoliday.active.is_(True),
            m.StatutoryHoliday.holiday_date >= f"{calendar_year}-01-01",
            m.StatutoryHoliday.holiday_date < f"{calendar_year + 1}-01-01",
        )
        .order_by(m.StatutoryHoliday.holiday_date)
    ).all()
    batches = db.scalars(
        select(m.PfMonthlyBatch)
        .where(
            m.PfMonthlyBatch.organization_id == organization_id_for(user), m.PfMonthlyBatch.period_year == calendar_year
        )
        .order_by(m.PfMonthlyBatch.period_month)
    ).all()
    return {
        "year": calendar_year,
        "holidays": [{"date": x.holiday_date.isoformat(), "name": x.name, "state": x.state} for x in holidays],
        "pf_periods": [
            {"month": x.period_month, "status": x.status, "employee_count": x.employee_count} for x in batches
        ],
    }


@router.get("/payroll-financial-years")
def payroll_financial_years(user=Depends(require_permission("payroll.read")), db=Depends(get_db)):
    batches = db.scalars(
        select(m.PfMonthlyBatch).where(m.PfMonthlyBatch.organization_id == organization_id_for(user))
    ).all()
    years = sorted({batch.period_year for batch in batches}, reverse=True)
    return {
        "items": [{"id": year, "label": f"{year}-{str((year + 1) % 100).zfill(2)}"} for year in years],
        "local_only": True,
    }


@router.get("/payroll-months")
def payroll_months(financial_year: int, user=Depends(require_permission("payroll.read")), db=Depends(get_db)):
    batches = db.scalars(
        select(m.PfMonthlyBatch)
        .where(
            m.PfMonthlyBatch.organization_id == organization_id_for(user),
            m.PfMonthlyBatch.period_year == financial_year,
        )
        .order_by(m.PfMonthlyBatch.period_month)
    ).all()
    return {
        "items": [
            {
                "id": batch.id,
                "month": batch.period_month,
                "label": f"{financial_year}-{batch.period_month:02d}",
                "status": batch.status,
            }
            for batch in batches
        ],
        "local_only": True,
    }


@router.get("/financial-years")
def statutory_financial_years(user=Depends(require_permission("payroll.read")), db=Depends(get_db)):
    org = db.get(m.Organization, organization_id_for(user))
    metadata = (org.org_metadata or {}) if org else {}
    configured = metadata.get("statutory_financial_years", [])
    batches = db.scalars(
        select(m.PfMonthlyBatch).where(m.PfMonthlyBatch.organization_id == organization_id_for(user))
    ).all()
    years = {int(row.get("start_year")) for row in configured if str(row.get("start_year", "")).isdigit()}
    years.update(batch.period_year for batch in batches)
    return {
        "items": [
            {
                "start_year": year,
                "label": f"{year}-{str((year + 1) % 100).zfill(2)}",
                "active": next(
                    (bool(row.get("active", True)) for row in configured if row.get("start_year") == year), True
                ),
            }
            for year in sorted(years, reverse=True)
        ],
        "local_only": True,
    }


@router.put("/financial-years")
def save_statutory_financial_year(
    data: s.StatutoryFinancialYearInput, user=Depends(require_permission("organization.manage")), db=Depends(get_db)
):
    org = db.get(m.Organization, organization_id_for(user))
    if not org:
        raise HTTPException(404, "Organization not found")
    metadata = dict(org.org_metadata or {})
    rows = list(metadata.get("statutory_financial_years", []))
    label = data.label or f"{data.start_year}-{str((data.start_year + 1) % 100).zfill(2)}"
    row = next((item for item in rows if item.get("start_year") == data.start_year), None)
    if row is None:
        row = {"id": str(uuid4()), "start_year": data.start_year}
        rows.append(row)
    row.update({"label": label, "active": data.active})
    org.org_metadata = {**metadata, "statutory_financial_years": rows}
    audit(db, user.id, "statutory.financial_year.saved", row["id"], start_year=data.start_year)
    db.commit()
    return row


@router.get("/location-exclusions")
def statutory_location_exclusions(user=Depends(require_permission("organization.manage")), db=Depends(get_db)):
    org = db.get(m.Organization, organization_id_for(user))
    metadata = (org.org_metadata or {}) if org else {}
    exclusions = metadata.get("statutory_location_exclusions", {})
    locations = db.scalars(
        select(m.StatutoryLocation)
        .where(m.StatutoryLocation.organization_id == organization_id_for(user))
        .order_by(m.StatutoryLocation.name)
    ).all()
    return {
        "items": [
            {
                "location_id": location.id,
                "code": location.code,
                "name": location.name,
                "excluded": bool(exclusions.get(location.id, {}).get("excluded", False)),
                "reason": exclusions.get(location.id, {}).get("reason", ""),
            }
            for location in locations
        ],
        "local_only": True,
    }


@router.put("/location-exclusions")
def save_statutory_location_exclusion(
    data: s.StatutoryLocationExclusionInput, user=Depends(require_permission("organization.manage")), db=Depends(get_db)
):
    organization_id = organization_id_for(user)
    location = db.scalar(
        select(m.StatutoryLocation).where(
            m.StatutoryLocation.id == data.location_id, m.StatutoryLocation.organization_id == organization_id
        )
    )
    if not location:
        raise HTTPException(404, "Statutory location not found")
    org = db.get(m.Organization, organization_id)
    metadata = dict(org.org_metadata or {})
    exclusions = dict(metadata.get("statutory_location_exclusions", {}))
    exclusions[location.id] = {
        "excluded": data.excluded,
        "reason": data.reason,
        "updated_at": datetime.utcnow().isoformat(),
    }
    org.org_metadata = {**metadata, "statutory_location_exclusions": exclusions}
    audit(db, user.id, "statutory.location.exclusion.saved", location.id, excluded=data.excluded)
    db.commit()
    return {"location_id": location.id, "code": location.code, "excluded": data.excluded, "reason": data.reason}


@router.put("/holidays", status_code=200)
def save_holiday(
    data: s.StatutoryHolidayInput, user=Depends(require_permission("organization.manage")), db=Depends(get_db)
):
    organization_id = organization_id_for(user)
    holiday_date = data.holiday_date.astimezone().replace(tzinfo=None)
    row = db.scalar(
        select(m.StatutoryHoliday).where(
            m.StatutoryHoliday.organization_id == organization_id,
            m.StatutoryHoliday.holiday_date == holiday_date,
            m.StatutoryHoliday.state == data.state,
        )
    )
    if not row:
        row = m.StatutoryHoliday(organization_id=organization_id, holiday_date=holiday_date, state=data.state)
        db.add(row)
    row.name = data.name
    row.active = data.active
    audit(db, user.id, "statutory.holiday.saved", row.id, holiday_date=holiday_date.isoformat(), state=data.state)
    db.commit()
    db.refresh(row)
    return {
        "id": row.id,
        "holiday_date": row.holiday_date.isoformat(),
        "name": row.name,
        "state": row.state,
        "active": row.active,
    }


@router.delete("/holidays/{holiday_id}")
def delete_holiday(holiday_id: str, user=Depends(require_permission("organization.manage")), db=Depends(get_db)):
    row = db.scalar(
        select(m.StatutoryHoliday).where(
            m.StatutoryHoliday.id == holiday_id, m.StatutoryHoliday.organization_id == organization_id_for(user)
        )
    )
    if not row:
        raise HTTPException(404, "Holiday not found")
    row.active = False
    audit(db, user.id, "statutory.holiday.archived", row.id)
    db.commit()
    return {"id": row.id, "active": row.active}


@router.put("/configurations", status_code=200)
def save_configuration(
    data: s.StatutoryConfigurationInput, user=Depends(require_permission("organization.manage")), db=Depends(get_db)
):
    organization_id = organization_id_for(user)
    row = db.scalar(
        select(m.StatutoryConfiguration).where(
            m.StatutoryConfiguration.organization_id == organization_id,
            m.StatutoryConfiguration.config_type == data.config_type,
            m.StatutoryConfiguration.code == data.code,
        )
    )
    if not row:
        row = m.StatutoryConfiguration(organization_id=organization_id, config_type=data.config_type, code=data.code)
        db.add(row)
    row.name = data.name
    row.state = data.state
    row.settings = data.settings
    row.active = data.active
    audit(db, user.id, "statutory.configuration.saved", row.id, config_type=row.config_type, code=row.code)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "config_type": row.config_type, "code": row.code, "active": row.active}


@router.delete("/configurations/{configuration_id}")
def delete_configuration(
    configuration_id: str, user=Depends(require_permission("organization.manage")), db=Depends(get_db)
):
    row = db.scalar(
        select(m.StatutoryConfiguration).where(
            m.StatutoryConfiguration.id == configuration_id,
            m.StatutoryConfiguration.organization_id == organization_id_for(user),
        )
    )
    if not row:
        raise HTTPException(404, "Statutory configuration not found")
    row.active = False
    audit(db, user.id, "statutory.configuration.archived", row.id, config_type=row.config_type, code=row.code)
    db.commit()
    return {"id": row.id, "active": row.active, "local_only": True}


@router.post("/configurations/bulk-archive")
def bulk_archive_configurations(
    data: dict, user=Depends(require_permission("organization.manage")), db=Depends(get_db)
):
    ids = data.get("ids")
    if not isinstance(ids, list) or not ids:
        raise HTTPException(422, "ids must be a non-empty list")
    rows = db.scalars(
        select(m.StatutoryConfiguration).where(
            m.StatutoryConfiguration.organization_id == organization_id_for(user),
            m.StatutoryConfiguration.id.in_(set(str(item) for item in ids)),
        )
    ).all()
    for row in rows:
        row.active = False
        audit(db, user.id, "statutory.configuration.archived", row.id, bulk=True)
    db.commit()
    return {"archived_ids": [row.id for row in rows], "count": len(rows), "local_only": True}


@router.get("/configuration-mappings")
def configuration_mappings(user=Depends(require_permission("documents.read")), db=Depends(get_db)):
    rows = db.scalars(
        select(m.StatutoryConfiguration)
        .where(
            m.StatutoryConfiguration.organization_id == organization_id_for(user),
            m.StatutoryConfiguration.config_type == "HIERARCHY",
            m.StatutoryConfiguration.active.is_(True),
        )
        .order_by(m.StatutoryConfiguration.name)
    ).all()
    return {
        "items": [
            {
                "id": row.id,
                "code": row.code,
                "name": row.name,
                "state": row.state,
                "mappings": (row.settings or {}).get("mappings", []),
            }
            for row in rows
        ],
        "local_only": True,
    }


@router.put("/configuration-mappings")
def save_configuration_mapping(data: dict, user=Depends(require_permission("organization.manage")), db=Depends(get_db)):
    configuration_id = str(data.get("configuration_id") or "")
    row = db.scalar(
        select(m.StatutoryConfiguration).where(
            m.StatutoryConfiguration.id == configuration_id,
            m.StatutoryConfiguration.organization_id == organization_id_for(user),
            m.StatutoryConfiguration.config_type == "HIERARCHY",
        )
    )
    if not row:
        raise HTTPException(404, "Hierarchy configuration not found")
    mappings = data.get("mappings")
    if not isinstance(mappings, list):
        raise HTTPException(422, "mappings must be a list")
    row.settings = {**(row.settings or {}), "mappings": mappings}
    audit(db, user.id, "statutory.configuration.mapping.saved", row.id, count=len(mappings))
    db.commit()
    return {"id": row.id, "mappings": mappings, "local_only": True}


@router.get("/register-configurations")
def register_configurations(user=Depends(require_permission("documents.read")), db=Depends(get_db)):
    rows = db.scalars(
        select(m.StatutoryConfiguration)
        .where(
            m.StatutoryConfiguration.organization_id == organization_id_for(user),
            m.StatutoryConfiguration.config_type.in_(["REGISTER", "REPORT"]),
            m.StatutoryConfiguration.active.is_(True),
        )
        .order_by(m.StatutoryConfiguration.name)
    ).all()
    return {
        "items": [
            {
                "id": row.id,
                "config_type": row.config_type,
                "code": row.code,
                "name": row.name,
                "state": row.state,
                "settings": row.settings or {},
            }
            for row in rows
        ],
        "local_only": True,
    }


@router.put("/register-configurations")
def save_register_configuration(
    data: dict, user=Depends(require_permission("organization.manage")), db=Depends(get_db)
):
    code = str(data.get("code") or "").strip()
    name = str(data.get("name") or "").strip()
    config_type = str(data.get("config_type") or "REGISTER").upper()
    if config_type not in {"REGISTER", "REPORT"} or not code or not name:
        raise HTTPException(422, "config_type, code, and name are required")
    organization_id = organization_id_for(user)
    row = db.scalar(
        select(m.StatutoryConfiguration).where(
            m.StatutoryConfiguration.organization_id == organization_id,
            m.StatutoryConfiguration.config_type == config_type,
            m.StatutoryConfiguration.code == code,
        )
    )
    if row is None:
        row = m.StatutoryConfiguration(organization_id=organization_id, config_type=config_type, code=code)
        db.add(row)
    row.name = name
    row.state = str(data.get("state") or "ALL")
    row.settings = data.get("settings") if isinstance(data.get("settings"), dict) else {}
    row.active = True
    audit(db, user.id, "statutory.register_configuration.saved", row.id, config_type=config_type)
    db.commit()
    db.refresh(row)
    return {
        "id": row.id,
        "config_type": row.config_type,
        "code": row.code,
        "name": row.name,
        "settings": row.settings,
        "local_only": True,
    }


@router.post("/register-configurations/copy")
def copy_register_configuration(
    data: dict, user=Depends(require_permission("organization.manage")), db=Depends(get_db)
):
    organization_id = organization_id_for(user)
    source_id = str(data.get("source_id") or "")
    target_id = str(data.get("target_id") or "")
    if not source_id or not target_id or source_id == target_id:
        raise HTTPException(422, "Distinct source_id and target_id are required")
    source = db.scalar(
        select(m.StatutoryConfiguration).where(
            m.StatutoryConfiguration.id == source_id,
            m.StatutoryConfiguration.organization_id == organization_id,
            m.StatutoryConfiguration.config_type == "REGISTER",
        )
    )
    target = db.scalar(
        select(m.StatutoryConfiguration).where(
            m.StatutoryConfiguration.id == target_id,
            m.StatutoryConfiguration.organization_id == organization_id,
            m.StatutoryConfiguration.config_type == "REGISTER",
        )
    )
    if not source or not target:
        raise HTTPException(404, "Register configuration not found")
    target.settings = copy.deepcopy(source.settings or {})
    audit(db, user.id, "statutory.register_configuration.copied", target.id, source_id=source.id)
    db.commit()
    return {"id": target.id, "copied_from": source.id, "settings": target.settings, "local_only": True}


@router.post("/register-configurations/{configuration_id}/preview")
def preview_register_configuration(
    configuration_id: str,
    data: dict | None = None,
    user=Depends(require_permission("reports.read")),
    db=Depends(get_db),
):
    row = db.scalar(
        select(m.StatutoryConfiguration).where(
            m.StatutoryConfiguration.id == configuration_id,
            m.StatutoryConfiguration.organization_id == organization_id_for(user),
            m.StatutoryConfiguration.config_type.in_(["REGISTER", "REPORT"]),
            m.StatutoryConfiguration.active.is_(True),
        )
    )
    if not row:
        raise HTTPException(404, "Register configuration not found")
    return {
        "configuration": {"id": row.id, "code": row.code, "name": row.name, "config_type": row.config_type},
        "columns": (row.settings or {}).get("columns", []),
        "filters": (data or {}).get("filters", {}),
        "preview": (row.settings or {}).get("preview_rows", []),
        "local_only": True,
    }


@router.get("/register-configurations/{configuration_id}/subheaders")
def report_subheaders(configuration_id: str, user=Depends(require_permission("reports.read")), db=Depends(get_db)):
    row = db.scalar(
        select(m.StatutoryConfiguration).where(
            m.StatutoryConfiguration.id == configuration_id,
            m.StatutoryConfiguration.organization_id == organization_id_for(user),
            m.StatutoryConfiguration.config_type == "REPORT",
            m.StatutoryConfiguration.active.is_(True),
        )
    )
    if not row:
        raise HTTPException(404, "Report configuration not found")
    return {"configuration_id": row.id, "items": (row.settings or {}).get("subheaders", []), "local_only": True}


@router.put("/register-configurations/{configuration_id}/subheaders")
def save_report_subheaders(
    configuration_id: str, data: dict, user=Depends(require_permission("organization.manage")), db=Depends(get_db)
):
    row = db.scalar(
        select(m.StatutoryConfiguration).where(
            m.StatutoryConfiguration.id == configuration_id,
            m.StatutoryConfiguration.organization_id == organization_id_for(user),
            m.StatutoryConfiguration.config_type == "REPORT",
        )
    )
    if not row:
        raise HTTPException(404, "Report configuration not found")
    items = data.get("items")
    if not isinstance(items, list):
        raise HTTPException(422, "items must be a list")
    row.settings = {**(row.settings or {}), "subheaders": items}
    audit(db, user.id, "statutory.report_subheaders.saved", row.id, count=len(items))
    db.commit()
    return {"configuration_id": row.id, "items": items, "local_only": True}


@router.delete("/register-configurations/{configuration_id}/subheaders/{subheader_id}")
def delete_report_subheader(
    configuration_id: str,
    subheader_id: str,
    user=Depends(require_permission("organization.manage")),
    db=Depends(get_db),
):
    row = db.scalar(
        select(m.StatutoryConfiguration).where(
            m.StatutoryConfiguration.id == configuration_id,
            m.StatutoryConfiguration.organization_id == organization_id_for(user),
            m.StatutoryConfiguration.config_type == "REPORT",
        )
    )
    if not row:
        raise HTTPException(404, "Report configuration not found")
    items = list((row.settings or {}).get("subheaders", []))
    remaining = [item for item in items if str(item.get("id")) != subheader_id]
    if len(remaining) == len(items):
        raise HTTPException(404, "Report subheader not found")
    row.settings = {**(row.settings or {}), "subheaders": remaining}
    audit(db, user.id, "statutory.report_subheader.deleted", row.id, subheader_id=subheader_id)
    db.commit()
    return {"id": subheader_id, "deleted": True, "local_only": True}


@router.get("/company-law-details")
def company_law_details(
    location_id: str | None = None, user=Depends(require_permission("organization.manage")), db=Depends(get_db)
):
    rows = db.scalars(
        select(m.StatutoryConfiguration)
        .where(
            m.StatutoryConfiguration.organization_id == organization_id_for(user),
            m.StatutoryConfiguration.config_type == "LOCATION",
            m.StatutoryConfiguration.active.is_(True),
        )
        .order_by(m.StatutoryConfiguration.name)
    ).all()
    items = []
    for row in rows:
        settings = row.settings or {}
        if location_id and str(settings.get("location_id") or "") != location_id:
            continue
        items.append(
            {
                "id": row.id,
                "location_id": settings.get("location_id"),
                "location_code": row.code,
                "location_name": row.name,
                "state": row.state,
                "laws": settings.get("laws", []),
                "financial_year": settings.get("financial_year"),
            }
        )
    return {"items": items, "local_only": True}


@router.put("/company-law-details")
def save_company_law_details(data: dict, user=Depends(require_permission("organization.manage")), db=Depends(get_db)):
    location_id = str(data.get("location_id") or "")
    code = str(data.get("location_code") or location_id or "LOCATION").strip()
    name = str(data.get("location_name") or code).strip()
    laws = data.get("laws")
    if not location_id or not isinstance(laws, list):
        raise HTTPException(422, "location_id and laws list are required")
    organization_id = organization_id_for(user)
    row = db.scalar(
        select(m.StatutoryConfiguration).where(
            m.StatutoryConfiguration.organization_id == organization_id,
            m.StatutoryConfiguration.config_type == "LOCATION",
            m.StatutoryConfiguration.code == code,
        )
    )
    if row is None:
        row = m.StatutoryConfiguration(organization_id=organization_id, config_type="LOCATION", code=code)
        db.add(row)
    row.name = name
    row.state = str(data.get("state") or "ALL")
    row.settings = {
        "location_id": location_id,
        "laws": laws,
        "financial_year": data.get("financial_year"),
        "hr_user_id": data.get("hr_user_id"),
    }
    row.active = True
    audit(db, user.id, "statutory.company_law_details.saved", row.id, location_id=location_id, laws=len(laws))
    db.commit()
    db.refresh(row)
    return {"id": row.id, "location_id": location_id, "location_code": row.code, "laws": laws, "local_only": True}


@router.get("/statutory-central")
def statutory_central_details(
    location_id: str | None = None,
    financial_year: int | None = None,
    user=Depends(require_permission("organization.manage")),
    db=Depends(get_db),
):
    result = company_law_details(location_id=location_id, user=user, db=db)
    if financial_year is not None:
        result["items"] = [
            item
            for item in result["items"]
            if item.get("financial_year") in (None, financial_year, str(financial_year))
        ]
    return result


@router.get("/upload-templates")
def upload_template_documents(user=Depends(require_permission("documents.read")), db=Depends(get_db)):
    rows = db.scalars(
        select(m.StatutoryConfiguration)
        .where(
            m.StatutoryConfiguration.organization_id == organization_id_for(user),
            m.StatutoryConfiguration.config_type == "UPLOAD_TEMPLATE",
        )
        .order_by(m.StatutoryConfiguration.name)
    ).all()
    return {
        "items": [
            {
                "id": row.id,
                "code": row.code,
                "name": row.name,
                "state": row.state,
                "file_name": (row.settings or {}).get("file_name", ""),
                "content_type": (row.settings or {}).get("content_type", "application/octet-stream"),
                "size": len((row.settings or {}).get("content_base64", "")),
                "active": row.active,
            }
            for row in rows
        ],
        "local_only": True,
    }


@router.get("/upload-templates/{template_id}")
def upload_template_document(template_id: str, user=Depends(require_permission("documents.read")), db=Depends(get_db)):
    row = db.scalar(
        select(m.StatutoryConfiguration).where(
            m.StatutoryConfiguration.id == template_id,
            m.StatutoryConfiguration.organization_id == organization_id_for(user),
            m.StatutoryConfiguration.config_type == "UPLOAD_TEMPLATE",
        )
    )
    if not row:
        raise HTTPException(404, "Upload template not found")
    return {
        "id": row.id,
        "code": row.code,
        "name": row.name,
        "state": row.state,
        "settings": row.settings or {},
        "local_only": True,
    }


@router.put("/upload-templates")
def save_upload_template_document(data: dict, user=Depends(require_permission("documents.manage")), db=Depends(get_db)):
    code = str(data.get("code") or "").strip()
    name = str(data.get("name") or "").strip()
    content = str(data.get("content_base64") or "").strip()
    if not code or not name or not content:
        raise HTTPException(422, "code, name, and content_base64 are required")
    try:
        decoded_content = base64.b64decode(content, validate=True)
    except (ValueError, binascii.Error):
        raise HTTPException(422, "content_base64 is invalid") from None
    if len(decoded_content) > settings().max_upload_mb * 1024 * 1024:
        raise HTTPException(413, "Upload template exceeds the configured upload limit")
    if scan_error := scan_upload(decoded_content, str(data.get("file_name") or f"{code}.csv")):
        raise HTTPException(422, f"Upload template rejected by the security scanner: {scan_error}")
    organization_id = organization_id_for(user)
    row = db.scalar(
        select(m.StatutoryConfiguration).where(
            m.StatutoryConfiguration.organization_id == organization_id,
            m.StatutoryConfiguration.config_type == "UPLOAD_TEMPLATE",
            m.StatutoryConfiguration.code == code,
        )
    )
    if row is None:
        row = m.StatutoryConfiguration(organization_id=organization_id, config_type="UPLOAD_TEMPLATE", code=code)
        db.add(row)
    row.name = name
    row.state = str(data.get("state") or "ALL")
    row.active = True
    row.settings = {
        "file_name": str(data.get("file_name") or f"{code}.csv"),
        "content_type": str(data.get("content_type") or "text/csv"),
        "content_base64": content,
        "description": str(data.get("description") or ""),
    }
    audit(db, user.id, "statutory.upload_template.saved", row.id, code=code)
    db.commit()
    db.refresh(row)
    return {
        "id": row.id,
        "code": row.code,
        "name": row.name,
        "file_name": row.settings["file_name"],
        "local_only": True,
    }


@router.delete("/upload-templates/{template_id}")
def delete_upload_template_document(
    template_id: str, user=Depends(require_permission("documents.manage")), db=Depends(get_db)
):
    row = db.scalar(
        select(m.StatutoryConfiguration).where(
            m.StatutoryConfiguration.id == template_id,
            m.StatutoryConfiguration.organization_id == organization_id_for(user),
            m.StatutoryConfiguration.config_type == "UPLOAD_TEMPLATE",
        )
    )
    if not row:
        raise HTTPException(404, "Upload template not found")
    row.active = False
    audit(db, user.id, "statutory.upload_template.archived", row.id)
    db.commit()
    return {"id": row.id, "active": False, "local_only": True}


@router.get("/dashboard")
def dashboard(user=Depends(require_permission("reports.read")), db=Depends(get_db)):
    organization_id = organization_id_for(user)
    rows = db.scalars(
        select(m.StatutoryConfiguration).where(m.StatutoryConfiguration.organization_id == organization_id)
    ).all()
    docs = db.scalars(select(m.EmployeeDocument).where(m.EmployeeDocument.organization_id == organization_id)).all()
    holidays = db.scalars(
        select(m.StatutoryHoliday).where(
            m.StatutoryHoliday.organization_id == organization_id, m.StatutoryHoliday.active.is_(True)
        )
    ).all()
    pf_batches = db.scalars(select(m.PfMonthlyBatch).where(m.PfMonthlyBatch.organization_id == organization_id)).all()
    return {
        "configured": len([row for row in rows if row.active]),
        "by_type": {
            kind: sum(row.active and row.config_type == kind for row in rows)
            for kind in {row.config_type for row in rows}
        },
        "employee_documents": len(docs),
        "pending_documents": sum(row.status == "PENDING" for row in docs),
        "active_holidays": len(holidays),
        "pf_batches": len(pf_batches),
        "pf_batch_status": {
            status: sum(batch.status == status for batch in pf_batches)
            for status in {batch.status for batch in pf_batches}
        },
        "pf_challans_ready": sum(batch.status == "CHALLAN_READY" for batch in pf_batches),
    }


@router.get("/published-items")
def published_items(
    from_date: datetime | None = None,
    to_date: datetime | None = None,
    user=Depends(require_permission("reports.read")),
    db=Depends(get_db),
):
    """Return the local compliance items currently published for HR review."""
    organization_id = organization_id_for(user)
    start = from_date or datetime.now(timezone.utc)
    end = to_date or (start + timedelta(days=365))
    holidays = db.scalars(
        select(m.StatutoryHoliday)
        .where(
            m.StatutoryHoliday.organization_id == organization_id,
            m.StatutoryHoliday.active.is_(True),
            m.StatutoryHoliday.holiday_date >= start,
            m.StatutoryHoliday.holiday_date <= end,
        )
        .order_by(m.StatutoryHoliday.holiday_date)
    ).all()
    batches = db.scalars(
        select(m.PfMonthlyBatch)
        .where(m.PfMonthlyBatch.organization_id == organization_id)
        .order_by(m.PfMonthlyBatch.period_year.desc(), m.PfMonthlyBatch.period_month.desc())
    ).all()
    documents = db.scalars(
        select(m.EmployeeDocument)
        .where(m.EmployeeDocument.organization_id == organization_id, m.EmployeeDocument.status == "PENDING")
        .order_by(m.EmployeeDocument.created_at.desc())
    ).all()
    items = [
        {
            "type": "HOLIDAY",
            "id": row.id,
            "title": row.name,
            "date": row.holiday_date.isoformat(),
            "state": row.state,
            "status": "PUBLISHED",
        }
        for row in holidays
    ]
    items.extend(
        {
            "type": "PF_BATCH",
            "id": row.id,
            "title": f"PF {row.period_year}-{row.period_month:02d}",
            "date": None,
            "status": row.status,
            "errors": row.errors or [],
        }
        for row in batches
    )
    items.extend(
        {
            "type": "DOCUMENT_REVIEW",
            "id": row.id,
            "title": row.document_type,
            "date": row.expires_at.isoformat() if row.expires_at else None,
            "status": row.status,
            "employee_id": row.employee_id,
        }
        for row in documents
    )
    return {"from_date": start.isoformat(), "to_date": end.isoformat(), "items": items}


@router.get("/todo")
def statutory_todo(user=Depends(require_permission("documents.read")), db=Depends(get_db)):
    organization_id = organization_id_for(user)
    documents = db.scalars(
        select(m.EmployeeDocument)
        .where(
            m.EmployeeDocument.organization_id == organization_id,
            m.EmployeeDocument.status.notin_(["VERIFIED", "REJECTED"]),
        )
        .order_by(m.EmployeeDocument.created_at)
    ).all()
    batches = db.scalars(
        select(m.PfMonthlyBatch)
        .where(
            m.PfMonthlyBatch.organization_id == organization_id,
            m.PfMonthlyBatch.status.in_(
                [
                    "VALIDATION_FAILED",
                    "UPLOADED",
                    "WORKING_GENERATED",
                    "CHALLAN_READY",
                    "PORTAL_SUBMISSION_READY",
                ]
            ),
        )
        .order_by(m.PfMonthlyBatch.period_year, m.PfMonthlyBatch.period_month)
    ).all()
    items = [
        {
            "id": row.id,
            "type": "DOCUMENT",
            "title": row.document_type,
            "employee_id": row.employee_id,
            "status": row.status,
        }
        for row in documents
    ]
    items.extend(
        {
            "id": row.id,
            "type": "PF_BATCH",
            "title": f"PF {row.period_year}-{row.period_month:02d}",
            "status": row.status,
            "errors": row.errors or [],
            **_pf_verification_state(),
        }
        for row in batches
    )
    return {"items": items, "count": len(items), "local_only": True}


@router.post("/todo/run")
def run_statutory_todo(
    data: dict | None = None, user=Depends(require_permission("documents.manage")), db=Depends(get_db)
):
    organization_id = organization_id_for(user)
    requested = set((data or {}).get("ids") or [])
    documents = db.scalars(
        select(m.EmployeeDocument).where(
            m.EmployeeDocument.organization_id == organization_id,
            m.EmployeeDocument.status.notin_(["VERIFIED", "REJECTED"]),
        )
    ).all()
    processed = [row.id for row in documents if not requested or row.id in requested]
    audit(db, user.id, "statutory.todo.run", organization_id, processed=len(processed))
    db.commit()
    return {
        "processed_ids": processed,
        "count": len(processed),
        "message": "Items remain pending until an explicit document verification or PF transition is completed.",
        "local_only": True,
    }


@router.post("/compliance-dashboard")
def compliance_dashboard_compat(
    data: list[dict] | None = None,
    user=Depends(require_permission("reports.read")),
    db=Depends(get_db),
):
    """Return the local equivalent of the legacy filtered compliance dashboard.

    The legacy endpoint accepted a company/vendor/location filter object.  The
    local application has one authenticated organization context, so those
    cross-company identifiers are intentionally ignored rather than allowing a
    request to escape the current organization.
    """
    dashboard_data = dashboard(user=user, db=db)
    return [{"status": 1, "message": "Compliance dashboard fetched successfully.", "data": dashboard_data}]


@router.post("/registers")
def statutory_registers_compat(
    data: list[dict] | None = None,
    user=Depends(require_permission("reports.read")),
    db=Depends(get_db),
):
    """Return local statutory register rows for legacy register consumers."""
    organization_id = organization_id_for(user)
    batches = db.scalars(
        select(m.PfMonthlyBatch)
        .where(m.PfMonthlyBatch.organization_id == organization_id)
        .order_by(m.PfMonthlyBatch.period_year.desc(), m.PfMonthlyBatch.period_month.desc())
    ).all()
    documents = db.scalars(
        select(m.EmployeeDocument)
        .where(m.EmployeeDocument.organization_id == organization_id)
        .order_by(m.EmployeeDocument.created_at.desc())
    ).all()
    rows = [
        {
            "register_type": "PF",
            "id": row.id,
            "period": f"{row.period_year}-{row.period_month:02d}",
            "status": row.status,
            "employee_count": len(row.rows or []),
            "totals": row.totals or {},
        }
        for row in batches
    ]
    rows.extend(
        {
            "register_type": "DOCUMENT",
            "id": row.id,
            "document_type": row.document_type,
            "employee_id": row.employee_id,
            "status": row.status,
            "created_at": row.created_at.isoformat(),
        }
        for row in documents
    )
    return [{"status": 1, "message": "", "data": rows}]


@router.post("/status-calendar")
def statutory_status_calendar_compat(
    data: list[dict] | None = None,
    user=Depends(require_permission("reports.read")),
    db=Depends(get_db),
):
    """Legacy POST alias for the local statutory calendar."""
    year = None
    if data and isinstance(data[0], dict):
        candidate = data[0].get("year") or data[0].get("Year")
        if candidate:
            try:
                year = int(candidate)
            except (TypeError, ValueError):
                year = None
    return [{"status": 1, "message": "", "data": statutory_calendar(year=year, user=user, db=db)}]


@router.post("/validate-login")
def validate_statutory_login_compat(
    data: list[dict] | None = None,
    user=Depends(require_permission("reports.read")),
    db=Depends(get_db),
):
    """Validate statutory access against local configuration only."""
    organization_id = organization_id_for(user)
    configured = (
        db.scalar(
            select(m.StatutoryConfiguration.id).where(
                m.StatutoryConfiguration.organization_id == organization_id, m.StatutoryConfiguration.active.is_(True)
            )
        )
        is not None
    )
    return [{"organization_id": organization_id, "statutory_configured": configured, "local_only": True}]


def _one_time_rows(db, user):
    org = db.get(m.Organization, organization_id_for(user))
    metadata = dict(org.org_metadata or {}) if org else {}
    return org, metadata, copy.deepcopy(metadata.get("statutory_one_time") or [])


def _statutory_amount(data):
    try:
        return nonnegative_amount(data.get("amount", 0), "amount")
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None


@router.get("/one-time/projections")
def one_time_projections(user=Depends(require_permission("payroll.read")), db=Depends(get_db)):
    _, _, rows = _one_time_rows(db, user)
    return {"items": rows, "local_only": True}


@router.get("/one-time/projections/{projection_id}")
def one_time_projection_details(
    projection_id: str, user=Depends(require_permission("payroll.read")), db=Depends(get_db)
):
    _, _, rows = _one_time_rows(db, user)
    row = next((item for item in rows if item.get("id") == projection_id), None)
    if not row:
        raise HTTPException(404, "One-time projection not found")
    return row


@router.post("/one-time/projections", status_code=201)
def create_one_time_projection(data: dict, user=Depends(require_permission("payroll.manage")), db=Depends(get_db)):
    org, metadata, rows = _one_time_rows(db, user)
    name = str(data.get("name") or data.get("description") or "").strip()
    if not org or not name:
        raise HTTPException(422, "name or description is required")
    row = {
        "id": str(uuid4()),
        "name": name,
        "description": str(data.get("description") or name),
        "state": "DRAFT",
        "amount": _statutory_amount(data),
        "fees": [],
        "documents": [],
        "assignees": [],
        "invoice": None,
    }
    rows.append(row)
    org.org_metadata = {**metadata, "statutory_one_time": rows}
    audit(db, user.id, "statutory.one_time.created", row["id"], name=name)
    db.commit()
    return row


@router.put("/one-time/projections/{projection_id}/approval")
def approve_one_time_projection(
    projection_id: str, data: dict, user=Depends(require_permission("payroll.manage")), db=Depends(get_db)
):
    org, metadata, rows = _one_time_rows(db, user)
    row = next((item for item in rows if item.get("id") == projection_id), None)
    if not org or not row:
        raise HTTPException(404, "One-time projection not found")
    decision = str(data.get("decision") or "").upper()
    if decision not in {"APPROVED", "REJECTED"}:
        raise HTTPException(422, "decision must be APPROVED or REJECTED")
    if row.get("state") != "DRAFT":
        raise HTTPException(409, "Only draft projections can be decided")
    if decision == "REJECTED" and not str(data.get("note") or "").strip():
        raise HTTPException(422, "A rejection reason is required")
    row["state"] = decision
    row["approval_note"] = str(data.get("note") or "")
    row["approved_by"] = user.id
    org.org_metadata = {**metadata, "statutory_one_time": rows}
    audit(db, user.id, "statutory.one_time.approval", projection_id, decision=decision)
    db.commit()
    return row


@router.post("/one-time/projections/{projection_id}/fees")
def add_one_time_fee(
    projection_id: str, data: dict, user=Depends(require_permission("payroll.manage")), db=Depends(get_db)
):
    org, metadata, rows = _one_time_rows(db, user)
    row = next((item for item in rows if item.get("id") == projection_id), None)
    if not org or not row:
        raise HTTPException(404, "One-time projection not found")
    fee = {
        "id": str(uuid4()),
        "fee_type": str(data.get("fee_type") or "GOVERNMENT"),
        "amount": _statutory_amount(data),
        "reference": str(data.get("reference") or ""),
    }
    row.setdefault("fees", []).append(fee)
    org.org_metadata = {**metadata, "statutory_one_time": rows}
    audit(db, user.id, "statutory.one_time.fee_added", projection_id, fee_type=fee["fee_type"])
    db.commit()
    return fee


@router.put("/one-time/projections/{projection_id}/invoice")
def reconcile_one_time_invoice(
    projection_id: str, data: dict, user=Depends(require_permission("payroll.manage")), db=Depends(get_db)
):
    org, metadata, rows = _one_time_rows(db, user)
    row = next((item for item in rows if item.get("id") == projection_id), None)
    if not org or not row:
        raise HTTPException(404, "One-time projection not found")
    reconciliation = str(data.get("reconciliation") or "PENDING").upper()
    if reconciliation not in {"PENDING", "RECONCILED", "DISPUTED"}:
        raise HTTPException(422, "reconciliation must be PENDING, RECONCILED, or DISPUTED")
    number = str(data.get("number") or "").strip()
    if reconciliation == "RECONCILED" and not number:
        raise HTTPException(422, "An invoice number is required for reconciliation")
    row["invoice"] = {
        "number": number,
        "date": data.get("date"),
        "amount": _statutory_amount(data),
        "reconciliation": reconciliation,
        "remarks": str(data.get("remarks") or ""),
    }
    org.org_metadata = {**metadata, "statutory_one_time": rows}
    audit(
        db,
        user.id,
        "statutory.one_time.invoice_reconciled",
        projection_id,
        reconciliation=row["invoice"]["reconciliation"],
    )
    db.commit()
    return row["invoice"]


@router.get("/documents")
def statutory_documents(user=Depends(require_permission("documents.read")), db=Depends(get_db)):
    rows = db.scalars(
        select(m.EmployeeDocument)
        .where(m.EmployeeDocument.organization_id == organization_id_for(user))
        .order_by(m.EmployeeDocument.created_at.desc())
    ).all()
    return {
        "items": [
            {
                "id": row.id,
                "employee_id": row.employee_id,
                "document_type": row.document_type,
                "status": row.status,
                "file_name": (row.metadata_json or {}).get("original_file_name"),
                "created_at": row.created_at.isoformat(),
                "expires_at": row.expires_at.isoformat() if row.expires_at else None,
            }
            for row in rows
        ]
    }


@router.post("/documents/list-files")
def list_local_document_files(
    data: dict | None = None, user=Depends(require_permission("documents.read")), db=Depends(get_db)
):
    """List organization-owned document files by logical subdirectory.

    This replaces the legacy directory listing without exposing arbitrary local
    paths. Upload callers may store ``sub_directory`` in document metadata.
    """
    sub_directory = str((data or {}).get("sub_directory") or "").strip().strip("/")
    rows = db.scalars(
        select(m.EmployeeDocument)
        .where(m.EmployeeDocument.organization_id == organization_id_for(user))
        .order_by(m.EmployeeDocument.created_at.desc())
    ).all()
    items = []
    for row in rows:
        metadata = row.metadata_json or {}
        logical_directory = str(metadata.get("sub_directory") or "").strip().strip("/")
        if sub_directory and logical_directory != sub_directory:
            continue
        items.append(
            {
                "id": row.id,
                "file_name": metadata.get("original_file_name") or row.storage_key,
                "sub_directory": logical_directory,
                "document_type": row.document_type,
                "status": row.status,
                "download_path": f"/api/statutory/documents/{row.id}/download",
            }
        )
    return {"items": items, "sub_directory": sub_directory, "local_only": True}


@router.post("/documents", status_code=201)
def upload_statutory_document(data: dict, user=Depends(require_permission("documents.manage")), db=Depends(get_db)):
    organization_id = organization_id_for(user)
    employee_id = data.get("employee_id")
    document_type = str(data.get("document_type") or "STATUTORY")[:50]
    file_name = str(data.get("file_name") or "statutory-document.bin")
    encoded = data.get("content_base64")
    if not employee_id or not encoded:
        raise HTTPException(422, "employee_id and content_base64 are required")
    employee = db.scalar(
        select(m.Employee).where(m.Employee.id == employee_id, m.Employee.organization_id == organization_id)
    )
    if not employee:
        raise HTTPException(404, "Employee not found")
    sub_directory = str(data.get("sub_directory") or "").strip().strip("/")
    if ".." in sub_directory or "\\" in sub_directory:
        raise HTTPException(422, "sub_directory must be a logical directory")
    try:
        content = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error):
        raise HTTPException(422, "content_base64 is invalid") from None
    if len(content) > settings().max_upload_mb * 1024 * 1024:
        raise HTTPException(413, "Document exceeds the configured upload limit")
    if scan_error := scan_upload(content, file_name):
        raise HTTPException(422, f"Document rejected by the security scanner: {scan_error}")
    safe_file_name = file_name.replace("/", "_").replace("\\", "_")
    key = f"statutory-{organization_id}-{employee_id}-{uuid4()}-{safe_file_name}"
    storage.put(key, content)
    row = m.EmployeeDocument(
        employee_id=employee_id,
        organization_id=organization_id,
        document_type=document_type,
        storage_key=key,
        metadata_json={"original_file_name": file_name, "source": "STATUTORY", "sub_directory": sub_directory},
    )
    db.add(row)
    db.flush()
    storage_manifest.register(
        db,
        key,
        content,
        user_id=user.id,
        organization_id=organization_id,
        owner_type="ORGANIZATION",
        owner_id=organization_id,
        source_type="EMPLOYEE_DOCUMENT",
        source_id=row.id,
        document_category=document_type,
        retention_category="employee_documents",
    )
    audit(db, user.id, "statutory.document.uploaded", row.id, employee_id=employee_id, document_type=document_type)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "status": row.status, "file_name": file_name}


@router.get("/documents/{document_id}")
def statutory_document_details(
    document_id: str, user=Depends(require_permission("documents.read")), db=Depends(get_db)
):
    row = db.scalar(
        select(m.EmployeeDocument).where(
            m.EmployeeDocument.id == document_id, m.EmployeeDocument.organization_id == organization_id_for(user)
        )
    )
    if not row:
        raise HTTPException(404, "Statutory document not found")
    return {
        "id": row.id,
        "employee_id": row.employee_id,
        "document_type": row.document_type,
        "status": row.status,
        "file_name": (row.metadata_json or {}).get("original_file_name"),
        "created_at": row.created_at.isoformat(),
        "expires_at": row.expires_at.isoformat() if row.expires_at else None,
    }


@router.get("/documents/{document_id}/download")
def download_statutory_document(
    document_id: str, user=Depends(require_permission("documents.read")), db=Depends(get_db)
):
    row = db.scalar(
        select(m.EmployeeDocument).where(
            m.EmployeeDocument.id == document_id, m.EmployeeDocument.organization_id == organization_id_for(user)
        )
    )
    if not row:
        raise HTTPException(404, "Statutory document not found")
    try:
        content = storage.get(row.storage_key)
    except (FileNotFoundError, ValueError):
        raise HTTPException(404, "Document content not found") from None
    file_name = (row.metadata_json or {}).get("original_file_name", row.storage_key)
    return Response(
        content=content,
        media_type="application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{file_name}"'},
    )


@router.post("/documents/download-zip")
def download_statutory_documents_zip(
    data: dict | None = None, user=Depends(require_permission("documents.read")), db=Depends(get_db)
):
    organization_id = organization_id_for(user)
    requested = set((data or {}).get("document_ids") or [])
    rows = db.scalars(
        select(m.EmployeeDocument)
        .where(m.EmployeeDocument.organization_id == organization_id)
        .order_by(m.EmployeeDocument.created_at)
    ).all()
    if requested:
        rows = [row for row in rows if row.id in requested]
    if not rows:
        raise HTTPException(404, "No statutory documents found")
    archive = io.BytesIO()
    included = 0
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as bundle:
        for row in rows:
            try:
                content = storage.get(row.storage_key)
            except (FileNotFoundError, ValueError):
                continue
            metadata = row.metadata_json or {}
            name = str(metadata.get("original_file_name") or row.storage_key).replace("/", "_").replace("\\", "_")
            bundle.writestr(f"{row.employee_id}/{row.id}-{name}", content)
            included += 1
    if not included:
        raise HTTPException(404, "Document content not found")
    audit(db, user.id, "statutory.documents.zip_downloaded", organization_id, count=included)
    db.commit()
    return Response(
        content=archive.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="statutory-documents.zip"'},
    )


@router.delete("/documents/{document_id}")
def delete_statutory_document(
    document_id: str, user=Depends(require_permission("documents.manage")), db=Depends(get_db)
):
    row = db.scalar(
        select(m.EmployeeDocument).where(
            m.EmployeeDocument.id == document_id, m.EmployeeDocument.organization_id == organization_id_for(user)
        )
    )
    if not row:
        raise HTTPException(404, "Statutory document not found")
    storage.remove(row.storage_key)
    db.delete(row)
    audit(db, user.id, "statutory.document.deleted", document_id)
    db.commit()
    return {"id": document_id, "deleted": True}


@router.get("/payroll-migration-details")
def payroll_migration_details(
    financial_year: int | None = None,
    month: int | None = None,
    user=Depends(require_permission("payroll.read")),
    db=Depends(get_db),
):
    query = select(m.PfMonthlyBatch).where(m.PfMonthlyBatch.organization_id == organization_id_for(user))
    if financial_year is not None:
        query = query.where(m.PfMonthlyBatch.period_year == financial_year)
    if month is not None:
        query = query.where(m.PfMonthlyBatch.period_month == month)
    batches = db.scalars(
        query.order_by(m.PfMonthlyBatch.period_year.desc(), m.PfMonthlyBatch.period_month.desc())
    ).all()
    return {
        "items": [
            {
                "id": row.id,
                "period_year": row.period_year,
                "period_month": row.period_month,
                "status": row.status,
                "employee_count": len(row.rows or []),
                "errors": row.errors or [],
                "totals": row.totals or {},
            }
            for row in batches
        ],
        "local_only": True,
    }


@router.post("/garn-report")
def garn_report_compat(
    data: list[dict] | None = None,
    user=Depends(require_permission("reports.read")),
    db=Depends(get_db),
):
    """Expose a local deductions report for the legacy GARN report contract."""
    organization_id = organization_id_for(user)
    entries = db.execute(
        select(m.PayrollEntry, m.PayrollRun)
        .join(m.PayrollRun, m.PayrollRun.id == m.PayrollEntry.payroll_run_id)
        .where(m.PayrollRun.organization_id == organization_id)
        .order_by(m.PayrollEntry.created_at.desc())
    ).all()
    rows = []
    for entry, run in entries:
        deductions = entry.deductions or {}
        if not deductions:
            continue
        rows.append(
            {
                "employee_id": entry.employee_id,
                "period_start": run.period_start.isoformat(),
                "period_end": run.period_end.isoformat(),
                "deductions": deductions,
                "total_deductions": round(sum(float(value) for value in deductions.values()), 2),
            }
        )
    return [
        {
            "status": 1 if rows else 0,
            "message": "GARN Report fetched successfully." if rows else "No data found for the given parameters.",
            "data": rows,
        }
    ]


_LEGACY_STATUTORY_CONFIG_TYPES = {
    "establishment": "ESTABLISHMENT",
    "law": "LAW",
    "act": "ACT",
    "form": "FORM",
    "hierarchy": "HIERARCHY",
}


@router.post("/legacy-configuration/{operation}")
def legacy_statutory_configuration(
    operation: str, data: dict | list[dict], user=Depends(require_permission("organization.manage")), db=Depends(get_db)
):
    """Organization-scoped compatibility for the legacy statutory master screens."""
    payloads = data if isinstance(data, list) else [data]
    normalized = operation.replace("_", "-").lower()
    if "uploadtemplate" in normalized:
        require_permission("documents.read" if normalized.startswith("get") else "documents.manage")(user=user, db=db)
        if normalized.startswith("get") and payloads and payloads[0].get("id"):
            return upload_template_document(str(payloads[0]["id"]), user=user, db=db)
        if normalized.startswith("get"):
            return upload_template_documents(user=user, db=db)
        if normalized.startswith("delete"):
            ids = [str(item.get("id")) for item in payloads if item.get("id")]
            return {
                "items": [delete_upload_template_document(item_id, user=user, db=db) for item_id in ids],
                "local_only": True,
            }
        return save_upload_template_document(payloads[0], user=user, db=db)
    if "registerconfiguration" in normalized or "registerreportconfiguration" in normalized:
        if normalized.startswith("preview"):
            require_permission("reports.read")(user=user, db=db)
        if normalized.startswith("get"):
            return register_configurations(user=user, db=db)
        if normalized.startswith("save"):
            return save_register_configuration(payloads[0], user=user, db=db)
        if normalized.startswith("copy"):
            return copy_register_configuration(payloads[0], user=user, db=db)
        if normalized.startswith("preview"):
            return preview_register_configuration(
                str(payloads[0].get("configuration_id") or payloads[0].get("id")), payloads[0], user=user, db=db
            )
    if "subheader" in normalized:
        item = payloads[0]
        configuration_id = str(item.get("configuration_id") or item.get("report_id") or item.get("id") or "")
        if normalized.startswith("get"):
            return report_subheaders(configuration_id, user=user, db=db)
        if normalized.startswith("delete"):
            return delete_report_subheader(
                configuration_id, str(item.get("subheader_id") or item.get("id")), user=user, db=db
            )
        return save_report_subheaders(
            configuration_id,
            {"items": item.get("items") if isinstance(item.get("items"), list) else [item]},
            user=user,
            db=db,
        )
    if "actlawmapping" in normalized:
        organization_id = organization_id_for(user)
        rows = db.scalars(
            select(m.StatutoryConfiguration)
            .where(
                m.StatutoryConfiguration.organization_id == organization_id,
                m.StatutoryConfiguration.config_type.in_(["ACT", "LAW"]),
            )
            .order_by(m.StatutoryConfiguration.name)
        ).all()
        if normalized.startswith("get"):
            return {
                "items": [
                    {"id": row.id, "code": row.code, "name": row.name, "settings": row.settings or {}} for row in rows
                ],
                "local_only": True,
            }
        item = payloads[0]
        row = db.scalar(
            select(m.StatutoryConfiguration).where(
                m.StatutoryConfiguration.id == str(item.get("id") or item.get("configuration_id")),
                m.StatutoryConfiguration.organization_id == organization_id,
            )
        )
        if not row:
            raise HTTPException(404, "Act or law configuration not found")
        row.settings = {
            **(row.settings or {}),
            "mappings": item.get("mappings") if isinstance(item.get("mappings"), list) else [],
        }
        audit(db, user.id, "statutory.act_law_mapping.saved", row.id, count=len(row.settings["mappings"]))
        db.commit()
        return {"id": row.id, "mappings": row.settings["mappings"], "local_only": True}
    if "hierarchywiseconfiguration" in normalized:
        if normalized.startswith("get"):
            return configuration_mappings(user=user, db=db)
        return save_configuration_mapping(payloads[0], user=user, db=db)
    if "hierarchybyid" in normalized:
        configuration_id = str(payloads[0].get("id") or payloads[0].get("hierarchy_id") or "")
        row = db.scalar(
            select(m.StatutoryConfiguration).where(
                m.StatutoryConfiguration.id == configuration_id,
                m.StatutoryConfiguration.organization_id == organization_id_for(user),
                m.StatutoryConfiguration.config_type == "HIERARCHY",
            )
        )
        if not row:
            raise HTTPException(404, "Hierarchy configuration not found")
        return {
            "items": [
                {
                    "id": row.id,
                    "code": row.code,
                    "name": row.name,
                    "state": row.state,
                    "settings": row.settings or {},
                    "active": row.active,
                }
            ],
            "local_only": True,
        }
    if "parenthierarchyoptions" in normalized:
        rows = db.scalars(
            select(m.StatutoryConfiguration)
            .where(
                m.StatutoryConfiguration.organization_id == organization_id_for(user),
                m.StatutoryConfiguration.config_type == "HIERARCHY",
                m.StatutoryConfiguration.active.is_(True),
            )
            .order_by(m.StatutoryConfiguration.name)
        ).all()
        return {"items": [{"id": row.id, "code": row.code, "name": row.name} for row in rows], "local_only": True}
    if "hierarchytypes" in normalized:
        return {
            "items": [
                {"code": "LOCATION", "name": "Location"},
                {"code": "DEPARTMENT", "name": "Department"},
                {"code": "DESIGNATION", "name": "Designation"},
            ],
            "local_only": True,
        }
    if "uploadtemplatedocumentexcel" in normalized or "uploadtemplatesampleexcel" in normalized:
        return upload_template_documents(user=user, db=db)
    kind = next((value for key, value in _LEGACY_STATUTORY_CONFIG_TYPES.items() if key in normalized), None)
    organization_id = organization_id_for(user)
    if kind is None:
        raise HTTPException(404, "Unsupported statutory configuration operation")
    if normalized.startswith("get") or normalized.endswith("list"):
        rows = db.scalars(
            select(m.StatutoryConfiguration)
            .where(
                m.StatutoryConfiguration.organization_id == organization_id,
                m.StatutoryConfiguration.config_type == kind,
            )
            .order_by(m.StatutoryConfiguration.name)
        ).all()
        return {
            "items": [
                {
                    "id": row.id,
                    "code": row.code,
                    "name": row.name,
                    "state": row.state,
                    "settings": row.settings or {},
                    "active": row.active,
                }
                for row in rows
            ],
            "local_only": True,
        }
    if normalized.startswith("delete"):
        ids = {str(item.get("id")) for item in payloads if isinstance(item, dict) and item.get("id")}
        rows = (
            db.scalars(
                select(m.StatutoryConfiguration).where(
                    m.StatutoryConfiguration.organization_id == organization_id,
                    m.StatutoryConfiguration.config_type == kind,
                    m.StatutoryConfiguration.id.in_(ids),
                )
            ).all()
            if ids
            else []
        )
        for row in rows:
            row.active = False
            audit(db, user.id, "statutory.configuration.archived", row.id, config_type=kind, legacy_operation=operation)
        db.commit()
        return {"items": [{"id": row.id, "active": row.active} for row in rows], "count": len(rows), "local_only": True}
    saved = []
    for item in payloads:
        code = str(item.get("code") or item.get("id") or uuid4()).strip()
        name = str(item.get("name") or item.get("description") or code).strip()
        row = db.scalar(
            select(m.StatutoryConfiguration).where(
                m.StatutoryConfiguration.organization_id == organization_id,
                m.StatutoryConfiguration.config_type == kind,
                m.StatutoryConfiguration.code == code,
            )
        )
        if row is None:
            row = m.StatutoryConfiguration(organization_id=organization_id, config_type=kind, code=code)
            db.add(row)
        row.name = name
        row.state = str(item.get("state") or item.get("state_code") or "ALL")
        row.settings = (
            item.get("settings")
            if isinstance(item.get("settings"), dict)
            else {
                key: value
                for key, value in item.items()
                if key not in {"id", "code", "name", "description", "state", "state_code"}
            }
        )
        row.active = bool(item.get("active", True))
        audit(db, user.id, "statutory.configuration.saved", row.id, config_type=kind, legacy_operation=operation)
        saved.append(row)
    db.commit()
    return {
        "items": [
            {
                "id": row.id,
                "code": row.code,
                "name": row.name,
                "state": row.state,
                "settings": row.settings or {},
                "active": row.active,
            }
            for row in saved
        ],
        "local_only": True,
    }


_LEGACY_CENTRAL_PERMISSIONS = {
    operation: permission
    for permission, operations in {
        "organization.manage": (
            "insertupdatelocation",
            "importlocationdataasync",
            "uploadlocationfromexcel",
            "getdeputedcompanylocationmappings",
            "getexcludedpayrolllocation",
            "importcompanyconfigdata",
            "createorupdateholidaylist",
            "deleteholidaylist",
            "marklocationsasexcludedforpayrolls",
            "saveorupdatestatutorycentral",
            "getcompanywiselawdetailscompanywiseconfiguration",
            "createfinancialyear",
            "getlocationswithdetailsstatutorycentral",
            "getlocationmasterdataasync",
            "getstatutorycentral",
            "getstatutorycentrallawdetails",
        ),
        "payroll.manage": (
            "handledynamicattendanceprocessing",
            "uploadmanualstatutoryattendancefromexcel",
            "uploadmanualstatutoryattendancefromexcelv2",
            "uploadstatutorycentralfromexcel",
            "importfromexcel",
            "importfromexcelv2",
        ),
        "documents.manage": (
            "processtodoactivities",
            "processtodolistactivities",
            "runtodoactivitylist",
            "deletecompliancedocument",
            "uploadstatutorydocuments",
        ),
        "documents.read": (
            "downloadtododocumentszip",
            "getpendingtodolist",
            "fetchtodolist",
            "getpendingactivity",
            "getpendingactivitytodolist",
            "getholidaylist",
        ),
        "reports.read": ("exportemployeedetails",),
        "organizations.read": ("generateimporttemplate",),
        "payroll.read": (
            "fetchpayrollmigrationdetails",
            "getimporttype",
            "getimporttypes",
            "getpayrollfinyear",
            "financialyearlist",
            "getpayrollmonths",
            "getpayrollmigrationdto",
            "getmanualattendancetemplate",
        ),
    }.items()
    for operation in operations
}


@router.post("/legacy-central/{operation}")
def legacy_statutory_central(
    operation: str,
    data: dict | list[dict] | None = None,
    user=Depends(require_permission("payroll.read")),
    db=Depends(get_db),
):
    """Local compatibility for the remaining central statutory workflows."""
    normalized = operation.replace("_", "").replace("-", "").lower()
    permission = _LEGACY_CENTRAL_PERMISSIONS.get(normalized)
    if not permission:
        raise HTTPException(404, "Unsupported statutory central operation")
    # Calling a route function directly does not execute its Depends guard.
    # All aliases must enforce the same permission as their canonical target.
    require_permission(permission)(user=user, db=db)
    payload = data if isinstance(data, dict) else {}
    payload_rows = (
        data if isinstance(data, list) else payload.get("rows", []) if isinstance(payload.get("rows"), list) else []
    )
    if normalized in {"insertupdatelocation", "importlocationdataasync", "uploadlocationfromexcel"}:
        saved = []
        for item in payload_rows:
            saved.append(
                save_statutory_location(
                    s.StatutoryLocationInput(
                        code=str(item.get("code") or item.get("location_code") or item.get("id") or uuid4()),
                        name=str(item.get("name") or item.get("location_name") or "Unnamed location"),
                        state=str(item.get("state") or item.get("state_code") or "ALL"),
                        address=str(item.get("address") or ""),
                        active=bool(item.get("active", True)),
                    ),
                    user=user,
                    db=db,
                )
            )
        return {"items": saved, "local_only": True}
    if normalized in {"exportemployeedetails"}:
        return export_employee_details(status=payload.get("status") or "ALL", user=user, db=db)
    if normalized in {"processtodoactivities", "processtodolistactivities", "runtodoactivitylist"}:
        return run_statutory_todo(payload, user=user, db=db)
    if normalized in {
        "handledynamicattendanceprocessing",
        "uploadmanualstatutoryattendancefromexcel",
        "uploadmanualstatutoryattendancefromexcelv2",
    }:
        return import_statutory_attendance(payload, user=user, db=db)
    if normalized in {"generateimporttemplate"}:
        return location_import_template(user=user)
    if normalized in {"getdeputedcompanylocationmappings", "getexcludedpayrolllocation"}:
        return statutory_location_exclusions(user=user, db=db)
    if normalized in {"importcompanyconfigdata"}:
        return legacy_statutory_configuration("SaveHierarchy", payload_rows or payload, user=user, db=db)
    if normalized in {"downloadtododocumentszip"}:
        return download_statutory_documents_zip(payload, user=user, db=db)
    if normalized in {"deletecompliancedocument"}:
        document_id = str(payload.get("document_id") or payload.get("id") or "")
        return delete_statutory_document(document_id, user=user, db=db)
    if normalized in {"fetchpayrollmigrationdetails"}:
        return payroll_migration_details(
            financial_year=payload.get("financial_year"), month=payload.get("month"), user=user, db=db
        )
    if normalized in {"createorupdateholidaylist", "deleteholidaylist"}:
        if normalized == "deleteholidaylist":
            return {
                "items": [
                    delete_holiday(str(item.get("id")), user=user, db=db) for item in payload_rows if item.get("id")
                ],
                "local_only": True,
            }
        saved = []
        for item in payload_rows:
            saved.append(
                save_holiday(
                    s.StatutoryHolidayInput(
                        holiday_date=item.get("holiday_date") or item.get("date"),
                        name=str(item.get("name") or "Holiday"),
                        state=str(item.get("state") or "ALL"),
                        active=bool(item.get("active", True)),
                    ),
                    user=user,
                    db=db,
                )
            )
        return {"items": saved, "local_only": True}
    if normalized in {"marklocationsasexcludedforpayrolls"}:
        saved = []
        for item in payload_rows:
            saved.append(
                save_statutory_location_exclusion(
                    s.StatutoryLocationExclusionInput(
                        location_id=str(item.get("location_id") or item.get("id")),
                        excluded=bool(item.get("excluded", True)),
                        reason=str(item.get("reason") or ""),
                    ),
                    user=user,
                    db=db,
                )
            )
        return {"items": saved, "local_only": True}
    if normalized in {"saveorupdatestatutorycentral", "getcompanywiselawdetailscompanywiseconfiguration"}:
        if normalized.startswith("get"):
            return statutory_central_details(
                location_id=payload.get("location_id"), financial_year=payload.get("financial_year"), user=user, db=db
            )
        return save_company_law_details(payload, user=user, db=db)
    if normalized in {"createfinancialyear"}:
        return save_statutory_financial_year(
            s.StatutoryFinancialYearInput(
                start_year=int(payload.get("start_year") or payload.get("year")),
                label=payload.get("label"),
                active=bool(payload.get("active", True)),
            ),
            user=user,
            db=db,
        )
    if normalized in {"uploadstatutorycentralfromexcel", "importfromexcel", "importfromexcelv2"}:
        return statutory_import(payload, user=user, db=db)
    if normalized in {"uploadstatutorydocuments"}:
        return upload_statutory_document(payload, user=user, db=db)
    if normalized in {"getimporttype", "getimporttypes"}:
        return {"items": statutory_import_types(user=user), "local_only": True}
    if normalized in {"getpayrollfinyear", "financialyearlist"}:
        return payroll_financial_years(user=user, db=db)
    if normalized in {"getpayrollmonths"}:
        year = int(payload.get("financial_year") or payload.get("financialYear") or datetime.utcnow().year)
        return payroll_months(financial_year=year, user=user, db=db)
    if normalized in {"getpendingtodolist", "fetchtodolist", "getpendingactivity", "getpendingactivitytodolist"}:
        return statutory_todo(user=user, db=db)
    if normalized in {"getholidaylist"}:
        year = payload.get("year")
        return holidays(year=int(year) if year is not None else None, user=user, db=db)
    if normalized in {"getlocationswithdetailsstatutorycentral", "getlocationmasterdataasync"}:
        return statutory_locations(user=user, db=db)
    if normalized in {"getpayrollmigrationdto"}:
        return payroll_migration_details(
            financial_year=payload.get("financial_year"), month=payload.get("month"), user=user, db=db
        )
    if normalized in {"getmanualattendancetemplate"}:
        return statutory_attendance_import_template(user=user)
    if normalized in {"getstatutorycentral", "getstatutorycentrallawdetails"}:
        return statutory_central_details(
            location_id=payload.get("location_id"), financial_year=payload.get("financial_year"), user=user, db=db
        )
    raise HTTPException(404, "Unsupported statutory central operation")


@legacy_compliance_router.post("/{operation}")
def legacy_compliance_post(
    operation: str,
    data: dict | list[dict] | None = None,
    user=Depends(require_permission("payroll.read")),
    db=Depends(get_db),
):
    return legacy_statutory_central(operation, data, user, db)


@legacy_compliance_router.get("/{operation}")
def legacy_compliance_get(operation: str, user=Depends(require_permission("payroll.read")), db=Depends(get_db)):
    return legacy_statutory_central(operation, {}, user, db)


@legacy_configuration_router.post("/{operation}")
def legacy_configuration_post(
    operation: str, data: dict | list[dict], user=Depends(require_permission("organization.manage")), db=Depends(get_db)
):
    return legacy_statutory_configuration(operation, data, user, db)
