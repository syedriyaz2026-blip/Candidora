"""Pure performance-management policy helpers."""

from datetime import datetime

from fastapi import HTTPException


def validate_performance_cycle(starts_at: datetime, ends_at: datetime) -> None:
    if ends_at <= starts_at:
        raise HTTPException(422, "Performance cycle end must be after its start")
