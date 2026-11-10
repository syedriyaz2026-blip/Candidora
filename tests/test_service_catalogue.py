from datetime import timedelta

from sqlalchemy import select

from backend import models as m
from backend.rbac import assign_role_to_user
from backend.service_catalogue import CATALOGUE, seed_service_catalogue


def test_service_catalogue_seed_is_idempotent_and_public(client, db):
    first = seed_service_catalogue(db)
    db.commit()
    second = seed_service_catalogue(db)
    db.commit()

    assert first["created"] == first["nodes"]
    assert first["created"] > 54
    assert first["modules"] == 27
    assert first["services"] == 27
    assert second["created"] == 0
    assert second["nodes"] == first["nodes"]
    response = client.get("/api/service-catalog")
    assert response.status_code == 200
    assert response.json()["total"] == len(CATALOGUE)
    detail = client.get("/api/service-catalog/recruitment-talent-acquisition")
    assert detail.status_code == 200
    assert detail.json()["module_code"] == "M01"
    assert detail.json()["features"]
    assert detail.json()["required_workflows"]
    node_types = {child["node_type"] for child in detail.json()["children"]}
    assert {"SUBSERVICE"} <= node_types
    assert detail.json()["children"][0]["children"][0]["children"]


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

    service = db.scalar(select(m.ServiceCatalogueItem).where(m.ServiceCatalogueItem.slug == "recruitment-talent-acquisition"))
    response = client.post(f"/api/service-catalog/{service.id}/activate", json={"region": "IN"})
    assert response.status_code == 201, response.text
    assert response.json()["idempotent"] is False
    repeated = client.post(f"/api/service-catalog/{service.id}/activate", json={"region": "IN"})
    assert repeated.status_code == 201
    assert repeated.json()["idempotent"] is True
