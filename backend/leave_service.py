"""Pure leave-policy validation and balance calculations."""

from datetime import datetime, timedelta

from fastapi import HTTPException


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
            1 for offset in range(available_calendar_days)
            if (start_date.date() + timedelta(days=offset)).weekday() < 5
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
