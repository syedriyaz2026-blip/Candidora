"""Shared authorization and tenant-scope helpers for HR workflows."""

from fastapi import HTTPException
from sqlalchemy import and_, false, or_, select, true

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

    Only roles granting employee access contribute their assigned scope. The
    employee role grants self access; management roles retain their scopes.
    Unrelated roles cannot widen a restricted employee grant.
    """
    organization_id = organization_id_for(user)
    employee_roles = (
        select(m.RolePermission.role_id)
        .join(m.Permission, m.Permission.id == m.RolePermission.permission_id)
        .where(m.Permission.name.in_(("employees.read", "employees.manage")))
    )
    assignments = db.execute(
        select(m.UserRole, m.SystemRole.name)
        .join(m.SystemRole, m.SystemRole.id == m.UserRole.role_id)
        .where(m.UserRole.user_id == user.id, m.UserRole.role_id.in_(employee_roles))
    ).all()
    predicates = []
    for assignment, role_name in assignments:
        scope_type = (assignment.scope_type or "").lower()
        scope_id = assignment.scope_id
        if not scope_type and scope_id is None:
            predicate = true()
        elif scope_type == "organization" and scope_id == organization_id:
            predicate = true()
        elif not scope_id:
            continue
        elif scope_type in {"unit", "department", "team"}:
            predicate = m.Employee.unit_id == scope_id
        elif scope_type == "position":
            predicate = m.Employee.position_id == scope_id
        elif scope_type in {"employee", "assigned_employee"}:
            predicate = m.Employee.id == scope_id
        else:
            continue
        if role_name == "employee":
            predicate = and_(predicate, m.Employee.user_id == user.id)
        predicates.append(predicate)
    return and_(m.Employee.organization_id == organization_id, or_(*predicates)) if predicates else false()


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
