"""Billing and catalogue must select the same subscriber without widening access."""

from datetime import timedelta

import pytest
from sqlalchemy import func, select

from backend import models as m
from backend.api.billing import _get_subscriber_info
from backend.api.service_catalogue import _subscriber_for_user
from backend.rbac import assign_role_to_user, can_access_agency, get_user_permissions


def agency_for(db, suffix, owner_id=None):
    if owner_id is None:
        owner = m.User(email=f"{suffix}@scope.example", name="Other owner", password_hash="unused-test-hash")
        db.add(owner)
        db.flush()
        owner_id = owner.id
    agency = m.Agency(owner_user_id=owner_id, name=suffix, status="VERIFIED")
    db.add(agency)
    db.flush()
    return agency


def subscription_for(db, subscriber_type, subscriber_id):
    plan = m.SubscriptionPlan(
        name=f"scope_{subscriber_type}_{subscriber_id}", display_name="Scope test", target_entity_type=subscriber_type
    )
    db.add(plan)
    db.flush()
    subscription = m.Subscription(
        subscriber_type=subscriber_type,
        subscriber_id=subscriber_id,
        plan_id=plan.id,
        status="ACTIVE",
        current_period_start=m.utcnow() - timedelta(days=1),
        current_period_end=m.utcnow() + timedelta(days=30),
    )
    db.add(subscription)
    db.flush()
    return subscription


def assert_scope(db, actor, expected):
    assert _get_subscriber_info(actor, db) == expected
    assert _subscriber_for_user(db, actor) == expected


def security_state(db, actor):
    """Capture grants and memberships, including updates to existing rows."""
    db.expire_all()
    return (
        actor.primary_role_id,
        get_user_permissions(db, actor.id),
        list(
            db.execute(
                select(
                    m.UserRole.id, m.UserRole.role_id, m.UserRole.scope_type, m.UserRole.scope_id, m.UserRole.is_primary
                )
                .where(m.UserRole.user_id == actor.id)
                .order_by(m.UserRole.id)
            )
        ),
        list(
            db.execute(
                select(
                    m.AgencyMember.id,
                    m.AgencyMember.agency_id,
                    m.AgencyMember.active,
                    m.AgencyMember.role,
                    m.AgencyMember.role_id,
                )
                .where(m.AgencyMember.user_id == actor.id)
                .order_by(m.AgencyMember.id)
            )
        ),
        list(
            db.execute(
                select(m.AdminScope.id, m.AdminScope.scope_type, m.AdminScope.scope_id)
                .where(m.AdminScope.admin_user_id == actor.id)
                .order_by(m.AdminScope.id)
            )
        ),
    )


def invoice_for(db, subscription):
    now = m.utcnow()
    invoice = m.Invoice(
        subscription_id=subscription.id,
        subscriber_type=subscription.subscriber_type,
        subscriber_id=subscription.subscriber_id,
        invoice_number=f"SCOPE-{subscription.id}",
        status="SENT",
        amount=100,
        total_amount=100,
        issue_date=now,
        due_date=now + timedelta(days=7),
        period_start=subscription.current_period_start,
        period_end=subscription.current_period_end,
    )
    db.add(invoice)
    db.flush()
    return invoice


@pytest.mark.parametrize("role", [None, "agency_admin"])
@pytest.mark.parametrize("orphan_membership", [False, True])
def test_owner_without_membership_reads_owned_agency_subscription(client, db, user, orphan_membership, role):
    actor = db.get(m.User, user["id"])
    actor.account_type = "agency"
    if role:
        assign_role_to_user(db, actor.id, role, is_primary=True)
    agency = agency_for(db, "owned", actor.id)
    if orphan_membership:
        db.add(m.AgencyMember(user_id=actor.id, agency_id=None, active=True))
    owned_subscription = subscription_for(db, "agency", agency.id)
    subscription_for(db, "user", actor.id)
    db.commit()

    membership_count = db.scalar(select(func.count(m.AgencyMember.id)))
    before = security_state(db, actor)
    assert_scope(db, actor, ("agency", agency.id))
    response = client.get("/api/billing/subscription")
    assert response.status_code == 200, response.text
    assert response.json()["subscriber_type"] == "agency"
    assert response.json()["subscription_id"] == owned_subscription.id
    assert response.json()["can_manage"] is True
    assert client.get("/api/service-catalog/me/entitlements").json()["subscriber_id"] == agency.id
    assert db.scalar(select(func.count(m.AgencyMember.id))) == membership_count
    assert security_state(db, actor) == before
    # Ownership is a billing-local authorization, not a shared RBAC change.
    assert can_access_agency(db, actor.id, agency.id) is False


def test_active_membership_precedes_ownership_and_organization_and_ignores_null_rows(client, db, user):
    actor = db.get(m.User, user["id"])
    # Role-based agency actors can retain a candidate account_type.
    assign_role_to_user(db, actor.id, "agency_admin", is_primary=True)
    org = m.Organization(name="Own organisation", normalized_name="own-organisation")
    db.add(org)
    db.flush()
    actor.organization_id = org.id
    owned = agency_for(db, "owned", actor.id)
    first = agency_for(db, "first-member")
    later = agency_for(db, "later-member")
    inactive = agency_for(db, "inactive-member")
    now = m.utcnow()
    db.add_all(
        [
            m.AgencyMember(user_id=actor.id, agency_id=None, active=True, created_at=now - timedelta(days=4)),
            m.AgencyMember(user_id=actor.id, agency_id=inactive.id, active=False, created_at=now - timedelta(days=3)),
            m.AgencyMember(user_id=actor.id, agency_id=later.id, active=True, created_at=now - timedelta(days=1)),
            m.AgencyMember(user_id=actor.id, agency_id=first.id, active=True, created_at=now - timedelta(days=2)),
        ]
    )
    chosen = subscription_for(db, "agency", first.id)
    subscription_for(db, "agency", owned.id)
    subscription_for(db, "organization", org.id)
    db.commit()

    assert_scope(db, actor, ("agency", first.id))
    assert client.get("/api/billing/subscription").json()["subscription_id"] == chosen.id
    assert client.get("/api/service-catalog/me/entitlements").json()["subscriber_id"] == first.id


@pytest.mark.parametrize("account_type", ["agency", "candidate"])
@pytest.mark.parametrize("membership_kind", ["missing", "null", "inactive"])
def test_agency_actor_without_valid_scope_cannot_fall_back_to_personal_billing(
    client,
    db,
    user,
    account_type,
    membership_kind,
):
    actor = db.get(m.User, user["id"])
    actor.account_type = account_type
    assign_role_to_user(db, actor.id, "agency_recruiter", is_primary=True)
    if membership_kind == "null":
        db.add(m.AgencyMember(user_id=actor.id, agency_id=None, active=True))
    elif membership_kind == "inactive":
        other = agency_for(db, "revoked")
        db.add(m.AgencyMember(user_id=actor.id, agency_id=other.id, active=False))
    personal = subscription_for(db, "user", actor.id)
    db.commit()

    for path in (
        "/api/billing/subscription",
        "/api/billing/usage",
        "/api/billing/invoices",
        "/api/service-catalog/me/entitlements",
    ):
        response = client.get(path)
        assert response.status_code == 403, response.text
        assert "active agency membership or owned agency" in response.json()["detail"]
    assert client.post("/api/billing/subscription/cancel", json={"immediate": True}).status_code == 403
    db.refresh(personal)
    assert personal.status == "ACTIVE"


@pytest.mark.parametrize("status", ["ACTIVE", "SUSPENDED"])
def test_organization_scope_does_not_fall_back_to_personal_subscription(client, db, user, status):
    actor = db.get(m.User, user["id"])
    org = m.Organization(name="Organisation", normalized_name="organisation", status=status)
    db.add(org)
    db.flush()
    actor.organization_id = org.id
    assign_role_to_user(db, actor.id, "company_admin", is_primary=True)
    organization_subscription = subscription_for(db, "organization", org.id)
    subscription_for(db, "user", actor.id)
    db.commit()

    assert_scope(db, actor, ("organization", org.id))
    assert client.get("/api/billing/subscription").json()["subscription_id"] == organization_subscription.id
    assert client.get("/api/service-catalog/me/entitlements").json()["subscriber_id"] == org.id


def test_candidate_and_platform_admin_without_agency_scope_keep_personal_subscription(client, db, user):
    actor = db.get(m.User, user["id"])
    personal = subscription_for(db, "user", actor.id)
    db.commit()
    assert_scope(db, actor, ("user", actor.id))
    assert client.get("/api/billing/subscription").json()["subscription_id"] == personal.id
    assign_role_to_user(db, actor.id, "admin", is_primary=True)
    db.commit()
    assert_scope(db, actor, ("user", actor.id))


@pytest.mark.parametrize("owns_another_agency", [False, True])
def test_selecting_agency_scope_does_not_grant_recruiter_billing_management(client, db, user, owns_another_agency):
    actor = db.get(m.User, user["id"])
    assign_role_to_user(db, actor.id, "agency_recruiter", is_primary=True)
    agency = agency_for(db, "member-only")
    db.add(m.AgencyMember(user_id=actor.id, agency_id=agency.id, role="RECRUITER"))
    subscription = subscription_for(db, "agency", agency.id)
    invoice = invoice_for(db, subscription)
    if owns_another_agency:
        owned = agency_for(db, "owned-but-not-selected", actor.id)
        subscription_for(db, "agency", owned.id)
    db.commit()

    before = security_state(db, actor)
    assert_scope(db, actor, ("agency", agency.id))
    response = client.get("/api/billing/subscription")
    assert response.status_code == 200
    assert response.json()["subscription_id"] == subscription.id
    assert response.json()["can_manage"] is False
    assert client.get("/api/billing/invoices").status_code == 403
    assert client.get(f"/api/billing/invoices/{invoice.id}").status_code == 403
    assert (
        client.post(
            f"/api/billing/invoices/{invoice.id}/pay", json={"amount": 100, "payment_method": "test"}
        ).status_code
        == 403
    )
    assert client.post("/api/billing/subscription", json={"plan_id": subscription.plan_id}).status_code == 403
    assert (
        client.post("/api/billing/subscription/change-plan", json={"new_plan_id": subscription.plan_id}).status_code
        == 403
    )
    assert client.post("/api/billing/subscription/cancel", json={"immediate": True}).status_code == 403
    db.refresh(subscription)
    assert subscription.status == "ACTIVE"
    assert subscription.cancel_at_period_end is False
    assert client.get("/api/service-catalog/me/entitlements").json()["subscriber_id"] == agency.id
    assert security_state(db, actor) == before


@pytest.mark.parametrize("role", [None, "agency_admin"])
def test_owned_agency_invoices_usage_and_catalogue_share_one_subscriber(client, db, user, role):
    actor = db.get(m.User, user["id"])
    actor.account_type = "agency"
    if role:
        assign_role_to_user(db, actor.id, role, is_primary=True)
    owned = agency_for(db, "owned", actor.id)
    foreign = agency_for(db, "foreign")
    selected = subscription_for(db, "agency", owned.id)
    others = [subscription_for(db, "agency", foreign.id), subscription_for(db, "user", actor.id)]
    own_invoice = invoice_for(db, selected)
    other_invoices = [invoice_for(db, subscription) for subscription in others]
    service = m.ServiceCatalogueItem(name="Billing scope", slug="billing-scope", module_code="M18")
    db.add(service)
    db.flush()
    entitlements = []
    for index, subscription in enumerate([selected, *others]):
        entitlement = m.ServiceEntitlement(
            subscriber_type=subscription.subscriber_type,
            subscriber_id=subscription.subscriber_id,
            service_id=service.id,
            activated_by_user_id=actor.id,
        )
        entitlements.append(entitlement)
        db.add(entitlement)
        db.add(
            m.UsageRecord(
                subscription_id=subscription.id,
                subscriber_type=subscription.subscriber_type,
                subscriber_id=subscription.subscriber_id,
                metric="jobs",
                period=m.utcnow().strftime("%Y-%m"),
                used=index + 1,
                limit=10,
            )
        )
    db.commit()
    before = security_state(db, actor)

    state = client.get("/api/billing/subscription").json()
    assert state["can_manage"] is True
    assert state["subscription_id"] == selected.id
    invoices = client.get("/api/billing/invoices")
    assert invoices.status_code == 200, invoices.text
    assert invoices.json()["total"] == 1
    assert [row["id"] for row in invoices.json()["items"]] == [own_invoice.id]
    assert client.get(f"/api/billing/invoices/{own_invoice.id}").status_code == 200
    for invoice in other_invoices:
        assert client.get(f"/api/billing/invoices/{invoice.id}").status_code == 404
        assert (
            client.post(
                f"/api/billing/invoices/{invoice.id}/pay", json={"amount": 100, "payment_method": "test"}
            ).status_code
            == 404
        )
    assert client.get("/api/billing/usage").json()["usage"] == {"jobs": {"used": 1, "limit": 10}}
    catalogue = client.get("/api/service-catalog/me/entitlements").json()
    assert catalogue["subscriber_type"] == "agency"
    assert catalogue["subscriber_id"] == owned.id
    assert [row["id"] for row in catalogue["items"]] == [entitlements[0].id]
    # Billing ownership must not grant catalogue activation or platform permissions.
    activation = client.post(f"/api/service-catalog/{service.id}/activate", json={})
    assert activation.status_code == (201 if role else 403), activation.text
    assert client.get("/api/billing/admin/subscriptions").status_code == 403
    assert (
        client.post(f"/api/billing/admin/subscriptions/{selected.id}/cancel", json={"immediate": True}).status_code
        == 403
    )
    payment = client.post(f"/api/billing/invoices/{own_invoice.id}/pay", json={"amount": 100, "payment_method": "test"})
    assert payment.status_code == 503, payment.text
    db.refresh(own_invoice)
    assert own_invoice.status == "SENT"
    assert db.scalar(select(func.count(m.Payment.id))) == 0
    assert security_state(db, actor) == before


@pytest.mark.parametrize("immediate", [False, True])
def test_owner_without_membership_can_create_change_and_cancel_only_owned_subscription(client, db, user, immediate):
    actor = db.get(m.User, user["id"])
    actor.account_type = "agency"
    owned = agency_for(db, "owned", actor.id)
    foreign = agency_for(db, "foreign")
    others = [subscription_for(db, "agency", foreign.id), subscription_for(db, "user", actor.id)]
    plans = [
        m.SubscriptionPlan(name=name, display_name=name, target_entity_type="agency", price_monthly=price)
        for name, price in [("owner-free", 0), ("owner-alternate", 0), ("owner-paid", 100)]
    ]
    db.add_all(plans)
    db.commit()
    before = security_state(db, actor)
    state = client.get("/api/billing/subscription").json()
    assert state["has_subscription"] is False
    assert state["can_manage"] is True
    assert state["subscriber_type"] == "agency"
    assert client.post("/api/billing/subscription", json={"plan_id": others[1].plan_id}).status_code == 422
    assert client.post("/api/billing/subscription", json={"plan_id": plans[2].id}).status_code == 503
    assert db.scalar(select(m.Subscription).where(m.Subscription.subscriber_id == owned.id)) is None

    created = client.post("/api/billing/subscription", json={"plan_id": plans[0].id})
    assert created.status_code == 200, created.text
    assert created.json()["subscriber_type"] == "agency"
    assert created.json()["subscriber_id"] == owned.id
    subscription_id = created.json()["id"]
    assert client.post("/api/billing/subscription/change-plan", json={"new_plan_id": plans[2].id}).status_code == 503
    assert (
        client.post("/api/billing/subscription/change-plan", json={"new_plan_id": others[1].plan_id}).status_code == 422
    )
    db.expire_all()
    assert db.get(m.Subscription, subscription_id).plan_id == plans[0].id
    changed = client.post("/api/billing/subscription/change-plan", json={"new_plan_id": plans[1].id})
    assert changed.status_code == 200, changed.text
    assert changed.json()["id"] == subscription_id
    assert changed.json()["plan_id"] == plans[1].id
    cancelled = client.post("/api/billing/subscription/cancel", json={"immediate": immediate})
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["id"] == subscription_id
    assert cancelled.json()["status"] == ("CANCELLED" if immediate else "ACTIVE")
    assert cancelled.json()["cancel_at_period_end"] is (not immediate)
    db.expire_all()
    for subscription in others:
        assert subscription.status == "ACTIVE"
        assert subscription.cancel_at_period_end is False
        assert subscription.cancelled_at is None
    assert db.scalar(select(func.count(m.Subscription.id))) == 3
    assert security_state(db, actor) == before


def test_admin_owned_agency_list_and_mutations_keep_exact_tenant_boundary(client, db, user):
    actor = db.get(m.User, user["id"])
    actor.account_type = "agency"
    assign_role_to_user(db, actor.id, "billing_admin", is_primary=True)
    owned = agency_for(db, "owned", actor.id)
    foreign = agency_for(db, "foreign")
    selected = subscription_for(db, "agency", owned.id)
    other = subscription_for(db, "agency", foreign.id)
    db.commit()
    before = security_state(db, actor)

    response = client.get("/api/billing/admin/subscriptions")
    assert response.status_code == 200, response.text
    assert [row["id"] for row in response.json()["items"]] == [selected.id]
    for subscription, expected in [(other, 404), (selected, 200)]:
        response = client.post(
            f"/api/billing/admin/subscriptions/{subscription.id}/change-plan", json={"new_plan_id": selected.plan_id}
        )
        assert response.status_code == expected, response.text
        response = client.post(f"/api/billing/admin/subscriptions/{subscription.id}/cancel", json={"immediate": False})
        assert response.status_code == expected, response.text
    db.refresh(other)
    assert other.status == "ACTIVE"
    assert other.cancel_at_period_end is False
    assert security_state(db, actor) == before


def test_former_owner_loses_billing_access_without_membership(client, db, user):
    actor = db.get(m.User, user["id"])
    actor.account_type = "agency"
    owned = agency_for(db, "owned", actor.id)
    subscription = subscription_for(db, "agency", owned.id)
    invoice = invoice_for(db, subscription)
    db.commit()
    assert client.get("/api/billing/subscription").json()["can_manage"] is True

    successor = m.User(email="successor@scope.example", name="Successor", password_hash="unused-test-hash")
    db.add(successor)
    db.flush()
    owned.owner_user_id = successor.id
    db.commit()
    for path in (
        "/api/billing/subscription",
        "/api/billing/invoices",
        f"/api/billing/invoices/{invoice.id}",
        "/api/service-catalog/me/entitlements",
    ):
        assert client.get(path).status_code == 403
    assert (
        client.post("/api/billing/subscription/change-plan", json={"new_plan_id": subscription.plan_id}).status_code
        == 403
    )
    assert client.post("/api/billing/subscription/cancel", json={"immediate": True}).status_code == 403
    db.refresh(subscription)
    assert subscription.status == "ACTIVE"
