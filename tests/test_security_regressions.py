import asyncio
from datetime import timedelta

import jwt
import pytest
from sqlalchemy import select

from backend import models as m
from backend.config import settings
from backend.events import DomainEvent
from backend.rbac import assign_role_to_user, init_rbac, remove_role_from_user
from backend.security import password_hasher
from backend.subscription_service import SubscriptionService
from backend.webhooks import (
    PinnedNetworkBackend,
    WebhookEventType,
    WebhookManager,
    decode_webhook_headers,
    validate_webhook_url,
)
from backend.websocket_server import (
    active_socket_user,
    admin_sockets,
    broadcast_event,
    can_join_room,
    get_user_from_token,
    prune_inactive_sockets,
    socket_dynamic_rooms,
    socket_sessions,
    socket_users,
)


def _user(db, email, organization_id=None):
    row = m.User(
        email=email,
        name=email.split("@", 1)[0],
        password_hash=password_hasher.hash("Test-password-31415!"),
        organization_id=organization_id,
    )
    db.add(row)
    db.flush()
    return row


def test_application_crypto_oracle_requires_super_admin(client, user, db):
    payload = {"employee": "E-1", "secret": "local"}
    assert client.post("/api/admin/encryption/encrypt", json=payload).status_code == 403

    assign_role_to_user(db, user["id"], "super_admin", is_primary=True)
    db.commit()
    encrypted = client.post("/api/admin/encryption/encrypt", json=payload)
    assert encrypted.status_code == 200
    decrypted = client.post("/api/admin/encryption/decrypt", json=encrypted.json())
    assert decrypted.status_code == 200
    assert decrypted.json()["payload"] == payload
    missing_webhook_secret = client.post(
        "/api/webhooks",
        json={"url": "https://hooks.example.com/events", "events": ["user.registered"]},
    )
    assert missing_webhook_secret.status_code == 422


def test_login_decorator_rate_limit_is_enforced(client):
    responses = [
        client.post(
            "/api/auth/login",
            json={"email": "rate-limit-missing@example.com", "password": "Wrong-password-31415!"},
        )
        for _ in range(11)
    ]
    assert all(response.status_code == 401 for response in responses[:10])
    assert responses[10].status_code == 429


def test_rate_limit_denial_is_persisted_as_security_event(client, db):
    responses = [
        client.post(
            "/api/auth/login",
            json={"email": "rate-event-missing@example.com", "password": "Wrong-password-31415!"},
        )
        for _ in range(11)
    ]
    assert responses[-1].status_code == 429
    event = db.scalar(
        select(m.SecurityEvent)
        .where(m.SecurityEvent.event_type == "rate_limit.exceeded")
        .order_by(m.SecurityEvent.created_at.desc())
    )
    assert event is not None
    assert event.target_id == "/api/auth/login"


def test_company_admin_cannot_cross_tenants_or_assign_platform_roles(client, user, db):
    own_org = m.Organization(name="Own", normalized_name="own", status="ACTIVE")
    other_org = m.Organization(name="Other", normalized_name="other", status="ACTIVE")
    db.add_all([own_org, other_org])
    db.flush()
    actor = db.get(m.User, user["id"])
    actor.organization_id = own_org.id
    assign_role_to_user(db, actor.id, "company_admin", is_primary=True)
    own_target = _user(db, "own-target@example.com", own_org.id)
    other_target = _user(db, "other-target@example.com", other_org.id)
    db.commit()

    listed = client.get("/api/admin/users?page_size=100")
    assert listed.status_code == 200
    listed_ids = {item["id"] for item in listed.json()["items"]}
    assert own_target.id in listed_ids
    assert other_target.id not in listed_ids
    assert client.get(f"/api/admin/users/{other_target.id}").status_code == 404
    assert (
        client.post(
            f"/api/admin/users/{own_target.id}/roles",
            json={"role": "super_admin", "is_primary": True},
        ).status_code
        == 403
    )
    assert client.put(f"/api/admin/users/{own_target.id}", json={"role": "admin"}).status_code == 403
    assert (
        client.post(
            f"/api/admin/users/{own_target.id}/roles",
            json={
                "role": "company_user",
                "scope_type": "agency",
                "scope_id": "not-an-organization",
            },
        ).status_code
        == 422
    )


def test_company_admin_cannot_self_approve_or_disable_organization(client, user, db):
    own_org = m.Organization(name="Pending company", normalized_name="pending-company", status="PENDING")
    other_org = m.Organization(name="Other company", normalized_name="other-company", status="PENDING")
    db.add_all([own_org, other_org])
    db.flush()
    actor = db.get(m.User, user["id"])
    actor.organization_id = own_org.id
    assign_role_to_user(db, actor.id, "company_admin", is_primary=True)
    db.commit()

    profile_update = client.put(
        f"/api/admin/organizations/{own_org.id}",
        json={"name": "Pending company updated", "metadata": {"industry_code": "SaaS"}},
    )
    assert profile_update.status_code == 200, profile_update.text
    db.expire_all()
    assert db.get(m.Organization, own_org.id).status == "PENDING"
    assert db.get(m.Organization, own_org.id).org_metadata == {"industry_code": "SaaS"}

    for forbidden_status in ("ACTIVE", "INACTIVE"):
        denied = client.put(
            f"/api/admin/organizations/{own_org.id}",
            json={"status": forbidden_status},
        )
        assert denied.status_code == 403
        hr_denied = client.put("/api/hr/company/details", json={"status": forbidden_status})
        assert hr_denied.status_code == 403
        db.expire_all()
        assert db.get(m.Organization, own_org.id).status == "PENDING"

    create_attempt = client.post(
        "/api/admin/organizations",
        json={
            "name": "Replacement company",
            "contact_email": "replacement@example.com",
            "metadata": {"verification_information": "self-approved"},
        },
    )
    assert create_attempt.status_code == 403
    assert client.delete(f"/api/admin/organizations/{own_org.id}").status_code == 403
    assert client.put(f"/api/admin/organizations/{other_org.id}", json={"name": "Cross tenant"}).status_code == 404

    assign_role_to_user(db, actor.id, "super_admin", is_primary=True)
    db.commit()
    approved = client.put(f"/api/admin/organizations/{own_org.id}", json={"status": "ACTIVE"})
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "ACTIVE"
    rejected_other = client.put(f"/api/admin/organizations/{other_org.id}", json={"status": "REJECTED"})
    assert rejected_other.status_code == 200, rejected_other.text
    assert rejected_other.json()["status"] == "REJECTED"
    created = client.post(
        "/api/admin/organizations",
        json={
            "name": "Platform-created company",
            "contact_email": "platform-created@example.com",
            "metadata": {"source": "platform-review"},
        },
    )
    assert created.status_code == 201, created.text
    assert created.json()["status"] == "ACTIVE"
    db.expire_all()
    assert db.get(m.Organization, created.json()["id"]).org_metadata == {"source": "platform-review"}


def test_organization_profile_cannot_expose_or_replace_workflow_metadata(client, user, db):
    org = m.Organization(
        name="Profile isolation",
        normalized_name="profile-isolation",
        status="PENDING",
        org_metadata={
            "industry_code": "SaaS",
            "vendor_audit": {"vendors": [{"status": "DRAFT", "documents": [{"content_base64": "PRIVATE-DOCUMENT"}]}]},
            "statutory_one_time": [{"state": "DRAFT"}],
        },
    )
    db.add(org)
    db.flush()
    actor = db.get(m.User, user["id"])
    actor.organization_id = org.id
    assign_role_to_user(db, actor.id, "company_admin", is_primary=True)
    db.commit()
    for endpoint in (f"/api/admin/organizations/{org.id}", "/api/hr/company/details"):
        response = client.get(endpoint)
        assert response.status_code == 200
        assert "PRIVATE-DOCUMENT" not in response.text
        tamper = client.put(endpoint, json={"metadata": {"vendor_audit": {"vendors": [{"status": "FINALIZED"}]}}})
        assert tamper.status_code == 422
        saved = client.put(endpoint, json={"metadata": {"industry_code": "Updated"}, "name": "Updated profile"})
        assert saved.status_code == 200, saved.text
        db.expire_all()
        assert db.get(m.Organization, org.id).org_metadata["vendor_audit"]["vendors"][0]["status"] == "DRAFT"
        assert db.get(m.Organization, org.id).org_metadata["statutory_one_time"] == [{"state": "DRAFT"}]
        assert db.get(m.Organization, org.id).status == "PENDING"

    remove_role_from_user(db, actor.id, "company_admin")
    assign_role_to_user(db, actor.id, "manager", is_primary=True)
    db.commit()
    for endpoint in ("/api/admin/organizations", f"/api/admin/organizations/{org.id}", "/api/hr/company/details"):
        response = client.get(endpoint)
        assert response.status_code == 200, response.text
        assert "vendor_audit" not in response.text
        assert "PRIVATE-DOCUMENT" not in response.text


def test_websocket_uses_short_lived_ticket_and_authorizes_rooms(client, user, db):
    handshake = client.get("/ws/socket.io/?EIO=4&transport=polling")
    assert handshake.status_code == 200
    assert handshake.text.startswith("0{")

    ticket_response = client.post("/api/auth/websocket-ticket")
    assert ticket_response.status_code == 200
    ticket = ticket_response.json()["ticket"]
    second_ticket = client.post("/api/auth/websocket-ticket").json()["ticket"]
    assert second_ticket != ticket
    payload = jwt.decode(
        ticket,
        settings().jwt_secret,
        algorithms=["HS256"],
        issuer="job-agent",
        audience="job-agent-websocket",
    )
    assert payload["purpose"] == "websocket_connect"
    assert asyncio.run(get_user_from_token(ticket)).id == user["id"]
    assert asyncio.run(get_user_from_token(second_ticket)).id == user["id"]
    assert asyncio.run(get_user_from_token(ticket)) is None
    assert asyncio.run(get_user_from_token(second_ticket)) is None
    assert asyncio.run(get_user_from_token(client.cookies.get("jobagent_session"))) is None

    recipient = _user(db, "socket-recipient@example.com")
    outsider = _user(db, "socket-outsider@example.com")
    message = m.InternalMessage(
        sender_id=user["id"],
        recipient_id=recipient.id,
        thread_id="secure-thread",
        subject="Private",
        body="Only participants may subscribe",
    )
    db.add(message)
    db.commit()
    assert can_join_room(user["id"], "thread:secure-thread") is True
    assert can_join_room(recipient.id, "thread:secure-thread") is True
    assert can_join_room(outsider.id, "thread:secure-thread") is False


def test_connected_websocket_rechecks_session_and_admin_role(client, user, db, monkeypatch):
    assign_role_to_user(db, user["id"], "admin", is_primary=True)
    db.commit()
    ticket = client.post("/api/auth/websocket-ticket").json()["ticket"]
    payload = jwt.decode(
        ticket,
        settings().jwt_secret,
        algorithms=["HS256"],
        issuer="job-agent",
        audience="job-agent-websocket",
    )
    assert asyncio.run(get_user_from_token(ticket)).id == user["id"]

    sid = "security-regression-socket"
    socket_users[sid] = user["id"]
    socket_sessions[sid] = payload["sid"]
    admin_sockets.add(sid)

    async def leave_room(_sid, _room, **_kwargs):
        return None

    monkeypatch.setattr("backend.websocket_server.sio.leave_room", leave_room)
    try:
        assert active_socket_user(sid, require_admin=True).id == user["id"]
        assert remove_role_from_user(db, user["id"], "admin") is True
        db.commit()
        asyncio.run(prune_inactive_sockets())
        assert sid not in admin_sockets

        session = db.get(m.Session, payload["sid"])
        session.revoked = True
        db.commit()
        assert active_socket_user(sid) is None
    finally:
        socket_users.pop(sid, None)
        socket_sessions.pop(sid, None)
        admin_sockets.discard(sid)


def test_websocket_tenant_rooms_require_record_permission(db, monkeypatch):
    init_rbac(db)
    organization = m.Organization(name="Realtime org", normalized_name="realtime-org", status="ACTIVE")
    db.add(organization)
    db.flush()
    owner = _user(db, "realtime-owner@example.com", organization.id)
    employee = _user(db, "realtime-employee@example.com", organization.id)
    recruiter = _user(db, "realtime-recruiter@example.com", organization.id)
    applicant = _user(db, "realtime-applicant@example.com")
    assign_role_to_user(db, owner.id, "company_admin", is_primary=True)
    assign_role_to_user(db, employee.id, "employee", is_primary=True)
    assign_role_to_user(db, recruiter.id, "company_user", is_primary=True)
    assign_role_to_user(db, applicant.id, "candidate", is_primary=True)
    company = m.Company(user_id=owner.id, name="Realtime", normalized_name="realtime")
    role = m.Role(user_id=applicant.id, name="Applicant role")
    db.add_all([company, role])
    db.flush()
    job = m.Job(
        user_id=owner.id,
        company_id=company.id,
        title="Private recruitment job",
        company="Realtime",
        description="Private tenant recruitment event stream",
        url="https://example.com/jobs/private",
        fingerprint="realtime-security-job",
        organization_id=organization.id,
    )
    db.add(job)
    db.flush()
    application = m.Application(user_id=applicant.id, job_id=job.id, role_id=role.id)
    db.add(application)
    db.commit()

    assert can_join_room(employee.id, f"job:{job.id}") is False
    assert can_join_room(employee.id, f"application:{application.id}") is False
    assert can_join_room(recruiter.id, f"job:{job.id}") is True
    assert can_join_room(recruiter.id, f"application:{application.id}") is True
    assert can_join_room(applicant.id, f"job:{job.id}") is True
    assert can_join_room(applicant.id, f"application:{application.id}") is True

    stale_sid = "stale-permission-socket"
    application_room = f"application:{application.id}"
    socket_session = m.Session(
        user_id=recruiter.id,
        csrf="socket-regression",
        expires_at=m.utcnow() + timedelta(hours=1),
        last_activity_at=m.utcnow(),
    )
    db.add(socket_session)
    db.commit()
    socket_users[stale_sid] = recruiter.id
    socket_sessions[stale_sid] = socket_session.id
    socket_dynamic_rooms[stale_sid] = {application_room}
    socket_events = []

    async def leave_room(sid, room, **_kwargs):
        socket_events.append(("left", sid, room))

    async def emit(_event_name, _event_data, room=None, **_kwargs):
        socket_events.append(("emitted", room))

    monkeypatch.setattr("backend.websocket_server.sio.leave_room", leave_room)
    monkeypatch.setattr("backend.websocket_server.sio.emit", emit)
    try:
        assert remove_role_from_user(db, recruiter.id, "company_user") is True
        assign_role_to_user(db, recruiter.id, "employee", is_primary=True)
        db.commit()
        asyncio.run(
            broadcast_event(
                DomainEvent(
                    event_type="application.status_changed",
                    aggregate_id=application.id,
                    aggregate_type="Application",
                    payload={"status": "OFFERED"},
                )
            )
        )
        assert socket_events.index(("left", stale_sid, application_room)) < socket_events.index(
            ("emitted", application_room)
        )
        assert application_room not in socket_dynamic_rooms[stale_sid]
    finally:
        socket_users.pop(stale_sid, None)
        socket_sessions.pop(stale_sid, None)
        socket_dynamic_rooms.pop(stale_sid, None)


def test_message_sender_cannot_change_existing_thread_participants(client, user, db):
    organization = m.Organization(name="Messages", normalized_name="messages", status="ACTIVE")
    db.add(organization)
    db.flush()
    actor = db.get(m.User, user["id"])
    actor.organization_id = organization.id
    assign_role_to_user(db, actor.id, "company_user", is_primary=True)
    first_recipient = _user(db, "first-recipient@example.com", organization.id)
    second_recipient = _user(db, "second-recipient@example.com", organization.id)
    db.commit()

    first = client.post(
        "/api/messages",
        json={"recipient_id": first_recipient.id, "subject": "Hello", "body": "First message"},
    )
    assert first.status_code == 201
    thread_id = first.json()["thread_id"]
    hijack = client.post(
        "/api/messages",
        json={
            "recipient_id": second_recipient.id,
            "thread_id": thread_id,
            "subject": "Hijack",
            "body": "This must be rejected",
        },
    )
    assert hijack.status_code == 403


def test_unverified_client_payment_cannot_mark_invoice_paid(client, user, db):
    plan = m.SubscriptionPlan(
        name="security_test",
        display_name="Security test",
        target_entity_type="user",
        price_monthly=100,
        price_yearly=1000,
        currency="INR",
    )
    db.add(plan)
    db.flush()
    now = m.utcnow()
    subscription = m.Subscription(
        subscriber_type="user",
        subscriber_id=user["id"],
        plan_id=plan.id,
        status="ACTIVE",
        current_period_start=now,
        current_period_end=now + timedelta(days=30),
    )
    db.add(subscription)
    db.flush()
    invoice = m.Invoice(
        subscription_id=subscription.id,
        subscriber_type="user",
        subscriber_id=user["id"],
        invoice_number="SEC-1",
        status="SENT",
        amount=100,
        total_amount=100,
        issue_date=now,
        due_date=now + timedelta(days=7),
        period_start=now,
        period_end=now + timedelta(days=30),
    )
    db.add(invoice)
    db.commit()

    response = client.post(
        f"/api/billing/invoices/{invoice.id}/pay",
        json={"amount": 1, "currency": "INR", "payment_method": "forged", "transaction_id": "fake"},
    )
    assert response.status_code == 503
    db.expire_all()
    assert db.get(m.Invoice, invoice.id).status == "SENT"
    assert db.scalar(select(m.Payment).where(m.Payment.invoice_id == invoice.id)) is None


def test_paid_plan_cannot_activate_without_provider_and_org_tasks_use_actor(client, user, db):
    actor = db.get(m.User, user["id"])
    organization = m.Organization(name="Billing org", normalized_name="billing-org", status="APPROVED")
    db.add(organization)
    db.flush()
    actor.organization_id = organization.id
    assign_role_to_user(db, actor.id, "company_admin", is_primary=True)
    free_plan = m.SubscriptionPlan(
        name="security_org_free",
        display_name="Security free",
        target_entity_type="organization",
        price_monthly=0,
        limits={"jobs": 2},
        is_active=True,
    )
    paid_plan = m.SubscriptionPlan(
        name="security_org_paid",
        display_name="Security paid",
        target_entity_type="organization",
        price_monthly=100,
        limits={"jobs": 1000},
        is_active=True,
    )
    db.add_all([free_plan, paid_plan])
    db.commit()

    empty_status = client.get("/api/billing/subscription")
    assert empty_status.status_code == 200
    assert empty_status.json()["subscriber_type"] == "organization"
    assert empty_status.json()["has_subscription"] is False
    blocked_api_create = client.post("/api/billing/subscription", json={"plan_id": paid_plan.id})
    assert blocked_api_create.status_code == 503
    with pytest.raises(ValueError, match="verified payment provider"):
        SubscriptionService.get_or_create_subscription(
            db, "organization", organization.id, paid_plan.id, actor_user_id=actor.id
        )
    assert db.scalar(select(m.Subscription).where(m.Subscription.subscriber_id == organization.id)) is None

    created = client.post("/api/billing/subscription", json={"plan_id": free_plan.id})
    assert created.status_code == 200, created.text
    subscription_id = created.json()["id"]
    assert client.get("/api/billing/subscription").json()["subscriber_type"] == "organization"
    task = db.scalar(select(m.Task).where(m.Task.kind == "publish_event", m.Task.user_id == actor.id))
    assert task is not None

    blocked_change = client.post(
        "/api/billing/subscription/change-plan",
        json={"new_plan_id": paid_plan.id, "prorate": True},
    )
    assert blocked_change.status_code == 503
    db.expire_all()
    subscription = db.get(m.Subscription, subscription_id)
    assert subscription.plan_id == free_plan.id
    assert subscription.allotments == {"jobs": 2}


def test_webhook_destinations_and_secrets_are_hardened(db, monkeypatch):
    with pytest.raises(ValueError, match="public destination|public IP"):
        validate_webhook_url("https://127.0.0.1/hooks")
    with pytest.raises(ValueError, match="HTTPS"):
        validate_webhook_url("http://example.com/hooks")

    monkeypatch.setattr(
        "backend.webhooks.socket.getaddrinfo",
        lambda *_args, **_kwargs: [(2, 1, 6, "", ("93.184.216.34", 443))],
    )
    manager = WebhookManager()
    created = asyncio.run(
        manager.register_webhook(
            "https://hooks.example.com/events",
            [WebhookEventType.USER_REGISTERED],
            secret="a" * 32,
            headers={"Authorization": "Bearer example"},
        )
    )
    stored = db.get(m.WebhookConfig, created.id)
    assert stored.secret.startswith("encrypted:v1:")
    assert set(stored.headers) == {"encrypted"}
    assert decode_webhook_headers(stored.headers) == {"Authorization": "Bearer example"}
    with pytest.raises(ValueError, match="protected"):
        asyncio.run(
            manager.register_webhook(
                "https://hooks.example.com/events",
                [WebhookEventType.USER_REGISTERED],
                headers={"X-Webhook-Signature": "override"},
            )
        )

    connected = {}

    class FakeBackend:
        async def connect_tcp(self, host, port, **_kwargs):
            connected.update(host=host, port=port)
            return object()

    pinned = PinnedNetworkBackend("hooks.example.com", "93.184.216.34")
    pinned._backend = FakeBackend()
    asyncio.run(pinned.connect_tcp("hooks.example.com", 443))
    assert connected == {"host": "93.184.216.34", "port": 443}
    with pytest.raises(OSError, match="unvalidated host"):
        asyncio.run(pinned.connect_tcp("rebinding.example.com", 443))
