from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select, or_

from backend import models as m
from backend import schemas as s
from backend.db import SessionLocal, get_db
from backend.subscription_service import SubscriptionService
from backend.security import company_user, agency_user, current_user, public, require_role, require_permission, super_admin_user, admin_user

router = APIRouter(prefix="/api/billing", tags=["Billing & Subscriptions"])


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
    query = select(m.SubscriptionPlan).where(m.SubscriptionPlan.is_active.is_(True)).order_by(m.SubscriptionPlan.sort_order)
    if entity_type:
        query = query.where(m.SubscriptionPlan.target_entity_type == entity_type)
    plans = db.scalars(query).all()
    return [public(p) for p in plans]


@router.post("/plans", status_code=201)
def create_plan(
    data: s.SubscriptionPlanCreate,
    user=Depends(require_role("super_admin")),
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
    user=Depends(require_role("super_admin")),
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
    user=Depends(require_role("super_admin")),
    db=Depends(get_db),
):
    plan = db.get(m.SubscriptionPlan, plan_id)
    if not plan:
        raise HTTPException(404, "Plan not found")
    plan.is_active = False
    db.commit()
    return {"ok": True}


def _get_subscriber_info(user, db):
    """Get subscriber type and ID based on user's role and context."""
    # Check if user is agency member
    from backend.rbac import user_has_role
    if user_has_role(db, user.id, "agency_user") or user_has_role(db, user.id, "admin") or user_has_role(db, user.id, "super_admin"):
        agency_member = db.scalar(
            select(m.AgencyMember).where(
                m.AgencyMember.user_id == user.id,
                m.AgencyMember.active.is_(True),
            ).order_by(m.AgencyMember.created_at)
        )
        if agency_member:
            return "agency", agency_member.agency_id

    # Check if user belongs to organization
    if user.organization_id:
        org = db.get(m.Organization, user.organization_id)
        if org and org.status == "ACTIVE":
            return "organization", org.id

    # Default to user-level subscription
    return "user", user.id


@router.get("/subscription")
def get_subscription(
    user=Depends(current_user),
    db=Depends(get_db),
):
    import logging
    logger = logging.getLogger(__name__)
    logger.info(f'Getting subscription for user: {user.id}, email: {user.email}')
    subscriber_type, subscriber_id = _get_subscriber_info(user, db)
    logger.info(f'Subscriber: {subscriber_type}, {subscriber_id}')
    status = SubscriptionService.get_subscription_status(db, subscriber_type, subscriber_id)
    logger.info(f'Status: {status}')
    return status


@router.post("/subscription")
def create_subscription(
    data: s.SubscriptionCreate,
    user=Depends(current_user),
    db=Depends(get_db),
):
    subscriber_type, subscriber_id = _get_subscriber_info(user, db)
    
    if not SubscriptionService.validate_subscriber(db, subscriber_type, subscriber_id):
        raise HTTPException(403, f"Cannot create subscription for this {subscriber_type}")

    subscription = SubscriptionService.get_or_create_subscription(
        db, subscriber_type, subscriber_id, data.plan_id
    )
    db.commit()
    return public(subscription)


@router.post("/subscription/cancel")
def cancel_subscription(
    data: s.SubscriptionCancel,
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
        raise HTTPException(404, "No subscription found")
    
    subscription = SubscriptionService.cancel_subscription(db, subscription.id, data.immediate)
    db.commit()
    return public(subscription)


@router.post("/subscription/change-plan")
def change_plan(
    data: s.SubscriptionPlanChange,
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
        raise HTTPException(404, "No subscription found")
    
    subscription = SubscriptionService.change_plan(db, subscription.id, data.new_plan_id, data.prorate)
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
    
    query = select(m.Invoice).where(
        m.Invoice.subscriber_type == subscriber_type,
        m.Invoice.subscriber_id == subscriber_id,
    )
    if status:
        query = query.where(m.Invoice.status == status)
    
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    invoices = db.scalars(query.order_by(m.Invoice.issue_date.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    
    return {"items": [public(i) for i in invoices], "total": total, "page": page, "page_size": page_size}


@router.get("/invoices/{invoice_id}")
def get_invoice(
    invoice_id: str,
    user=Depends(current_user),
    db=Depends(get_db),
):
    subscriber_type, subscriber_id = _get_subscriber_info(user, db)
    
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
    
    payment = m.Payment(
        invoice_id=invoice.id,
        subscription_id=invoice.subscription_id,
        subscriber_type=subscriber_type,
        subscriber_id=subscriber_id,
        amount=data.amount,
        currency=data.currency,
        payment_method=data.payment_method,
        transaction_id=data.transaction_id,
        status="SUCCEEDED",
        paid_at=m.utcnow(),
    )
    db.add(payment)
    
    invoice.status = "PAID"
    invoice.paid_date = m.utcnow()
    
    # Update subscription status
    subscription = db.get(m.Subscription, invoice.subscription_id)
    if subscription and subscription.status == "PAST_DUE":
        subscription.status = "ACTIVE"
    
    db.commit()
    return public(payment)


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
        free_plan = db.scalar(select(m.SubscriptionPlan).where(
            m.SubscriptionPlan.target_entity_type == subscriber_type,
            m.SubscriptionPlan.is_default_for_entity.is_(True),
        ))
        return {"usage": {}, "limits": free_plan.limits if free_plan else {}}
    
    usage = db.scalars(
        select(m.UsageRecord).where(m.UsageRecord.subscription_id == subscription.id)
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
    user=Depends(require_role("admin")),
    db=Depends(get_db),
):
    query = select(m.Subscription)
    if subscriber_type:
        query = query.where(m.Subscription.subscriber_type == subscriber_type)
    if status:
        query = query.where(m.Subscription.status == status)
    
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    subscriptions = db.scalars(query.order_by(m.Subscription.created_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    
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
    user=Depends(require_role("admin")),
    db=Depends(get_db),
):
    subscription = SubscriptionService.change_plan(db, subscription_id, data.new_plan_id, data.prorate)
    db.commit()
    return public(subscription)


@router.post("/admin/subscriptions/{subscription_id}/cancel")
def admin_cancel_subscription(
    subscription_id: str,
    data: s.SubscriptionCancel,
    user=Depends(require_role("admin")),
    db=Depends(get_db),
):
    subscription = SubscriptionService.cancel_subscription(db, subscription_id, data.immediate)
    db.commit()
    return public(subscription)


@router.post("/admin/usage/consume")
def admin_consume_allotment(
    data: s.AdminUsageConsume,
    user=Depends(require_role("admin")),
    db=Depends(get_db),
):
    success = SubscriptionService.consume_allotment(db, data.subscriber_type, data.subscriber_id, data.metric, data.amount)
    if not success:
        raise HTTPException(400, "Insufficient allotment or subscriber not found")
    return {"ok": True, "consumed": data.amount}


# Import SessionLocal for startup
from backend.db import SessionLocal