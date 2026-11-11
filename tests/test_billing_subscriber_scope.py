"""Billing and catalogue must select the same subscriber without widening access."""

from datetime import timedelta

import pytest
from sqlalchemy import func, select

from backend import models as m
from backend.api.billing import _get_subscriber_info
from backend.api.service_catalogue import _subscriber_for_user
from backend.rbac import assign_role_to_user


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
    plan = m.SubscriptionPlan(name=f"scope_{subscriber_type}_{subscriber_id}", display_name="Scope test",
                              target_entity_type=subscriber_type)
    db.add(plan)
    db.flush()
    subscription = m.Subscription(subscriber_type=subscriber_type, subscriber_id=subscriber_id,
        plan_id=plan.id, status="ACTIVE", current_period_start=m.utcnow() - timedelta(days=1),
        current_period_end=m.utcnow() + timedelta(days=30))
    db.add(subscription)
    db.flush()
    return subscription


def assert_scope(db, actor, expected):
    assert _get_subscriber_info(actor, db) == expected
    assert _subscriber_for_user(db, actor) == expected


@pytest.mark.parametrize("orphan_membership", [False, True])
def test_owner_without_membership_reads_owned_agency_subscription(client, db, user, orphan_membership):
    actor = db.get(m.User, user["id"])
    actor.account_type = "agency"
    assign_role_to_user(db, actor.id, "agency_admin", is_primary=True)
    agency = agency_for(db, "owned", actor.id)
    if orphan_membership:
        db.add(m.AgencyMember(user_id=actor.id, agency_id=None, active=True))
    owned_subscription = subscription_for(db, "agency", agency.id)
    subscription_for(db, "user", actor.id)
    db.commit()

    membership_count = db.scalar(select(func.count(m.AgencyMember.id)))
    assert_scope(db, actor, ("agency", agency.id))
    response = client.get("/api/billing/subscription")
    assert response.status_code == 200, response.text
    assert response.json()["subscriber_type"] == "agency"
    assert response.json()["subscription_id"] == owned_subscription.id
    assert isinstance(response.json()["can_manage"], bool)
    assert client.get("/api/service-catalog/me/entitlements").json()["subscriber_id"] == agency.id
    assert db.scalar(select(func.count(m.AgencyMember.id))) == membership_count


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
    db.add_all([
        m.AgencyMember(user_id=actor.id, agency_id=None, active=True, created_at=now - timedelta(days=4)),
        m.AgencyMember(user_id=actor.id, agency_id=inactive.id, active=False, created_at=now - timedelta(days=3)),
        m.AgencyMember(user_id=actor.id, agency_id=later.id, active=True, created_at=now - timedelta(days=1)),
        m.AgencyMember(user_id=actor.id, agency_id=first.id, active=True, created_at=now - timedelta(days=2)),
    ])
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
    client, db, user, account_type, membership_kind,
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

    for path in ("/api/billing/subscription", "/api/billing/usage", "/api/billing/invoices",
                 "/api/service-catalog/me/entitlements"):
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


def test_selecting_agency_scope_does_not_grant_recruiter_billing_management(client, db, user):
    actor = db.get(m.User, user["id"])
    assign_role_to_user(db, actor.id, "agency_recruiter", is_primary=True)
    agency = agency_for(db, "member-only")
    db.add(m.AgencyMember(user_id=actor.id, agency_id=agency.id, role="RECRUITER"))
    subscription = subscription_for(db, "agency", agency.id)
    db.commit()

    assert_scope(db, actor, ("agency", agency.id))
    response = client.get("/api/billing/subscription")
    assert response.status_code == 200
    assert response.json()["subscription_id"] == subscription.id
    assert response.json()["can_manage"] is False
    assert client.get("/api/billing/invoices").status_code == 403
    assert client.post("/api/billing/subscription/cancel", json={"immediate": True}).status_code == 403
    db.refresh(subscription)
    assert subscription.status == "ACTIVE"
