import csv
import io

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy import select

from backend import models as m
from backend import schemas as s
from backend.db import get_db
from backend.hr_access import organization_id_for
from backend.security import audit, encrypt, require_permission
from backend.statutory_service import (
    calculate_hra_values,
    calculate_pf_challan,
    calculate_pf_values,
    calculate_pf_working_totals,
    validate_pf_rows,
)

router = APIRouter(prefix="/api/statutory", tags=["Statutory compliance"])


@router.get("/locations")
def statutory_locations(user=Depends(require_permission("organization.read")), db=Depends(get_db)):
    rows = db.scalars(select(m.StatutoryLocation).where(m.StatutoryLocation.organization_id == organization_id_for(user), m.StatutoryLocation.active.is_(True)).order_by(m.StatutoryLocation.name)).all()
    return {"items": [{"id": x.id, "code": x.code, "name": x.name, "state": x.state, "address": x.address, "active": x.active} for x in rows]}


@router.put("/locations")
def save_statutory_location(data: s.StatutoryLocationInput, user=Depends(require_permission("organization.manage")), db=Depends(get_db)):
    organization_id = organization_id_for(user)
    row = db.scalar(select(m.StatutoryLocation).where(m.StatutoryLocation.organization_id == organization_id, m.StatutoryLocation.code == data.code))
    if row is None:
        row = m.StatutoryLocation(organization_id=organization_id, code=data.code)
        db.add(row)
    row.name, row.state, row.address, row.active = data.name, data.state, data.address, data.active
    audit(db, user.id, "statutory.location.saved", row.id, code=row.code)
    db.commit(); db.refresh(row)
    return {"id": row.id, "code": row.code, "name": row.name, "state": row.state, "address": row.address, "active": row.active}


@router.delete("/locations/{location_id}")
def archive_statutory_location(location_id: str, user=Depends(require_permission("organization.manage")), db=Depends(get_db)):
    row = db.scalar(select(m.StatutoryLocation).where(m.StatutoryLocation.id == location_id, m.StatutoryLocation.organization_id == organization_id_for(user)))
    if not row: raise HTTPException(404, "Statutory location not found")
    row.active = False; audit(db, user.id, "statutory.location.archived", row.id); db.commit()
    return {"id": row.id, "active": row.active}


@router.post("/it/hra-calculate")
def calculate_hra(data: s.HraCalculationInput, user=Depends(require_permission("payroll.read"))):
    """Calculate the three-way HRA exemption limit used by the IT calculator."""
    return calculate_hra_values(
        data.basic_salary_monthly, data.hra_received_monthly, data.rent_paid_monthly, data.city_type, data.months
    )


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
    return validate_pf_rows(data.rows, data.wage_ceiling, data.use_ceiling, data.employee_rate, data.employer_rate)


@router.post("/pf/monthly-batches", status_code=201)
def upload_pf_batch(data: s.PfMonthlyBatchInput, user=Depends(require_permission("payroll.manage")), db=Depends(get_db)):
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
    )
    db.add(batch)
    audit(db, user.id, "statutory.pf.batch.uploaded", batch.id, period_year=data.period_year, period_month=data.period_month, invalid=validation["invalid"])
    db.commit()
    db.refresh(batch)
    return {"id": batch.id, "status": batch.status, "total": validation["total"], "valid": validation["valid"], "invalid": validation["invalid"]}


@router.post("/pf/monthly-batches/{batch_id}/generate-working")
def generate_pf_working(batch_id: str, user=Depends(require_permission("payroll.manage")), db=Depends(get_db)):
    batch = db.scalar(select(m.PfMonthlyBatch).where(m.PfMonthlyBatch.id == batch_id, m.PfMonthlyBatch.organization_id == organization_id_for(user)))
    if not batch:
        raise HTTPException(404, "PF batch not found")
    if batch.status != "UPLOADED":
        raise HTTPException(409, "Only a validated uploaded batch can generate PF working")
    rows = batch.rows or []
    totals = calculate_pf_working_totals(rows)
    batch.totals = totals
    batch.status = "WORKING_GENERATED"
    audit(db, user.id, "statutory.pf.working.generated", batch.id, **totals)
    db.commit()
    return {"id": batch.id, "status": batch.status, "totals": totals}


@router.get("/pf/monthly-batches")
def pf_batches(user=Depends(require_permission("payroll.read")), db=Depends(get_db)):
    rows = db.scalars(
        select(m.PfMonthlyBatch).where(m.PfMonthlyBatch.organization_id == organization_id_for(user)).order_by(m.PfMonthlyBatch.period_year.desc(), m.PfMonthlyBatch.period_month.desc())
    ).all()
    return {"items": [{"id": row.id, "period_year": row.period_year, "period_month": row.period_month, "status": row.status, "errors": len(row.errors or []), "totals": row.totals} for row in rows]}


@router.get("/pf/monthly-batches/{batch_id}/ecr")
def download_pf_ecr(batch_id: str, user=Depends(require_permission("payroll.read")), db=Depends(get_db)):
    batch = db.scalar(select(m.PfMonthlyBatch).where(m.PfMonthlyBatch.id == batch_id, m.PfMonthlyBatch.organization_id == organization_id_for(user)))
    if not batch:
        raise HTTPException(404, "PF batch not found")
    if batch.status != "WORKING_GENERATED":
        raise HTTPException(409, "PF working must be generated before ECR export")
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["UAN", "EMPLOYEE_NUMBER", "PENSIONABLE_WAGE", "EMPLOYEE_PF", "EMPLOYER_PF"])
    for row in batch.rows or []:
        writer.writerow([row.get("uan") or "", row["employee_number"], f'{row["pensionable_wage"]:.2f}', f'{row["employee_pf"]:.2f}', f'{row["employer_pf"]:.2f}'])
    filename = f"pf-ecr-{batch.period_year}-{batch.period_month:02d}.csv"
    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/pf/monthly-batches/{batch_id}/challan")
def prepare_pf_challan(batch_id: str, user=Depends(require_permission("payroll.manage")), db=Depends(get_db)):
    batch = db.scalar(select(m.PfMonthlyBatch).where(m.PfMonthlyBatch.id == batch_id, m.PfMonthlyBatch.organization_id == organization_id_for(user)))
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
    return {"id": batch.id, "status": batch.status, "challan": challan}


@router.put("/pf/portal-credentials")
def save_pf_portal_credentials(data: s.PfPortalCredentialInput, user=Depends(require_permission("organization.manage")), db=Depends(get_db)):
    organization_id = organization_id_for(user)
    credential = db.scalar(select(m.PfPortalCredential).where(m.PfPortalCredential.organization_id == organization_id, m.PfPortalCredential.portal == data.portal))
    if not credential:
        credential = m.PfPortalCredential(organization_id=organization_id, portal=data.portal)
        db.add(credential)
    credential.username = data.username
    credential.encrypted_secret = encrypt({"password": data.password})
    credential.active = True
    audit(db, user.id, "statutory.pf.portal_credentials.saved", credential.id, portal=data.portal, username=data.username)
    db.commit()
    return {"id": credential.id, "portal": credential.portal, "username": credential.username, "active": credential.active}


@router.get("/pf/portal-credentials")
def get_pf_portal_credentials(user=Depends(require_permission("organization.manage")), db=Depends(get_db)):
    rows = db.scalars(select(m.PfPortalCredential).where(m.PfPortalCredential.organization_id == organization_id_for(user), m.PfPortalCredential.active.is_(True))).all()
    return {"items": [{"id": row.id, "portal": row.portal, "username": row.username, "configured": bool(row.encrypted_secret), "active": row.active} for row in rows]}


@router.get("/pf/employee-profiles")
def employee_pf_profiles(user=Depends(require_permission("payroll.read")), db=Depends(get_db)):
    rows = db.scalars(select(m.EmployeeStatutoryProfile).where(m.EmployeeStatutoryProfile.organization_id == organization_id_for(user), m.EmployeeStatutoryProfile.active.is_(True))).all()
    return {"items": [{"id": row.id, "employee_id": row.employee_id, "uan": row.uan, "pf_number": row.pf_number, "esi_number": row.esi_number, "pf_eligible": row.pf_eligible} for row in rows]}


@router.put("/pf/employee-profiles/{employee_id}")
def save_employee_pf_profile(employee_id: str, data: s.EmployeeStatutoryProfileInput, user=Depends(require_permission("payroll.manage")), db=Depends(get_db)):
    organization_id = organization_id_for(user)
    employee = db.scalar(select(m.Employee).where(m.Employee.id == employee_id, m.Employee.organization_id == organization_id))
    if not employee:
        raise HTTPException(404, "Employee not found")
    row = db.scalar(select(m.EmployeeStatutoryProfile).where(m.EmployeeStatutoryProfile.organization_id == organization_id, m.EmployeeStatutoryProfile.employee_id == employee_id))
    if not row:
        row = m.EmployeeStatutoryProfile(organization_id=organization_id, employee_id=employee_id)
        db.add(row)
    for key, value in data.model_dump().items():
        setattr(row, key, value)
    audit(db, user.id, "statutory.employee_pf_profile.saved", row.id, employee_id=employee_id, pf_eligible=data.pf_eligible)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "employee_id": row.employee_id, "uan": row.uan, "pf_number": row.pf_number, "esi_number": row.esi_number, "pf_eligible": row.pf_eligible}


@router.get("/configurations")
def configurations(user=Depends(require_permission("documents.read")), db=Depends(get_db)):
    rows = db.scalars(
        select(m.StatutoryConfiguration)
        .where(m.StatutoryConfiguration.organization_id == organization_id_for(user))
        .order_by(m.StatutoryConfiguration.config_type, m.StatutoryConfiguration.name)
    ).all()
    return {"items": [{"id": x.id, "config_type": x.config_type, "code": x.code, "name": x.name, "state": x.state, "settings": x.settings, "active": x.active} for x in rows]}


@router.get("/holidays")
def holidays(year: int | None = None, user=Depends(require_permission("documents.read")), db=Depends(get_db)):
    query = select(m.StatutoryHoliday).where(m.StatutoryHoliday.organization_id == organization_id_for(user))
    if year is not None:
        query = query.where(m.StatutoryHoliday.holiday_date >= f"{year}-01-01", m.StatutoryHoliday.holiday_date < f"{year + 1}-01-01")
    rows = db.scalars(query.order_by(m.StatutoryHoliday.holiday_date, m.StatutoryHoliday.name)).all()
    return {"items": [{"id": row.id, "holiday_date": row.holiday_date.isoformat(), "name": row.name, "state": row.state, "active": row.active} for row in rows]}


@router.put("/holidays", status_code=200)
def save_holiday(data: s.StatutoryHolidayInput, user=Depends(require_permission("organization.manage")), db=Depends(get_db)):
    organization_id = organization_id_for(user)
    holiday_date = data.holiday_date.astimezone().replace(tzinfo=None)
    row = db.scalar(select(m.StatutoryHoliday).where(m.StatutoryHoliday.organization_id == organization_id, m.StatutoryHoliday.holiday_date == holiday_date, m.StatutoryHoliday.state == data.state))
    if not row:
        row = m.StatutoryHoliday(organization_id=organization_id, holiday_date=holiday_date, state=data.state)
        db.add(row)
    row.name = data.name
    row.active = data.active
    audit(db, user.id, "statutory.holiday.saved", row.id, holiday_date=holiday_date.isoformat(), state=data.state)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "holiday_date": row.holiday_date.isoformat(), "name": row.name, "state": row.state, "active": row.active}


@router.delete("/holidays/{holiday_id}")
def delete_holiday(holiday_id: str, user=Depends(require_permission("organization.manage")), db=Depends(get_db)):
    row = db.scalar(select(m.StatutoryHoliday).where(m.StatutoryHoliday.id == holiday_id, m.StatutoryHoliday.organization_id == organization_id_for(user)))
    if not row:
        raise HTTPException(404, "Holiday not found")
    row.active = False
    audit(db, user.id, "statutory.holiday.archived", row.id)
    db.commit()
    return {"id": row.id, "active": row.active}


@router.put("/configurations", status_code=200)
def save_configuration(data: s.StatutoryConfigurationInput, user=Depends(require_permission("organization.manage")), db=Depends(get_db)):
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


@router.get("/dashboard")
def dashboard(user=Depends(require_permission("reports.read")), db=Depends(get_db)):
    organization_id = organization_id_for(user)
    rows = db.scalars(select(m.StatutoryConfiguration).where(m.StatutoryConfiguration.organization_id == organization_id)).all()
    docs = db.scalars(select(m.EmployeeDocument).where(m.EmployeeDocument.organization_id == organization_id)).all()
    holidays = db.scalars(select(m.StatutoryHoliday).where(m.StatutoryHoliday.organization_id == organization_id, m.StatutoryHoliday.active.is_(True))).all()
    pf_batches = db.scalars(select(m.PfMonthlyBatch).where(m.PfMonthlyBatch.organization_id == organization_id)).all()
    return {
        "configured": len([row for row in rows if row.active]),
        "by_type": {kind: sum(row.active and row.config_type == kind for row in rows) for kind in {row.config_type for row in rows}},
        "employee_documents": len(docs),
        "pending_documents": sum(row.status == "PENDING" for row in docs),
        "active_holidays": len(holidays),
        "pf_batches": len(pf_batches),
        "pf_batch_status": {status: sum(batch.status == status for batch in pf_batches) for status in {batch.status for batch in pf_batches}},
        "pf_challans_ready": sum(batch.status == "CHALLAN_READY" for batch in pf_batches),
    }
