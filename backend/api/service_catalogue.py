"""Public service marketplace and entitlement activation endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from backend import models as m
from backend.db import get_db
from backend.rbac import user_has_role, user_has_scoped_permission
from backend.security import audit, current_user, require_permission
from backend.service_catalogue import ACTIVATION_NOTICE, RELATIONSHIP_NOTICE, ActivationInput, service_projection
from backend.subscription_service import SubscriptionService

router = APIRouter(prefix="/api/service-catalog", tags=["Service catalogue"])


def _subscriber_for_user(db, user):
    # Match billing's agency-first context, including role-based agency members.
    agency_actor = user.account_type == "agency" or any(
        user_has_role(db, user.id, role)
        for role in ("agency_user", "agency_admin", "agency_recruiter")
    )
    agency_context = agency_actor or any(user_has_role(db, user.id, role) for role in ("admin", "super_admin"))
    if agency_context:
        agency_id = db.scalar(
            select(m.AgencyMember.agency_id).where(
                m.AgencyMember.user_id == user.id,
                m.AgencyMember.active.is_(True),
                m.AgencyMember.agency_id.is_not(None),
            ).order_by(m.AgencyMember.created_at, m.AgencyMember.id)
        )
        if not agency_id:
            agency_id = db.scalar(select(m.Agency.id).where(m.Agency.owner_user_id == user.id))
        if agency_id:
            return "agency", agency_id
        if agency_actor:
            raise HTTPException(403, "An active agency membership or owned agency is required")
    if user.organization_id:
        return "organization", user.organization_id
    return "user", user.id


def _subscription_for_subscriber(db, subscriber_type, subscriber_id):
    return db.scalar(select(m.Subscription).where(
        m.Subscription.subscriber_type == subscriber_type,
        m.Subscription.subscriber_id == subscriber_id,
    ))


def _subscription_current(subscription):
    now = m.utcnow()
    return bool(
        subscription and subscription.status in {"ACTIVE", "TRIAL"}
        and subscription.current_period_start <= now < subscription.current_period_end
        and (subscription.status != "TRIAL" or not subscription.trial_end or now < subscription.trial_end)
    )


def _activation_blocker(db, user, subscriber_type, subscriber_id, subscription):
    if not user_has_scoped_permission(db, user.id, "catalog.activate", subscriber_type, subscriber_id):
        return 403, "Permission required for this subscriber: catalog.activate"
    if not SubscriptionService.validate_subscriber(db, subscriber_type, subscriber_id):
        return 403, "An active or verified subscriber is required before activating a service"
    if not _subscription_current(subscription):
        return 409, "A current active or trial subscription is required before activating a service"
    return None


def _entitlement_projection(db, row, subscription):
    effective_status = row.status
    if effective_status == "ACTIVE":
        if row.expires_at and row.expires_at <= m.utcnow():
            effective_status = "EXPIRED"
        elif not SubscriptionService.validate_subscriber(db, row.subscriber_type, row.subscriber_id):
            effective_status = "SUBSCRIBER_INACTIVE"
        elif not _subscription_current(subscription):
            effective_status = "SUBSCRIPTION_REQUIRED"
    service = db.get(m.ServiceCatalogueItem, row.service_id)
    if effective_status == "ACTIVE" and (not service or service.status != "ACTIVE"):
        effective_status = "SERVICE_UNAVAILABLE"
    return {
        "id": row.id, "service_id": row.service_id,
        "service_name": service.name if service else row.service_id,
        "service_slug": service.slug if service and service.is_public and service.status == "ACTIVE" else None,
        "status": row.status, "effective_status": effective_status,
        "config": row.config or {}, "activated_at": row.activated_at, "expires_at": row.expires_at,
    }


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
        .where(m.ServiceCatalogueItem.parent_id == parent_id, m.ServiceCatalogueItem.status == "ACTIVE",
               m.ServiceCatalogueItem.is_public.is_(True))
        .order_by(m.ServiceCatalogueItem.sort_order, m.ServiceCatalogueItem.name)
    ).all()
    return [service_projection(row, children=_catalogue_tree(db, row.id)) for row in rows]


def _module_relationships(db, service_id):
    rows = db.scalars(
        select(m.ServiceModuleRelationship)
        .where(
            (m.ServiceModuleRelationship.source_service_id == service_id)
            | (m.ServiceModuleRelationship.target_service_id == service_id),
            m.ServiceModuleRelationship.status == "ACTIVE",
        )
        .order_by(m.ServiceModuleRelationship.relationship_type, m.ServiceModuleRelationship.created_at)
    ).all()
    result = []
    for row in rows:
        related_id = row.target_service_id if row.source_service_id == service_id else row.source_service_id
        related = db.get(m.ServiceCatalogueItem, related_id)
        if not related or related.node_type != "SERVICE" or related.status != "ACTIVE" or not related.is_public:
            continue
        discovery = row.relationship_type == "CONNECTED_TO"
        # Normalize old seeded claims at read time too; deployments need not
        # re-seed to stop treating graph adjacency as verified integration.
        result.append(
            {
                "relationship_type": row.relationship_type,
                "direction": "OUTBOUND" if row.source_service_id == service_id else "INBOUND",
                "semantics": "DISCOVERY_ONLY" if discovery else "DECLARED_DEPENDENCY" if row.relationship_type == "DEPENDS_ON" else "CATALOGUE_RELATIONSHIP",
                "operational_integration_verified": False,
                "rationale": "Related catalogue service." if discovery else "Declared catalogue relationship; execution is not verified.",
                "metadata": {"graph_scope": "catalogue"},
                "service": service_projection(related),
            }
        )
    return result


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
    public_ids = set(db.scalars(select(m.ServiceCatalogueItem.id).where(
        m.ServiceCatalogueItem.node_type == "SERVICE", m.ServiceCatalogueItem.status == "ACTIVE",
        m.ServiceCatalogueItem.is_public.is_(True),
    )))
    counts = dict.fromkeys(public_ids, 0)
    for source, target in db.execute(select(
        m.ServiceModuleRelationship.source_service_id, m.ServiceModuleRelationship.target_service_id,
    ).where(m.ServiceModuleRelationship.status == "ACTIVE")):
        if source in public_ids and target in public_ids:
            counts[source] += 1
            if source != target:
                counts[target] += 1
    return {
        "items": [
            service_projection(row) | {"relationship_count": counts[row.id]}
            for row in rows
        ],
        "total": len(rows),
        "relationship_notice": RELATIONSHIP_NOTICE,
        "activation_notice": ACTIVATION_NOTICE,
    }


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


@router.get("/{slug}/relationships")
def get_service_relationships(slug: str, db=Depends(get_db)):
    row = _public_service(db, slug)
    relationships = _module_relationships(db, row.id)
    return {
        "service": service_projection(row),
        "relationships": relationships,
        "total": len(relationships),
        "relationship_notice": RELATIONSHIP_NOTICE,
    }


@router.get("/{slug}")
def get_service(slug: str, db=Depends(get_db)):
    row = _public_service(db, slug)
    return service_projection(
        row,
        children=_catalogue_tree(db, row.id),
    ) | {"relationships": _module_relationships(db, row.id), "relationship_notice": RELATIONSHIP_NOTICE}


@router.get("/me/entitlements")
def list_my_entitlements(user=Depends(current_user), db=Depends(get_db)):
    subscriber_type, subscriber_id = _subscriber_for_user(db, user)
    subscription = _subscription_for_subscriber(db, subscriber_type, subscriber_id)
    blocker = _activation_blocker(db, user, subscriber_type, subscriber_id, subscription)
    rows = db.scalars(
        select(m.ServiceEntitlement).where(
            m.ServiceEntitlement.subscriber_type == subscriber_type,
            m.ServiceEntitlement.subscriber_id == subscriber_id,
        ).order_by(m.ServiceEntitlement.activated_at.desc(), m.ServiceEntitlement.id)
    ).all()
    return {
        "subscriber_type": subscriber_type,
        "subscriber_id": subscriber_id,
        "can_activate": blocker is None,
        "activation_blocker": blocker[1] if blocker else None,
        "subscription_status": subscription.status if subscription else "NONE",
        "subscription_current": _subscription_current(subscription),
        "activation_notice": ACTIVATION_NOTICE,
        "items": [_entitlement_projection(db, row, subscription) for row in rows],
    }


@router.post("/{service_id}/activate", status_code=201)
def activate_service(
    service_id: str,
    data: ActivationInput | None = None,
    user=Depends(require_permission("catalog.activate")),
    db=Depends(get_db),
):
    service = db.scalar(
        select(m.ServiceCatalogueItem).where(
            m.ServiceCatalogueItem.id == service_id,
            m.ServiceCatalogueItem.node_type == "SERVICE",
            m.ServiceCatalogueItem.status == "ACTIVE",
            m.ServiceCatalogueItem.is_public.is_(True),
        )
    )
    if not service:
        raise HTTPException(404, "Service not found")
    subscriber_type, subscriber_id = _subscriber_for_user(db, user)
    subscription = _subscription_for_subscriber(db, subscriber_type, subscriber_id)
    blocker = _activation_blocker(db, user, subscriber_type, subscriber_id, subscription)
    if blocker:
        raise HTTPException(*blocker)
    existing = db.scalar(
        select(m.ServiceEntitlement).where(
            m.ServiceEntitlement.subscriber_type == subscriber_type,
            m.ServiceEntitlement.subscriber_id == subscriber_id,
            m.ServiceEntitlement.service_id == service.id,
        )
    )
    def response(row, *, idempotent):
        return _entitlement_projection(db, row, subscription) | {
            "service": service_projection(service), "idempotent": idempotent,
            "activation_notice": ACTIVATION_NOTICE,
        }

    if existing and existing.status == "ACTIVE" and (not existing.expires_at or existing.expires_at > m.utcnow()):
        return response(existing, idempotent=True)
    config = data.model_dump(exclude_none=True) if data else {}
    entitlement = existing or m.ServiceEntitlement(
        subscriber_type=subscriber_type,
        subscriber_id=subscriber_id,
        service_id=service.id,
        status="ACTIVE",
        activated_by_user_id=user.id,
    )
    entitlement.status = "ACTIVE"
    entitlement.config = config
    entitlement.activated_by_user_id = user.id
    entitlement.activated_at = m.utcnow()
    entitlement.expires_at = min(
        subscription.current_period_end,
        subscription.trial_end if subscription.status == "TRIAL" and subscription.trial_end else subscription.current_period_end,
    )
    entitlement.audit_metadata = (entitlement.audit_metadata or {}) | {
        "subscription_id": subscription.id, "plan_id": subscription.plan_id,
        "reactivated_by" if existing else "activated_by": user.id,
    }
    # The unique subscriber/service constraint is the final idempotency guard
    # when two clients activate simultaneously.
    try:
        with db.begin_nested():
            db.add(entitlement)
            db.flush()
    except IntegrityError:
        db.rollback()
        concurrent = db.scalar(select(m.ServiceEntitlement).where(
            m.ServiceEntitlement.subscriber_type == subscriber_type,
            m.ServiceEntitlement.subscriber_id == subscriber_id,
            m.ServiceEntitlement.service_id == service_id,
        ))
        if concurrent and _entitlement_projection(db, concurrent, subscription)["effective_status"] == "ACTIVE":
            return response(concurrent, idempotent=True)
        raise HTTPException(409, "Service activation changed concurrently; refresh and retry") from None
    audit(db, user.id, "service.entitlement.reactivated" if existing else "service.entitlement.activated",
          service.id, service_slug=service.slug, subscriber_type=subscriber_type, subscriber_id=subscriber_id,
          subscription_id=subscription.id)
    db.commit()
    return response(entitlement, idempotent=False)


@router.get("/admin/coverage")
def service_catalogue_coverage(user=Depends(require_permission("catalog.read")), db=Depends(get_db)):
    _ = user
    rows = db.scalars(select(m.ServiceCatalogueItem).where(m.ServiceCatalogueItem.node_type == "SERVICE")).all()
    active = [row for row in rows if row.status == "ACTIVE"]
    public = [row for row in active if row.is_public]
    return {
        "relationship_notice": RELATIONSHIP_NOTICE,
        "fully_connected_meaning": "Catalogue discovery graph completeness only; not operational integration coverage.",
        "total_services": len(rows),
        "total_nodes": db.scalar(select(func.count(m.ServiceCatalogueItem.id))) or 0,
        "active_services": len(active),
        "public_services": len(public),
        "services_with_features": sum(bool(row.features) for row in active),
        "services_with_workflows": sum(bool(row.required_workflows) for row in active),
        "services_with_activation_rules": sum(bool(row.activation_rules) for row in active),
        "relationship_count": db.scalar(
            select(func.count(m.ServiceModuleRelationship.id)).where(
                m.ServiceModuleRelationship.status == "ACTIVE"
            )
        )
        or 0,
        "connected_relationship_count": db.scalar(
            select(func.count(m.ServiceModuleRelationship.id)).where(
                m.ServiceModuleRelationship.status == "ACTIVE",
                m.ServiceModuleRelationship.relationship_type == "CONNECTED_TO",
            )
        )
        or 0,
        "fully_connected": bool(active)
        and (db.scalar(
            select(func.count(m.ServiceModuleRelationship.id)).where(
                m.ServiceModuleRelationship.status == "ACTIVE",
                m.ServiceModuleRelationship.relationship_type == "CONNECTED_TO",
            )
        ) or 0)
        == len(active) * max(len(active) - 1, 0),
        "relationship_types": sorted(
            db.scalars(
                select(m.ServiceModuleRelationship.relationship_type)
                .where(m.ServiceModuleRelationship.status == "ACTIVE")
                .distinct()
            ).all()
        ),
        "modules": sorted({row.module_code for row in active}),
    }

