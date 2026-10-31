from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select

from backend import models as m
from backend import schemas as s
from backend.db import get_db
from backend.hr_access import organization_id_for
from backend.security import audit, require_permission

router = APIRouter(prefix="/api/statutory", tags=["Statutory compliance"])


@router.post("/it/hra-calculate")
def calculate_hra(data: s.HraCalculationInput, user=Depends(require_permission("payroll.read"))):
    """Calculate the three-way HRA exemption limit used by the IT calculator."""
    annual_basic = data.basic_salary_monthly * data.months
    annual_hra = data.hra_received_monthly * data.months
    annual_rent = data.rent_paid_monthly * data.months
    rent_excess = max(0.0, annual_rent - (annual_basic * 0.10))
    salary_limit = annual_basic * (0.50 if data.city_type == "METRO" else 0.40)
    exemption = min(annual_hra, rent_excess, salary_limit)
    taxable_hra = max(0.0, annual_hra - exemption)
    return {
        "city_type": data.city_type,
        "months": data.months,
        "annual_basic": round(annual_basic, 2),
        "annual_hra": round(annual_hra, 2),
        "annual_rent": round(annual_rent, 2),
        "limits": {
            "rent_excess": round(rent_excess, 2),
            "salary_percentage": round(salary_limit, 2),
            "hra_received": round(annual_hra, 2),
        },
        "exempt_hra": round(exemption, 2),
        "taxable_hra": round(taxable_hra, 2),
    }


@router.post("/pf/contribution-calculate")
def calculate_pf_contribution(data: s.PfContributionInput, user=Depends(require_permission("payroll.read"))):
    """Calculate an auditable monthly PF/EPS split used by PF processing."""
    pensionable_wage = min(data.gross_basic_monthly, data.wage_ceiling) if data.use_ceiling else data.gross_basic_monthly
    employee_monthly = pensionable_wage * data.employee_rate
    employer_monthly = pensionable_wage * data.employer_rate
    eps_monthly = pensionable_wage * data.eps_rate
    epf_employer_monthly = max(0.0, employer_monthly - eps_monthly)
    return {
        "pensionable_wage_monthly": round(pensionable_wage, 2),
        "months": data.months,
        "monthly": {
            "employee_pf": round(employee_monthly, 2),
            "employer_pf": round(employer_monthly, 2),
            "employer_eps": round(eps_monthly, 2),
            "employer_epf": round(epf_employer_monthly, 2),
        },
        "period": {
            "employee_pf": round(employee_monthly * data.months, 2),
            "employer_pf": round(employer_monthly * data.months, 2),
            "employer_eps": round(eps_monthly * data.months, 2),
            "employer_epf": round(epf_employer_monthly * data.months, 2),
        },
        "inputs": {
            "gross_basic_monthly": round(data.gross_basic_monthly, 2),
            "wage_ceiling": round(data.wage_ceiling, 2),
            "use_ceiling": data.use_ceiling,
            "employee_rate": data.employee_rate,
            "employer_rate": data.employer_rate,
            "eps_rate": data.eps_rate,
        },
    }


@router.get("/configurations")
def configurations(user=Depends(require_permission("documents.read")), db=Depends(get_db)):
    rows = db.scalars(
        select(m.StatutoryConfiguration)
        .where(m.StatutoryConfiguration.organization_id == organization_id_for(user))
        .order_by(m.StatutoryConfiguration.config_type, m.StatutoryConfiguration.name)
    ).all()
    return {"items": [{"id": x.id, "config_type": x.config_type, "code": x.code, "name": x.name, "state": x.state, "settings": x.settings, "active": x.active} for x in rows]}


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
    return {
        "configured": len([row for row in rows if row.active]),
        "by_type": {kind: sum(row.active and row.config_type == kind for row in rows) for kind in {row.config_type for row in rows}},
        "employee_documents": len(docs),
        "pending_documents": sum(row.status == "PENDING" for row in docs),
    }
