"""Employee lifecycle transition rules."""

from fastapi import HTTPException

EMPLOYEE_STATUS_TRANSITIONS = {
    "ONBOARDING": {"EXIT_PENDING"},
    "ACTIVE": {"EXIT_PENDING"},
    "EXIT_PENDING": {"ACTIVE", "EXITED"},
    "EXITED": set(),
}


def validate_employee_status_transition(current: str, requested: str, exit_completed: bool = False) -> None:
    """Raise a domain error when an employee status change is not permitted."""
    if requested == current:
        return
    if requested not in EMPLOYEE_STATUS_TRANSITIONS.get(current, set()):
        raise HTTPException(409, f"Invalid employee status transition: {current} to {requested}")
    if requested == "EXITED" and not exit_completed:
        raise HTTPException(409, "Employee can be marked exited only after completing an exit case")
