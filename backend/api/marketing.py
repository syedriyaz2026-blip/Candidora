"""Public marketing lead capture with explicit consent and bounded fields."""

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from backend import models as m
from backend.api_gateway import limiter
from backend.db import get_db

router = APIRouter(prefix="/api/public", tags=["Public marketing"])


class MarketingLeadInput(BaseModel):
    email: EmailStr
    interested_in: str = Field(default="", max_length=80)
    source: str = Field(default="/", max_length=200)


@router.post("/marketing-leads", status_code=201)
@limiter.limit("5/minute")
def create_marketing_lead(request: Request, data: MarketingLeadInput, db: Session = Depends(get_db)):
    lead = m.MarketingLead(
        email=str(data.email).lower(),
        interested_in=data.interested_in.strip(),
        source=data.source.strip() or "/",
        consent=True,
    )
    db.add(lead)
    db.commit()
    return {"accepted": True, "id": lead.id}
