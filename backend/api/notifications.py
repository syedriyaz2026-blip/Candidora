"""User-owned notification endpoints and delivery history."""

import re

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select

from backend import models as m
from backend.db import get_db
from backend.security import current_user, public

router = APIRouter(prefix="/api/notifications", tags=["Notifications"])


class EndpointInput(BaseModel):
    channel: str = Field(pattern="^(SMS|PUSH)$")
    address: str = Field(min_length=8, max_length=500)
    provider: str = Field(default="generic", min_length=1, max_length=40)


@router.get("/endpoints")
def list_endpoints(user=Depends(current_user), db=Depends(get_db)):
    rows = db.scalars(
        select(m.NotificationEndpoint)
        .where(m.NotificationEndpoint.user_id == user.id)
        .order_by(m.NotificationEndpoint.created_at.desc())
    ).all()
    return [public(row) for row in rows]


@router.post("/endpoints", status_code=201)
def add_endpoint(data: EndpointInput, user=Depends(current_user), db=Depends(get_db)):
    address = data.address.strip()
    if data.channel == "SMS" and not re.fullmatch(r"\+[1-9]\d{7,14}", address):
        raise HTTPException(422, "SMS endpoints must use E.164 format")
    if data.channel == "PUSH" and len(address) < 10:
        raise HTTPException(422, "Push endpoint token is too short")
    row = db.scalar(
        select(m.NotificationEndpoint).where(
            m.NotificationEndpoint.user_id == user.id,
            m.NotificationEndpoint.channel == data.channel,
            m.NotificationEndpoint.address == address,
        )
    )
    if row:
        row.active = True
        row.provider = data.provider
    else:
        row = m.NotificationEndpoint(
            user_id=user.id,
            channel=data.channel,
            address=address,
            provider=data.provider,
            active=True,
        )
        db.add(row)
    db.commit()
    db.refresh(row)
    return public(row)


@router.delete("/endpoints/{endpoint_id}")
def remove_endpoint(endpoint_id: str, user=Depends(current_user), db=Depends(get_db)):
    row = db.scalar(
        select(m.NotificationEndpoint).where(
            m.NotificationEndpoint.id == endpoint_id,
            m.NotificationEndpoint.user_id == user.id,
        )
    )
    if not row:
        raise HTTPException(404, "Notification endpoint not found")
    row.active = False
    db.commit()
    return {"ok": True}


@router.get("/deliveries")
def list_deliveries(
    status: str | None = Query(default=None),
    user=Depends(current_user),
    db=Depends(get_db),
):
    query = (
        select(m.NotificationDelivery)
        .join(m.Notification, m.Notification.id == m.NotificationDelivery.notification_id)
        .where(m.Notification.user_id == user.id)
        .order_by(m.NotificationDelivery.created_at.desc())
        .limit(100)
    )
    if status:
        query = query.where(m.NotificationDelivery.status == status.upper())
    return [public(row) for row in db.scalars(query).all()]
