from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select

from backend import models as m
from backend import schemas as s
from backend.db import SessionLocal, get_db
from backend.rbac import can_access_agency, can_access_organization, get_admin_scopes, user_has_role
from backend.security import current_user, public, require_permission, super_admin_user
from backend.subscriber_resolver import resolve_subscriber
from backend.subscription_service import PaymentProviderUnavailable, SubscriptionService

router = APIRouter(prefix="/api/billing", tags=["Billing & Subscriptions"])


def _raise_subscription_error(error: ValueError):
    status = 503 if isinstance(error, PaymentProviderUnavailable) else 422
    raise HTTPException(status, str(error)) from error


def _owns_agency_subscriber(user, db, agency_id: str) -> bool:
    """Authorize the recorded owner for this agency without changing RBAC."""
    return db.scalar(select(m.Agency.id).where(m.Agency.id == agency_id, m.Agency.owner_user_id == user.id)) is not None


def _can_access_subscriber(user, db, subscriber_type: str, subscriber_id: str) -> bool:
    if user_has_role(db, user.id, "super_admin"):
        return True
    if subscriber_type == "organization":
        return can_access_organization(db, user.id, subscriber_id)
    if subscriber_type == "agency":
        return _owns_agency_subscriber(user, db, subscriber_id) or can_access_agency(db, user.id, subscriber_id)
    return subscriber_type == "user" and subscriber_id == user.id


def _require_subscription_management(user, db, subscriber_type: str, subscriber_id: str):
    if not _can_access_subscriber(user, db, subscriber_type, subscriber_id):
        raise HTTPException(404, "Subscription not found")
    if subscriber_type == "organization" and not (
        user_has_role(db, user.id, "company_admin")
        or user_has_role(db, user.id, "admin")
        or user_has_role(db, user.id, "super_admin")
    ):
        raise HTTPException(403, "Company administrator access is required to manage billing")
    if subscriber_type == "agency" and not (
        _owns_agency_subscriber(user, db, subscriber_id)
        or user_has_role(db, user.id, "agency_admin")
        or user_has_role(db, user.id, "admin")
        or user_has_role(db, user.id, "super_admin")
    ):
        raise HTTPException(403, "Agency administrator access is required to manage billing")


def _require_admin_subscription_access(user, db, subscription):
    if not subscription or not _can_access_subscriber(
        user, db, subscription.subscriber_type, subscription.subscriber_id
    ):
        raise HTTPException(404, "Subscription not found")


@router.on_event("startup")
def startup_init_plans():
    with SessionLocal() as db:
        SubscriptionService.initialize_default_plans(db)


@router.get("/plans")
def list_plans(
    entity_type: Optional[str] = Query(None, description="Filter by entity type: organization, agency, user"),
    user=Depends(current_user),
    db=Depends(get_db),
):
    query = (
        select(m.SubscriptionPlan).where(m.SubscriptionPlan.is_active.is_(True)).order_by(m.SubscriptionPlan.sort_order)
    )
    if entity_type:
        query = query.where(m.SubscriptionPlan.target_entity_type == entity_type)
    plans = db.scalars(query).all()
    return [public(p) for p in plans]


@router.post("/plans", status_code=201)
def create_plan(
    data: s.SubscriptionPlanCreate,
    user=Depends(super_admin_user),
    db=Depends(get_db),
):
    plan = m.SubscriptionPlan(**data.model_dump())
    db.add(plan)
    db.commit()
    return public(plan)


@router.put("/plans/{plan_id}")
def update_plan(
    plan_id: str,
    data: s.SubscriptionPlanUpdate,
    user=Depends(super_admin_user),
    db=Depends(get_db),
):
    plan = db.get(m.SubscriptionPlan, plan_id)
    if not plan:
        raise HTTPException(404, "Plan not found")
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(plan, field, value)
    db.commit()
    return public(plan)


@router.delete("/plans/{plan_id}")
def delete_plan(
    plan_id: str,
    user=Depends(super_admin_user),
    db=Depends(get_db),
):
    plan = db.get(m.SubscriptionPlan, plan_id)
    if not plan:
        raise HTTPException(404, "Plan not found")
    plan.is_active = False
    db.commit()
    return {"ok": True}


def _get_subscriber_info(user, db):
    """Use the same subscriber boundary as catalogue activation.

    Active, non-null agency membership wins, followed by agency ownership.
    An agency actor without either cannot fall back to a personal subscription.
    Organisation context is retained even when suspended; validity and billing
    management authorization remain the responsibility of their existing gates.
    """
    return resolve_subscriber(db, user)


@router.get("/subscription")
def get_subscription(
    user=Depends(current_user),
    db=Depends(get_db),
):
    subscriber_type, subscriber_id = _get_subscriber_info(user, db)
    status = SubscriptionService.get_subscription_status(db, subscriber_type, subscriber_id)
    try:
        _require_subscription_management(user, db, subscriber_type, subscriber_id)
        status["can_manage"] = True
    except HTTPException:
        status["can_manage"] = False
    return status


@router.post("/subscription")
def create_subscription(
    data: s.SubscriptionCreate,
    user=Depends(current_user),
    db=Depends(get_db),
):
    subscriber_type, subscriber_id = _get_subscriber_info(user, db)
    _require_subscription_management(user, db, subscriber_type, subscriber_id)

    if not SubscriptionService.validate_subscriber(db, subscriber_type, subscriber_id):
        raise HTTPException(403, f"Cannot create subscription for this {subscriber_type}")

    try:
        subscription = SubscriptionService.get_or_create_subscription(
            db, subscriber_type, subscriber_id, data.plan_id, actor_user_id=user.id
        )
    except ValueError as error:
        _raise_subscription_error(error)
    db.commit()
    return public(subscription)


@router.post("/subscription/cancel")
def cancel_subscription(
    data: s.SubscriptionCancel,
    user=Depends(current_user),
    db=Depends(get_db),
):
    subscriber_type, subscriber_id = _get_subscriber_info(user, db)
    _require_subscription_management(user, db, subscriber_type, subscriber_id)

    subscription = db.scalar(
        select(m.Subscription).where(
            m.Subscription.subscriber_type == subscriber_type,
            m.Subscription.subscriber_id == subscriber_id,
        )
    )
    if not subscription:
        raise HTTPException(404, "No subscription found")

    try:
        subscription = SubscriptionService.cancel_subscription(
            db, subscription.id, data.immediate, actor_user_id=user.id
        )
    except ValueError as error:
        _raise_subscription_error(error)
    db.commit()
    return public(subscription)


@router.post("/subscription/change-plan")
def change_plan(
    data: s.SubscriptionPlanChange,
    user=Depends(current_user),
    db=Depends(get_db),
):
    subscriber_type, subscriber_id = _get_subscriber_info(user, db)
    _require_subscription_management(user, db, subscriber_type, subscriber_id)

    subscription = db.scalar(
        select(m.Subscription).where(
            m.Subscription.subscriber_type == subscriber_type,
            m.Subscription.subscriber_id == subscriber_id,
        )
    )
    if not subscription:
        raise HTTPException(404, "No subscription found")

    try:
        subscription = SubscriptionService.change_plan(
            db, subscription.id, data.new_plan_id, data.prorate, actor_user_id=user.id
        )
    except ValueError as error:
        _raise_subscription_error(error)
    db.commit()
    return public(subscription)


@router.get("/invoices")
def list_invoices(
    status: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user=Depends(current_user),
    db=Depends(get_db),
):
    subscriber_type, subscriber_id = _get_subscriber_info(user, db)
    _require_subscription_management(user, db, subscriber_type, subscriber_id)

    query = select(m.Invoice).where(
        m.Invoice.subscriber_type == subscriber_type,
        m.Invoice.subscriber_id == subscriber_id,
    )
    if status:
        query = query.where(m.Invoice.status == status)

    total = db.scalar(select(func.count()).select_from(query.subquery()))
    invoices = db.scalars(
        query.order_by(m.Invoice.issue_date.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()

    return {"items": [public(i) for i in invoices], "total": total, "page": page, "page_size": page_size}


@router.get("/invoices/{invoice_id}")
def get_invoice(
    invoice_id: str,
    user=Depends(current_user),
    db=Depends(get_db),
):
    subscriber_type, subscriber_id = _get_subscriber_info(user, db)
    _require_subscription_management(user, db, subscriber_type, subscriber_id)

    invoice = db.get(m.Invoice, invoice_id)
    if not invoice or invoice.subscriber_type != subscriber_type or invoice.subscriber_id != subscriber_id:
        raise HTTPException(404, "Invoice not found")

    return public(invoice)


@router.post("/invoices/{invoice_id}/pay")
def pay_invoice(
    invoice_id: str,
    data: s.PaymentCreate,
    user=Depends(current_user),
    db=Depends(get_db),
):
    subscriber_type, subscriber_id = _get_subscriber_info(user, db)

    invoice = db.get(m.Invoice, invoice_id)
    if not invoice or invoice.subscriber_type != subscriber_type or invoice.subscriber_id != subscriber_id:
        raise HTTPException(404, "Invoice not found")

    if invoice.status != "SENT":
        raise HTTPException(409, "Invoice is not payable")
    _require_subscription_management(user, db, subscriber_type, subscriber_id)
    raise HTTPException(
        503,
        "Online payment processing is not configured. The invoice remains unpaid until a verified provider webhook is available.",
    )


@router.get("/usage")
def get_usage(
    user=Depends(current_user),
    db=Depends(get_db),
):
    subscriber_type, subscriber_id = _get_subscriber_info(user, db)

    subscription = db.scalar(
        select(m.Subscription).where(
            m.Subscription.subscriber_type == subscriber_type,
            m.Subscription.subscriber_id == subscriber_id,
        )
    )
    if not subscription:
        free_plan = db.scalar(
            select(m.SubscriptionPlan).where(
                m.SubscriptionPlan.target_entity_type == subscriber_type,
                m.SubscriptionPlan.is_default_for_entity.is_(True),
            )
        )
        return {"usage": {}, "limits": free_plan.limits if free_plan else {}}

    usage = db.scalars(
        select(m.UsageRecord).where(
            m.UsageRecord.subscription_id == subscription.id,
            m.UsageRecord.period == m.utcnow().strftime("%Y-%m"),
        )
    ).all()

    return {
        "usage": {u.metric: {"used": u.used, "limit": u.limit} for u in usage},
    }


# Admin endpoints
@router.get("/admin/subscriptions")
def admin_list_subscriptions(
    subscriber_type: Optional[str] = None,
    status: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user=Depends(require_permission("billing.read")),
    db=Depends(get_db),
):
    query = select(m.Subscription)
    if not user_has_role(db, user.id, "super_admin"):
        scopes = get_admin_scopes(db, user.id)
        organization_ids = {scope.scope_id for scope in scopes if scope.scope_type == "organization"}
        if user.organization_id:
            organization_ids.add(user.organization_id)
        agency_ids = set(
            db.scalars(
                select(m.AgencyMember.agency_id).where(
                    m.AgencyMember.user_id == user.id, m.AgencyMember.active.is_(True)
                )
            ).all()
        )
        agency_ids.update(scope.scope_id for scope in scopes if scope.scope_type == "agency")
        agency_ids.update(db.scalars(select(m.Agency.id).where(m.Agency.owner_user_id == user.id)))
        query = query.where(
            or_(
                (m.Subscription.subscriber_type == "organization") & m.Subscription.subscriber_id.in_(organization_ids),
                (m.Subscription.subscriber_type == "agency") & m.Subscription.subscriber_id.in_(agency_ids),
                (m.Subscription.subscriber_type == "user") & (m.Subscription.subscriber_id == user.id),
            )
        )
    if subscriber_type:
        query = query.where(m.Subscription.subscriber_type == subscriber_type)
    if status:
        query = query.where(m.Subscription.status == status)

    total = db.scalar(select(func.count()).select_from(query.subquery()))
    subscriptions = db.scalars(
        query.order_by(m.Subscription.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()

    return {
        "items": [public(s) for s in subscriptions],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.post("/admin/subscriptions/{subscription_id}/change-plan")
def admin_change_plan(
    subscription_id: str,
    data: s.SubscriptionPlanChange,
    user=Depends(require_permission("billing.manage")),
    db=Depends(get_db),
):
    existing = db.get(m.Subscription, subscription_id)
    _require_admin_subscription_access(user, db, existing)
    try:
        subscription = SubscriptionService.change_plan(
            db, subscription_id, data.new_plan_id, data.prorate, actor_user_id=user.id
        )
    except ValueError as error:
        _raise_subscription_error(error)
    db.commit()
    return public(subscription)


@router.post("/admin/subscriptions/{subscription_id}/cancel")
def admin_cancel_subscription(
    subscription_id: str,
    data: s.SubscriptionCancel,
    user=Depends(require_permission("billing.manage")),
    db=Depends(get_db),
):
    existing = db.get(m.Subscription, subscription_id)
    _require_admin_subscription_access(user, db, existing)
    try:
        subscription = SubscriptionService.cancel_subscription(
            db, subscription_id, data.immediate, actor_user_id=user.id
        )
    except ValueError as error:
        _raise_subscription_error(error)
    db.commit()
    return public(subscription)


@router.post("/admin/usage/consume")
def admin_consume_allotment(
    data: s.AdminUsageConsume,
    user=Depends(require_permission("usage.manage")),
    db=Depends(get_db),
):
    if not _can_access_subscriber(user, db, data.subscriber_type, data.subscriber_id):
        raise HTTPException(404, "Subscriber not found")
    if data.idempotency_key:
        result = SubscriptionService.consume_allotment_idempotent(
            db,
            data.subscriber_type,
            data.subscriber_id,
            data.metric,
            data.amount,
            data.idempotency_key,
            data.source_action,
        )
        if not result["ok"]:
            raise HTTPException(400, "Insufficient allotment or subscriber not found")
        return result
    success = SubscriptionService.consume_allotment(
        db, data.subscriber_type, data.subscriber_id, data.metric, data.amount
    )
    if not success:
        raise HTTPException(400, "Insufficient allotment or subscriber not found")
    return {"ok": True, "consumed": data.amount}


# Import SessionLocal for startup
