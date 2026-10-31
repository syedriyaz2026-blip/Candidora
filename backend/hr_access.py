"""Shared authorization and tenant-scope helpers for HR workflows."""

from fastapi import HTTPException
from sqlalchemy import select

from backend import models as m


def organization_id_for(user) -> str:
    """Return the user's organization or fail closed."""
    if not user.organization_id:
        raise HTTPException(403, "Organization access is required")
    return user.organization_id


def employee_for(db, user, employee_id: str):
    """Load an employee only when it belongs to the caller's organization."""
    row = db.scalar(select(m.Employee).where(m.Employee.id == employee_id))
    if not row or row.organization_id != organization_id_for(user):
        raise HTTPException(404, "Employee not found")
    return row
