"""Public service marketplace and entitlement activation endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select

from backend import models as m
from backend.db import get_db
from backend.security import audit, current_user, require_permission
from backend.service_catalogue import service_projection

router = APIRouter(prefix="/api/service-catalog", tags=["Service catalogue"])


def _subscriber_for_user(db, user):
    if user.organization_id:
        return "organization", user.organization_id
    if user.account_type == "agency":
        agency_id = db.scalar(
            select(m.AgencyMember.agency_id).where(
                m.AgencyMember.user_id == user.id,
                m.AgencyMember.active.is_(True),
                m.AgencyMember.agency_id.is_not(None),
            )
        )
        if not agency_id:
            agency_id = db.scalar(select(m.Agency.id).where(m.Agency.owner_user_id == user.id))
        if agency_id:
            return "agency", agency_id
    return "user", user.id


def _public_service(db, slug):
    row = db.scalar(
        select(m.ServiceCatalogueItem).where(
            m.ServiceCatalogueItem.slug == slug,
            m.ServiceCatalogueItem.node_type == "SERVICE",
            m.ServiceCatalogueItem.status == "ACTIVE",
            m.ServiceCatalogueItem.is_public.is_(True),
        )
    )
    if not row:
        raise HTTPException(404, "Service not found")
    return row


def _catalogue_tree(db, parent_id):
    rows = db.scalars(
        select(m.ServiceCatalogueItem)
        .where(m.ServiceCatalogueItem.parent_id == parent_id, m.ServiceCatalogueItem.status == "ACTIVE")
        .order_by(m.ServiceCatalogueItem.sort_order, m.ServiceCatalogueItem.name)
    ).all()
    return [service_projection(row, children=_catalogue_tree(db, row.id)) for row in rows]


@router.get("")
def list_service_catalogue(
    q: str = Query(default="", max_length=160),
    module: str | None = Query(default=None, max_length=12),
    db=Depends(get_db),
):
    statement = select(m.ServiceCatalogueItem).where(
        m.ServiceCatalogueItem.node_type == "SERVICE",
        m.ServiceCatalogueItem.status == "ACTIVE",
        m.ServiceCatalogueItem.is_public.is_(True),
    )
    if isinstance(module, str) and module:
        statement = statement.where(m.ServiceCatalogueItem.module_code == module.upper())
    if isinstance(q, str) and q.strip():
        value = f"%{q.strip()}%"
        statement = statement.where(
            m.ServiceCatalogueItem.name.ilike(value) | m.ServiceCatalogueItem.description.ilike(value)
        )
    rows = db.scalars(statement.order_by(m.ServiceCatalogueItem.sort_order, m.ServiceCatalogueItem.name)).all()
    return {"items": [service_projection(row) for row in rows], "total": len(rows)}


@router.get("/categories")
def list_service_categories(db=Depends(get_db)):
    rows = db.scalars(
        select(m.ServiceCatalogueItem)
        .where(
            m.ServiceCatalogueItem.node_type == "CATEGORY",
            m.ServiceCatalogueItem.status == "ACTIVE",
            m.ServiceCatalogueItem.is_public.is_(True),
        )
        .order_by(m.ServiceCatalogueItem.sort_order)
    ).all()
    return {"items": [service_projection(row) for row in rows], "total": len(rows)}


@router.get("/{slug}")
def get_service(slug: str, db=Depends(get_db)):
    row = _public_service(db, slug)
    return service_projection(row, children=_catalogue_tree(db, row.id))


@router.get("/me/entitlements")
def list_my_entitlements(user=Depends(current_user), db=Depends(get_db)):
    subscriber_type, subscriber_id = _subscriber_for_user(db, user)
    rows = db.scalars(
        select(m.ServiceEntitlement).where(
            m.ServiceEntitlement.subscriber_type == subscriber_type,
            m.ServiceEntitlement.subscriber_id == subscriber_id,
            m.ServiceEntitlement.status == "ACTIVE",
        )
    ).all()
    return {
        "subscriber_type": subscriber_type,
        "subscriber_id": subscriber_id,
        "items": [
            {
                "id": row.id,
                "service_id": row.service_id,
                "status": row.status,
                "config": row.config or {},
                "activated_at": row.activated_at,
                "expires_at": row.expires_at,
            }
            for row in rows
        ],
    }


@router.post("/{service_id}/activate", status_code=201)
def activate_service(
    service_id: str,
    data: dict | None = None,
    user=Depends(require_permission("catalog.activate")),
    db=Depends(get_db),
):
    service = db.scalar(
        select(m.ServiceCatalogueItem).where(
            m.ServiceCatalogueItem.id == service_id,
            m.ServiceCatalogueItem.node_type == "SERVICE",
            m.ServiceCatalogueItem.status == "ACTIVE",
        )
    )
    if not service:
        raise HTTPException(404, "Service not found")
    subscriber_type, subscriber_id = _subscriber_for_user(db, user)
    subscription = db.scalar(
        select(m.Subscription).where(
            m.Subscription.subscriber_type == subscriber_type,
            m.Subscription.subscriber_id == subscriber_id,
            m.Subscription.status.in_(["ACTIVE", "TRIAL"]),
        )
    )
    if not subscription:
        raise HTTPException(409, "An active subscription is required before activating a service")
    existing = db.scalar(
        select(m.ServiceEntitlement).where(
            m.ServiceEntitlement.subscriber_type == subscriber_type,
            m.ServiceEntitlement.subscriber_id == subscriber_id,
            m.ServiceEntitlement.service_id == service.id,
        )
    )
    if existing:
        if existing.status != "ACTIVE":
            existing.status = "ACTIVE"
            existing.audit_metadata = {"reactivated_by": user.id}
            db.commit()
        return {"id": existing.id, "status": existing.status, "service": service_projection(service), "idempotent": True}
    config = data if isinstance(data, dict) else {}
    entitlement = m.ServiceEntitlement(
        subscriber_type=subscriber_type,
        subscriber_id=subscriber_id,
        service_id=service.id,
        status="ACTIVE",
        config=config,
        activated_by_user_id=user.id,
        audit_metadata={"subscription_id": subscription.id, "plan_id": subscription.plan_id},
    )
    db.add(entitlement)
    db.flush()
    audit(db, user.id, "service.entitlement.activated", service.id, service_slug=service.slug, subscriber_type=subscriber_type)
    db.commit()
    return {"id": entitlement.id, "status": entitlement.status, "service": service_projection(service), "idempotent": False}


@router.get("/admin/coverage")
def service_catalogue_coverage(user=Depends(require_permission("catalog.read")), db=Depends(get_db)):
    _ = user
    rows = db.scalars(select(m.ServiceCatalogueItem).where(m.ServiceCatalogueItem.node_type == "SERVICE")).all()
    active = [row for row in rows if row.status == "ACTIVE"]
    public = [row for row in active if row.is_public]
    return {
        "total_services": len(rows),
        "total_nodes": db.scalar(select(func.count(m.ServiceCatalogueItem.id))) or 0,
        "active_services": len(active),
        "public_services": len(public),
        "services_with_features": sum(bool(row.features) for row in active),
        "services_with_workflows": sum(bool(row.required_workflows) for row in active),
        "services_with_activation_rules": sum(bool(row.activation_rules) for row in active),
        "modules": sorted({row.module_code for row in active}),
    }

