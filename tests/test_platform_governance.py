from sqlalchemy import select

from backend import models as m
from backend.rbac import assign_role_to_user
from backend.subscription_service import SubscriptionService


def _super(db, user):
    assign_role_to_user(db, user["id"], "super_admin", is_primary=True)
    db.commit()


def test_platform_security_events_are_scoped_and_chain_verified(client, db, user):
    _super(db, user)
    created = client.post(
        "/api/admin/security/events",
        json={
            "event_type": "privilege.change",
            "severity": "HIGH",
            "target_type": "USER",
            "target_id": user["id"],
            "action_taken": "Session review required",
        },
    )
    assert created.status_code == 201, created.text
    event_id = created.json()["id"]
    resolved = client.post(
        f"/api/admin/security/events/{event_id}/resolution",
        json={"status": "RESOLVED", "action_taken": "Reviewed", "notes": "No further action."},
    )
    assert resolved.status_code == 200, resolved.text
    listed = client.get("/api/admin/security/events?severity=HIGH")
    assert listed.status_code == 200
    assert listed.json()["items"][0]["effective_status"] == "RESOLVED"
    assert client.get("/api/admin/security/events/integrity").json()["valid"] is True
    assert client.get("/api/admin/audit/integrity").json()["valid"] is True


def test_forbidden_api_requests_are_persisted_with_request_correlation(client, db, user):
    response = client.get("/api/admin")
    assert response.status_code == 403
    request_id = response.headers.get("x-request-id")
    assert request_id
    event = db.scalar(
        select(m.SecurityEvent)
        .where(m.SecurityEvent.event_type == "auth.forbidden_request")
        .order_by(m.SecurityEvent.created_at.desc())
    )
    assert event is not None
    assert event.target_id == "/api/admin"
    assert event.request_id == request_id


def test_early_request_rejections_include_request_correlation(client):
    response = client.post("/api/auth/login", headers={"Origin": "https://untrusted.example"}, json={})
    assert response.status_code == 403
    assert response.headers.get("x-request-id")


def test_user_lifecycle_revokes_sessions_and_preserves_account_record(client, db, user):
    _super(db, user)
    response = client.post(
        f"/api/admin/users/{user['id']}/lifecycle",
        json={"status": "SUSPENDED", "reason": "Security review"},
    )
    assert response.status_code == 200, response.text
    db.expire_all()
    account = db.get(m.User, user["id"])
    assert account.account_status == "SUSPENDED"
    assert account.active is False
    assert db.scalar(select(m.Session).where(m.Session.user_id == account.id, m.Session.revoked.is_(False))) is None


def test_usage_event_is_idempotent(client, db, user):
    _super(db, user)
    SubscriptionService.get_or_create_subscription(db, "user", user["id"])
    db.commit()
    payload = {
        "subscriber_type": "user",
        "subscriber_id": user["id"],
        "feature": "applications",
        "quantity": 1,
        "idempotency_key": "application-request-1",
        "source_action": "application.created",
    }
    first = client.post("/api/admin/usage/events", json=payload)
    second = client.post("/api/admin/usage/events", json=payload)
    assert first.status_code == second.status_code == 201
    assert first.json()["duplicate"] is False
    assert second.json()["duplicate"] is True
    assert db.scalar(select(m.UsageEvent).where(m.UsageEvent.idempotency_key == "application-request-1")) is not None


def test_operations_health_reports_dependency_and_failure_checks(client, db, user):
    _super(db, user)
    response = client.get("/api/admin/operations/health")
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["api"] == "UP"
    assert payload["database"] == "UP"
    assert payload["redis"] in {"UP", "UNAVAILABLE"}
    assert payload["migrations"] == "NOT_CHECKED"
    assert payload["backups"] == "NOT_CHECKED"
    assert payload["webhook_failures"] == 0
    assert payload["notification_failures"] == 0
