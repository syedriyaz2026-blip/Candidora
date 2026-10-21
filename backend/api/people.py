from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select

from backend import models as m
from backend import schemas as s
from backend.db import get_db
from backend.security import audit, current_user

router = APIRouter(prefix="/api/people", tags=["People and payroll"])

def org_id(user):
    if not user.organization_id:
        raise HTTPException(403, "Organization access is required")
    return user.organization_id

def employee_for(db, user, employee_id):
    row = db.get(m.Employee, employee_id)
    if not row or row.organization_id != org_id(user):
        raise HTTPException(404, "Employee not found")
    return row

@router.get("/employees")
def employees(user=Depends(current_user), db=Depends(get_db)):
    rows = db.scalars(select(m.Employee).where(m.Employee.organization_id == org_id(user)).order_by(m.Employee.employee_number)).all()
    return {"items": [{"id": x.id, "user_id": x.user_id, "employee_number": x.employee_number, "status": x.status, "employment_type": x.employment_type, "unit_id": x.unit_id, "position_id": x.position_id, "joined_at": x.joined_at.isoformat() if x.joined_at else None} for x in rows]}

@router.post("/employees", status_code=201)
def create_employee(data: s.EmployeeInput, user=Depends(current_user), db=Depends(get_db)):
    row = m.Employee(organization_id=org_id(user), status="ONBOARDING", **data.model_dump())
    db.add(row); audit(db, user.id, "employee.created", row.id, employee_number=row.employee_number); db.commit(); db.refresh(row)
    return {"id": row.id, "employee_number": row.employee_number, "status": row.status}

@router.get("/employees/{employee_id}")
def employee(employee_id: str, user=Depends(current_user), db=Depends(get_db)):
    row = employee_for(db, user, employee_id)
    docs = db.scalars(select(m.EmployeeDocument).where(m.EmployeeDocument.employee_id == row.id)).all()
    salary = db.scalars(select(m.SalaryStructure).where(m.SalaryStructure.employee_id == row.id, m.SalaryStructure.status == "ACTIVE")).all()
    return {"employee": {"id": row.id, "user_id": row.user_id, "employee_number": row.employee_number, "status": row.status, "employment_type": row.employment_type, "profile": row.profile, "joined_at": row.joined_at.isoformat() if row.joined_at else None}, "documents": [{"id": d.id, "type": d.document_type, "status": d.status, "expires_at": d.expires_at.isoformat() if d.expires_at else None} for d in docs], "salary": [{"id": x.id, "currency": x.currency, "components": x.components, "effective_from": x.effective_from.isoformat()} for x in salary]}

@router.post("/employees/{employee_id}/salary", status_code=201)
def add_salary(employee_id: str, data: s.SalaryInput, user=Depends(current_user), db=Depends(get_db)):
    row = employee_for(db, user, employee_id)
    db.query(m.SalaryStructure).filter(m.SalaryStructure.employee_id == row.id, m.SalaryStructure.status == "ACTIVE").update({"status": "SUPERSEDED"})
    salary = m.SalaryStructure(employee_id=row.id, organization_id=org_id(user), **data.model_dump())
    db.add(salary); audit(db, user.id, "employee.salary.created", salary.id, employee_id=row.id); db.commit(); db.refresh(salary)
    return {"id": salary.id, "status": salary.status}

@router.get("/leave/policies")
def leave_policies(user=Depends(current_user), db=Depends(get_db)):
    rows = db.scalars(select(m.LeavePolicy).where(m.LeavePolicy.organization_id == org_id(user), m.LeavePolicy.active.is_(True))).all()
    return {"items": [{"id": x.id, "name": x.name, "leave_type": x.leave_type, "annual_days": x.annual_days} for x in rows]}

@router.post("/employees/{employee_id}/leave", status_code=201)
def request_leave(employee_id: str, data: s.LeaveRequestInput, user=Depends(current_user), db=Depends(get_db)):
    row = employee_for(db, user, employee_id)
    policy = db.get(m.LeavePolicy, data.policy_id)
    if not policy or policy.organization_id != org_id(user):
        raise HTTPException(404, "Leave policy not found")
    leave = m.LeaveRequest(employee_id=row.id, **data.model_dump())
    db.add(leave); audit(db, user.id, "leave.requested", leave.id, employee_id=row.id); db.commit(); db.refresh(leave)
    return {"id": leave.id, "status": leave.status}

@router.get("/payroll/runs")
def payroll_runs(user=Depends(current_user), db=Depends(get_db)):
    rows = db.scalars(select(m.PayrollRun).where(m.PayrollRun.organization_id == org_id(user)).order_by(m.PayrollRun.period_end.desc())).all()
    return {"items": [{"id": x.id, "period_start": x.period_start.isoformat(), "period_end": x.period_end.isoformat(), "status": x.status, "totals": x.totals} for x in rows]}

@router.post("/payroll/runs", status_code=201)
def create_payroll_run(data: s.PayrollRunInput, user=Depends(current_user), db=Depends(get_db)):
    run = m.PayrollRun(organization_id=org_id(user), **data.model_dump())
    db.add(run); audit(db, user.id, "payroll.run.created", run.id, period_end=run.period_end.isoformat()); db.commit(); db.refresh(run)
    return {"id": run.id, "status": run.status}
