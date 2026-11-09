"""Public marketing lead capture with explicit consent and bounded fields."""

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from backend import models as m
from backend import schemas as s
from backend.api_gateway import limiter
from backend.db import get_db

router = APIRouter(prefix="/api/public", tags=["Public marketing"])


@router.post("/marketing-leads", status_code=201)
@limiter.limit("5/minute")
def create_marketing_lead(request: Request, data: s.MarketingLeadCreate, db: Session = Depends(get_db)):
    # Honeypot submissions are acknowledged without creating a record, so bots
    # cannot use the endpoint as a CRM pollution or enumeration primitive.
    if data.website.strip():
        return {"accepted": True, "id": None, "duplicate": False}
    if not data.consent:
        raise HTTPException(422, "Marketing consent is required")
    lead = m.MarketingLead(
        email=str(data.email).lower(),
        name=data.name,
        phone=data.phone,
        company_name=data.company_name,
        job_title=data.job_title,
        lead_type=data.lead_type,
        interested_in=data.interested_in.strip(),
        source=data.source.strip() or "/",
        campaign=data.campaign.strip(),
        landing_path=data.landing_path.strip() or "/",
        message=data.message,
        consent=True,
        consent_version=data.consent_version,
        status="NEW",
    )
    db.add(lead)
    db.flush()
    db.add(
        m.MarketingLeadActivity(
            lead_id=lead.id,
            activity_type="STATUS_CHANGE",
            note="Lead captured from the public website",
            metadata_json={"source": lead.source, "landing_path": lead.landing_path},
        )
    )
    db.commit()
    return {"accepted": True, "id": lead.id}
