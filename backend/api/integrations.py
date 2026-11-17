"""Tenant integration registry with encrypted credential storage."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select

from backend import models as m
from backend import schemas as s
from backend.db import get_db
from backend.hr_access import organization_id_for
from backend.security import audit, encrypt, require_organization_permission

router = APIRouter(prefix="/api/integrations", tags=["Integrations"])


def projection(row):
    return {"id": row.id, "provider": row.provider, "status": row.status, "config": row.config, "last_sync_at": row.last_sync_at, "last_error": row.last_error, "credentials_configured": bool(row.encrypted_secret)}


@router.get("")
def connections(user=Depends(require_organization_permission("employees.read")), db=Depends(get_db)):
    organization_id = organization_id_for(user)
    rows = db.scalars(select(m.OrganizationIntegrationConnection).where(m.OrganizationIntegrationConnection.organization_id == organization_id).order_by(m.OrganizationIntegrationConnection.provider)).all()
    return {"items": [projection(row) for row in rows], "total": len(rows), "bounded": True}


@router.post("", status_code=201)
def configure(data: s.IntegrationConnectionInput, user=Depends(require_organization_permission("employees.manage")), db=Depends(get_db)):
    organization_id = organization_id_for(user)
    row = db.scalar(select(m.OrganizationIntegrationConnection).where(m.OrganizationIntegrationConnection.organization_id == organization_id, m.OrganizationIntegrationConnection.provider == data.provider))
    if row is None:
        row = m.OrganizationIntegrationConnection(organization_id=organization_id, provider=data.provider, encrypted_secret=encrypt(data.credentials), config=data.config)
        db.add(row)
    else:
        row.encrypted_secret = encrypt(data.credentials)
        row.config = data.config
        row.status = "CONFIGURED"
        row.last_error = ""
    audit(db, user.id, "integration.configured", row.id, provider=row.provider)
    db.commit()
    db.refresh(row)
    return projection(row)


@router.post("/{connection_id}/disable")
def disable(connection_id: str, user=Depends(require_organization_permission("employees.manage")), db=Depends(get_db)):
    organization_id = organization_id_for(user)
    row = db.scalar(select(m.OrganizationIntegrationConnection).where(m.OrganizationIntegrationConnection.id == connection_id, m.OrganizationIntegrationConnection.organization_id == organization_id))
    if not row:
        raise HTTPException(404, "Integration connection not found")
    row.status = "DISABLED"
    audit(db, user.id, "integration.disabled", row.id, provider=row.provider)
    db.commit()
    db.refresh(row)
    return projection(row)
