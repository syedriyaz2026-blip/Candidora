"""Pure leave-policy validation and balance calculations."""

from datetime import datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import func, select

from backend import models as m


def validate_leave_request(
    start_date: datetime,
    end_date: datetime,
    requested_days: float,
    annual_days: float,
    used_days: float = 0,
    weekend_rule: str = "CALENDAR_DAYS",
) -> None:
    """Validate date range and policy allowance before persistence checks."""
    if end_date < start_date:
        raise HTTPException(422, "Leave end date must be on or after the start date")
    available_calendar_days = (end_date.date() - start_date.date()).days + 1
    if weekend_rule == "EXCLUDE_WEEKENDS":
        available_days = sum(
            1 for offset in range(available_calendar_days) if (start_date.date() + timedelta(days=offset)).weekday() < 5
        )
    else:
        available_days = available_calendar_days
    if requested_days > available_days:
        raise HTTPException(422, "Leave days cannot exceed the requested date range")
    if requested_days > annual_days:
        raise HTTPException(422, "Requested leave exceeds the policy allowance")
    if used_days + requested_days > annual_days:
        raise HTTPException(422, "Requested leave exceeds the remaining policy balance")


def remaining_leave_days(annual_days: float, used_days: float) -> float:
    return max(0.0, float(annual_days) - float(used_days))


def granted_leave_days(db, organization_id: str, employee_id: str, policy_id: str, grant_year: int) -> float:
    """Return active administrative leave credits for one tenant-scoped balance."""
    total = db.scalar(
        select(func.coalesce(func.sum(m.LeaveGrant.days), 0)).where(
            m.LeaveGrant.organization_id == organization_id,
            m.LeaveGrant.employee_id == employee_id,
            m.LeaveGrant.policy_id == policy_id,
            m.LeaveGrant.grant_year == grant_year,
            m.LeaveGrant.active.is_(True),
        )
    )
    return float(total or 0)


def employee_leave_balance(db, employee, policy, as_of: datetime) -> dict:
    """Use the same year, accrual, proration and credits in HR and employee views."""
    allowance = float(policy.annual_days)
    if policy.grant_frequency == "MONTHLY":
        allowance = round(policy.annual_days / 12 * as_of.month, 2)
    if policy.prorate_enabled and employee.joined_at and employee.joined_at.year == as_of.year:
        months = (
            max(0, as_of.month - employee.joined_at.month + 1)
            if policy.grant_frequency == "MONTHLY"
            else 12 - employee.joined_at.month + 1
        )
        allowance = round(policy.annual_days * months / 12, 2)
    allowance += granted_leave_days(db, employee.organization_id, employee.id, policy.id, as_of.year)
    used = (
        db.scalar(
            select(func.coalesce(func.sum(m.LeaveRequest.days), 0)).where(
                m.LeaveRequest.employee_id == employee.id,
                m.LeaveRequest.policy_id == policy.id,
                m.LeaveRequest.status.in_(["PENDING", "APPROVED"]),
                m.LeaveRequest.start_date >= datetime(as_of.year, 1, 1),
                m.LeaveRequest.start_date < datetime(as_of.year + 1, 1, 1),
            )
        )
        or 0
    )
    return {"annual_days": allowance, "used_days": float(used), "remaining_days": remaining_leave_days(allowance, used)}
