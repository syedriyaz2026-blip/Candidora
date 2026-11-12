from datetime import timedelta

import pytest
from sqlalchemy import select

from backend import models as m
from backend.rbac import assign_role_to_user
from backend.service_catalogue import CATALOGUE, MODULE_AVAILABILITY, seed_service_catalogue


def test_service_catalogue_seed_is_idempotent_and_public(client, db):
    first = seed_service_catalogue(db)
    db.commit()
    second = seed_service_catalogue(db)
    db.commit()

    assert first["created"] == first["nodes"]
    assert first["created"] > 54
    assert first["modules"] == 27
    assert first["services"] == 27
    assert first["relationships_created"] >= 27 * 26
    assert first["connected_pairs"] == 27 * 26
    assert second["created"] == 0
    assert second["nodes"] == first["nodes"]
    assert second["relationships_created"] == 0
    assert second["relationships"] == first["relationships"]
    response = client.get("/api/service-catalog")
    assert response.status_code == 200
    assert response.json()["total"] == len(CATALOGUE)
    assert all(item["relationship_count"] >= 52 for item in response.json()["items"])
    assert set(MODULE_AVAILABILITY) == {item["module_code"] for item in response.json()["items"]}
    assert all(item["availability"]["gap"] for item in response.json()["items"])
    detail = client.get("/api/service-catalog/recruitment-talent-acquisition")
    assert detail.status_code == 200
    assert detail.json()["module_code"] == "M01"
    assert detail.json()["features"]
    assert detail.json()["required_workflows"]
    node_types = {child["node_type"] for child in detail.json()["children"]}
    assert {"SUBSERVICE"} <= node_types
    assert detail.json()["children"][0]["children"][0]["children"]
    edges = detail.json()["relationships"]
    assert len([edge for edge in edges if edge["relationship_type"] == "CONNECTED_TO"]) == 52
    assert all(edge["operational_integration_verified"] is False for edge in edges)
    assert {item["service"]["module_code"] for item in detail.json()["relationships"]} == {
        entry["module_code"] for entry in CATALOGUE if entry["module_code"] != "M01"
    }
    relationship_api = client.get("/api/service-catalog/recruitment-talent-acquisition/relationships")
    assert relationship_api.status_code == 200
    assert relationship_api.json()["total"] == len(edges)
    assert client.get("/api/service-catalog?module=m04").json()["items"][0]["module_code"] == "M04"
    assert client.get("/api/service-catalog?q=not-a-service").json()["total"] == 0
    assert client.get("/api/service-catalog/categories").json()["total"] == 27


def test_service_activation_requires_subscription_and_is_idempotent(client, db, user):
    seed_service_catalogue(db)
    assign_role_to_user(db, user["id"], "company_admin", is_primary=True)
    plan = m.SubscriptionPlan(
        name="catalog_test",
        display_name="Catalogue test",
        description="Test-only active plan",
        target_entity_type="user",
        price_monthly=0,
        price_yearly=0,
        limits={},
        features={"catalog": True},
        is_active=True,
        is_default_for_entity=False,
    )
    db.add(plan)
    db.flush()
    db.add(
        m.Subscription(
            subscriber_type="user",
            subscriber_id=user["id"],
            plan_id=plan.id,
            status="ACTIVE",
            billing_cycle="monthly",
            current_period_start=m.utcnow(),
            current_period_end=m.utcnow() + timedelta(days=30),
            allotments={},
        )
    )
    db.commit()

    service = db.scalar(
        select(m.ServiceCatalogueItem).where(m.ServiceCatalogueItem.slug == "recruitment-talent-acquisition")
    )
    response = client.post(f"/api/service-catalog/{service.id}/activate", json={"region": "IN"})
    assert response.status_code == 201, response.text
    assert response.json()["idempotent"] is False
    repeated = client.post(f"/api/service-catalog/{service.id}/activate", json={"region": "IN"})
    assert repeated.status_code == 201
    assert repeated.json()["idempotent"] is True


@pytest.fixture
def service(db):
    row = m.ServiceCatalogueItem(name="Recruitment", slug="recruitment", module_code="M01")
    db.add(row)
    db.commit()
    return row


def subscription_for(db, subscriber_id, subscriber_type="user", **changes):
    plan = m.SubscriptionPlan(
        name=f"test_{subscriber_type}_{subscriber_id}", display_name="Test", target_entity_type=subscriber_type
    )
    db.add(plan)
    db.flush()
    values = dict(
        subscriber_type=subscriber_type,
        subscriber_id=subscriber_id,
        plan_id=plan.id,
        status="ACTIVE",
        current_period_start=m.utcnow() - timedelta(days=1),
        current_period_end=m.utcnow() + timedelta(days=30),
    )
    row = m.Subscription(**(values | changes))
    db.add(row)
    db.commit()
    return row


def permit(db, user, **scope):
    assign_role_to_user(db, user["id"], "company_admin", is_primary=True, **scope)
    db.commit()


def test_public_projection_hides_private_children_and_relationships(client, db, service):
    hidden = m.ServiceCatalogueItem(name="Internal", slug="internal", module_code="M02", is_public=False)
    child = m.ServiceCatalogueItem(
        name="Secret child", slug="secret-child", node_type="FEATURE", parent_id=service.id, is_public=False
    )
    visible = m.ServiceCatalogueItem(name="Visible", slug="visible", module_code="M03")
    db.add_all([hidden, child, visible])
    db.flush()
    for target in (hidden, visible):
        db.add(
            m.ServiceModuleRelationship(
                source_service_id=service.id,
                target_service_id=target.id,
                relationship_type="CONNECTED_TO",
                rationale="All operational systems integrated",
                metadata_json={"provider_verified": True, "private_key": "do-not-publish"},
            )
        )
    db.commit()
    result = client.get("/api/service-catalog/recruitment").json()
    assert result["children"] == []
    assert len(result["relationships"]) == 1
    edge = result["relationships"][0]
    assert edge["semantics"] == "DISCOVERY_ONLY"
    assert not edge["operational_integration_verified"]
    assert "private_key" not in str(result)
    assert "All operational systems integrated" not in str(result)
    assert client.get("/api/service-catalog/internal").status_code == 404
    assert client.get("/api/service-catalog/internal/relationships").status_code == 404


def test_activation_requires_auth_permission_csrf_and_subscription(client, db, service):
    from tests.conftest import register

    endpoint = f"/api/service-catalog/{service.id}/activate"
    assert client.post(endpoint, json={}).status_code == 401
    user = register(client)
    assert client.post(endpoint, json={}).status_code == 403
    permit(db, user)
    assert client.post(endpoint, json={}).status_code == 409
    subscription_for(db, user["id"])
    csrf = client.headers.pop("X-CSRF-Token")
    assert client.post(endpoint, json={}).status_code == 403
    client.headers["X-CSRF-Token"] = csrf
    result = client.post(endpoint, json={"region": "in"})
    assert result.status_code == 201
    assert result.json()["config"] == {"region": "IN"}
    assert result.json()["effective_status"] == "ACTIVE"
    repeated = client.post(endpoint, json={"region": "US"}).json()
    assert repeated["idempotent"] is True
    assert repeated["config"] == {"region": "IN"}
    assert repeated["id"] == result.json()["id"]


@pytest.mark.parametrize(
    "changes",
    [
        {"status": "CANCELLED"},
        {"status": "PAST_DUE"},
        {"current_period_end": m.utcnow() - timedelta(seconds=1)},
        {"current_period_start": m.utcnow() + timedelta(days=1)},
        {"status": "TRIAL", "trial_end": m.utcnow() - timedelta(seconds=1)},
    ],
)
def test_noncurrent_subscription_cannot_activate(client, db, user, service, changes):
    permit(db, user)
    subscription_for(db, user["id"], **changes)
    result = client.post(f"/api/service-catalog/{service.id}/activate", json={})
    assert result.status_code == 409
    state = client.get("/api/service-catalog/me/entitlements").json()
    assert not state["can_activate"]
    assert not state["subscription_current"]
    assert state["items"] == []


@pytest.mark.parametrize(
    "payload",
    [
        {"region": "India"},
        {"region": 12},
        {"subscriber_id": "other-tenant"},
        {"config": {"region": "IN"}},
        {"permissions": ["*"]},
        ["IN"],
    ],
)
def test_activation_rejects_unsupported_inputs(client, db, user, service, payload):
    permit(db, user)
    subscription_for(db, user["id"])
    response = client.post(f"/api/service-catalog/{service.id}/activate", json=payload)
    assert response.status_code == 422
    assert not db.scalar(select(m.ServiceEntitlement))


def test_reactivation_refreshes_config_expiry_actor_and_preserves_audit(client, db, user, service):
    permit(db, user)
    subscription = subscription_for(db, user["id"], status="TRIAL", trial_end=m.utcnow() + timedelta(days=7))
    existing = m.ServiceEntitlement(
        subscriber_type="user",
        subscriber_id=user["id"],
        service_id=service.id,
        activated_by_user_id=user["id"],
        status="SUSPENDED",
        config={"region": "US"},
        expires_at=m.utcnow() - timedelta(days=1),
        audit_metadata={"previous_reason": "retained"},
    )
    db.add(existing)
    db.commit()
    result = client.post(f"/api/service-catalog/{service.id}/activate", json={"region": "IN"})
    assert result.status_code == 201, result.text
    assert not result.json()["idempotent"]
    assert result.json()["id"] == existing.id
    db.refresh(existing)
    assert existing.config == {"region": "IN"}
    assert existing.expires_at == subscription.trial_end
    assert existing.audit_metadata["previous_reason"] == "retained"
    assert existing.audit_metadata["subscription_id"] == subscription.id
    assert db.scalar(select(m.Audit).where(m.Audit.action == "service.entitlement.reactivated"))


def test_entitlement_status_exposes_expiry_and_inactive_history(client, db, user, service):
    permit(db, user)
    subscription = subscription_for(db, user["id"])
    client.post(f"/api/service-catalog/{service.id}/activate", json={})
    row = db.scalar(select(m.ServiceEntitlement))
    row.expires_at = m.utcnow() - timedelta(days=1)
    db.commit()
    assert client.get("/api/service-catalog/me/entitlements").json()["items"][0]["effective_status"] == "EXPIRED"
    assert client.post(f"/api/service-catalog/{service.id}/activate", json={}).json()["idempotent"] is False
    db.refresh(row)
    subscription.status = "CANCELLED"
    db.commit()
    assert (
        client.get("/api/service-catalog/me/entitlements").json()["items"][0]["effective_status"]
        == "SUBSCRIPTION_REQUIRED"
    )
    row.status = "SUSPENDED"
    db.commit()
    assert client.get("/api/service-catalog/me/entitlements").json()["items"][0]["effective_status"] == "SUSPENDED"


def test_organization_tenant_and_permission_scope_are_enforced(client, db, user, service):
    org = m.Organization(name="Own", normalized_name="own")
    other = m.Organization(name="Other", normalized_name="other")
    db.add_all([org, other])
    db.flush()
    db.get(m.User, user["id"]).organization_id = org.id
    permit(db, user, scope_type="organization", scope_id=other.id)
    subscription_for(db, org.id, "organization")
    db.add(
        m.ServiceEntitlement(
            subscriber_type="organization",
            subscriber_id=other.id,
            service_id=service.id,
            activated_by_user_id=user["id"],
        )
    )
    db.commit()
    endpoint = f"/api/service-catalog/{service.id}/activate"
    assert client.post(endpoint, json={}).status_code == 403
    state = client.get("/api/service-catalog/me/entitlements").json()
    assert state["subscriber_id"] == org.id
    assert state["items"] == []
    assert not state["can_activate"]
    permit(db, user, scope_type="organization", scope_id=org.id)
    assert client.post(endpoint, json={}).status_code == 201
    state = client.get("/api/service-catalog/me/entitlements").json()
    assert len(state["items"]) == 1
    org.status = "SUSPENDED"
    db.commit()
    assert client.post(endpoint, json={}).status_code == 403


def test_agency_role_uses_membership_not_account_type_and_excludes_other_tenants(client, db, user, service):
    org = m.Organization(name="Org", normalized_name="org")
    agency = m.Agency(owner_user_id=user["id"], name="Agency", status="VERIFIED")
    db.add_all([org, agency])
    db.flush()
    db.get(m.User, user["id"]).organization_id = org.id
    assign_role_to_user(db, user["id"], "agency_admin", is_primary=True)
    db.add(m.AgencyMember(agency_id=agency.id, user_id=user["id"], role="ADMIN"))
    db.commit()
    subscription_for(db, agency.id, "agency")
    assert client.post(f"/api/service-catalog/{service.id}/activate", json={}).status_code == 201
    state = client.get("/api/service-catalog/me/entitlements").json()
    assert state["subscriber_type"] == "agency"
    assert state["subscriber_id"] == agency.id
    from backend.api.billing import _get_subscriber_info

    assert _get_subscriber_info(db.get(m.User, user["id"]), db) == ("agency", agency.id)
    agency.status = "SUSPENDED"
    db.commit()
    assert client.post(f"/api/service-catalog/{service.id}/activate", json={}).status_code == 403


@pytest.mark.parametrize("account_type", ["agency", "candidate"])
def test_inactive_agency_member_cannot_fall_back_to_personal_activation(client, db, user, service, account_type):
    db.get(m.User, user["id"]).account_type = account_type
    assign_role_to_user(db, user["id"], "agency_admin", is_primary=True)
    db.commit()
    subscription_for(db, user["id"])
    assert client.post(f"/api/service-catalog/{service.id}/activate", json={}).status_code == 403
    assert client.get("/api/service-catalog/me/entitlements").status_code == 403


@pytest.mark.parametrize("changes", [{"is_public": False}, {"status": "INACTIVE"}, {"node_type": "FEATURE"}])
def test_unavailable_service_cannot_activate(client, db, user, service, changes):
    permit(db, user)
    subscription_for(db, user["id"])
    for key, value in changes.items():
        setattr(service, key, value)
    db.commit()
    assert client.post(f"/api/service-catalog/{service.id}/activate", json={}).status_code == 404
