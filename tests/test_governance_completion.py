import asyncio

from sqlalchemy import select

from backend import models as m
from backend.rbac import assign_role_to_user
from backend.services import notify
from backend.storage_manifest import register
from backend.webhooks import WebhookEventType, WebhookManager


def _super(db, user):
    assign_role_to_user(db, user["id"], "super_admin", is_primary=True)
    db.commit()


def test_storage_manifest_and_notification_endpoint_contract(client, db, user):
    endpoint = client.post(
        "/api/notifications/endpoints",
        json={"channel": "SMS", "address": "+919876543210", "provider": "test"},
    )
    assert endpoint.status_code == 201, endpoint.text
    invalid = client.post(
        "/api/notifications/endpoints",
        json={"channel": "SMS", "address": "9876543210", "provider": "test"},
    )
    assert invalid.status_code == 422
    preferences = client.put(
        "/api/settings",
        json={"theme": "light", "sms_notifications": True},
    )
    assert preferences.status_code == 200
    notification = notify(db, user["id"], "SMS test", "Hello", category="info")
    db.commit()
    task = db.scalar(select(m.Task).where(m.Task.target_id == notification.id, m.Task.kind == "notification_sms"))
    assert task is not None
    manifest = register(
        db,
        "manifest-test-key",
        b"manifest bytes",
        user_id=user["id"],
        source_type="TEST",
        source_id=notification.id,
        document_category="test",
    )
    db.commit()
    assert manifest.byte_size == len(b"manifest bytes")
    assert db.get(m.StorageManifest, manifest.id).content_sha256


def test_storage_reconciliation_admin_contract(client, db, user):
    _super(db, user)
    response = client.post("/api/admin/operations/storage/reconcile?dry_run=true&limit=10")
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["dry_run"] is True
    assert "counts" in payload


def test_webhook_delivery_is_tenant_filtered_and_versioned(db, user, monkeypatch):
    _super(db, user)
    organization = m.Organization(
        name="Webhook Tenant",
        normalized_name="webhook tenant",
        owner_user_id=user["id"],
        status="ACTIVE",
    )
    db.add(organization)
    db.flush()
    tenant_hook = m.WebhookConfig(
        url="https://example.com/hooks/tenant",
        events=[WebhookEventType.JOB_CREATED.value],
        secret="encrypted:v1:placeholder",
        organization_id=organization.id,
        event_version="2",
    )
    platform_hook = m.WebhookConfig(
        url="https://example.com/hooks/platform",
        events=[WebhookEventType.JOB_CREATED.value],
        secret="encrypted:v1:placeholder",
        event_version="1",
    )
    db.add_all([tenant_hook, platform_hook])
    db.commit()

    async def no_delivery(_self, _ids):
        return None

    monkeypatch.setattr(WebhookManager, "_deliver_webhooks", no_delivery)
    ids = asyncio.run(
        WebhookManager().trigger_event(
            WebhookEventType.JOB_CREATED,
            {"organization_id": organization.id, "job_id": "job-1"},
            event_version="2",
        )
    )
    deliveries = db.scalars(select(m.WebhookDelivery).where(m.WebhookDelivery.id.in_(ids))).all()
    assert {row.webhook_id for row in deliveries} == {tenant_hook.id, platform_hook.id}
    assert all(row.organization_id == organization.id and row.event_version == "2" for row in deliveries)

    ids = asyncio.run(WebhookManager().trigger_event(WebhookEventType.JOB_CREATED, {"organization_id": "other-org"}))
    assert (
        db.scalar(
            select(m.WebhookDelivery).where(
                m.WebhookDelivery.id.in_(ids), m.WebhookDelivery.webhook_id == tenant_hook.id
            )
        )
        is None
    )
