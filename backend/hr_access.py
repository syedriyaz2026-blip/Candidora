"""Shared authorization and tenant-scope helpers for HR workflows."""

from fastapi import HTTPException
from sqlalchemy import false, or_, select, true

from backend import models as m


def organization_id_for(user) -> str:
    """Return the user's organization or fail closed."""
    if not user.organization_id:
        raise HTTPException(403, "Organization access is required")
    return user.organization_id


def _scoped_assignments(db, user):
    """Return active role assignments for the user's organization scope."""
    return db.execute(
        select(m.UserRole, m.SystemRole.name)
        .join(m.SystemRole, m.SystemRole.id == m.UserRole.role_id)
        .where(m.UserRole.user_id == user.id)
    ).all()


def employee_scope_predicate(db, user):
    """Build a fail-closed employee visibility predicate.

    An unscoped or organization-scoped assignment retains organization-wide
    access. Unit, position, and employee assignments are unioned so a manager
    can receive more than one explicit slice without leaking the tenant.
    """
    organization_id_for(user)
    assignments = _scoped_assignments(db, user)
    if not assignments:
        return true()
    predicates = []
    for assignment, role_name in assignments:
        scope_type = (assignment.scope_type or "").lower()
        scope_id = assignment.scope_id
        if not scope_type or scope_type == "organization" and scope_id in {None, user.organization_id}:
            return true()
        if not scope_id:
            continue
        if scope_type in {"unit", "department", "team"}:
            predicates.append(m.Employee.unit_id == scope_id)
        elif scope_type == "position":
            predicates.append(m.Employee.position_id == scope_id)
        elif scope_type in {"employee", "assigned_employee"}:
            predicates.append(m.Employee.id == scope_id)
    return or_(*predicates) if predicates else false()


def job_scope_predicate(db, user):
    """Build a company job visibility predicate for assigned-job roles."""
    organization_id_for(user)
    assignments = _scoped_assignments(db, user)
    if not assignments:
        return true()
    predicates = []
    for assignment, _role_name in assignments:
        scope_type = (assignment.scope_type or "").lower()
        scope_id = assignment.scope_id
        if not scope_type or scope_type == "organization" and scope_id in {None, user.organization_id}:
            return true()
        if scope_type in {"job", "assigned_job"} and scope_id:
            predicates.append(m.Job.id == scope_id)
    return or_(*predicates) if predicates else false()


def employee_for(db, user, employee_id: str):
    """Load an employee only when it belongs to the caller's organization."""
    row = db.scalar(
        select(m.Employee).where(
            m.Employee.id == employee_id,
            m.Employee.organization_id == organization_id_for(user),
            employee_scope_predicate(db, user),
        )
    )
    if not row:
        raise HTTPException(404, "Employee not found")
    return row
