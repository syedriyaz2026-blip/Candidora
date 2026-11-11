"""Employee lifecycle transition rules."""

from fastapi import HTTPException
from sqlalchemy import select

from backend import models as m

EMPLOYEE_STATUS_TRANSITIONS = {
    "ONBOARDING": {"EXIT_PENDING"},
    "ACTIVE": {"EXIT_PENDING"},
    "EXIT_PENDING": {"ACTIVE", "EXITED"},
    "EXITED": set(),
}


def validate_reporting_line(db, organization_id: str, employee_id: str | None, manager_id: str | None) -> None:
    """Reject cross-tenant managers and cycles before changing the reporting tree."""
    visited = {employee_id} if employee_id else set()
    while manager_id:
        if manager_id in visited:
            raise HTTPException(422, "Reporting line would create a management cycle")
        visited.add(manager_id)
        manager = db.scalar(
            select(m.Employee).where(m.Employee.id == manager_id, m.Employee.organization_id == organization_id)
        )
        if not manager:
            raise HTTPException(422, "Employee manager does not belong to this organization")
        if manager.status == "EXITED":
            raise HTTPException(422, "An exited employee cannot be assigned as a manager")
        manager_id = manager.manager_id


def validate_employee_status_transition(current: str, requested: str, exit_completed: bool = False) -> None:
    """Raise a domain error when an employee status change is not permitted."""
    if requested == current:
        return
    if requested not in EMPLOYEE_STATUS_TRANSITIONS.get(current, set()):
        raise HTTPException(409, f"Invalid employee status transition: {current} to {requested}")
    if requested == "EXITED" and not exit_completed:
        raise HTTPException(409, "Employee can be marked exited only after completing an exit case")
