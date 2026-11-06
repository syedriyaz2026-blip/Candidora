"""Failure-path and operational probes using local fixtures, never live sends."""

import hashlib
import time
from datetime import timedelta
from email.message import EmailMessage
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from cryptography.fernet import Fernet
from pydantic import ValidationError
from sqlalchemy import select

from backend import emailer, oauth
from backend import models as m
from backend.adapters import GreenhouseAdapter, SourceUnavailable
from backend.config import Settings, settings
from backend.security import encrypt
from scheduler.service import dispatch, recover_leases, tick
from workers import runner
from workers.celery_app import execute


def test_production_configuration_rejects_insecure_settings():
    values = {
        "_env_file": None,
        "app_env": "production",
        "jwt_secret": "x" * 40,
        "encryption_key": Fernet.generate_key().decode(),
        "rate_limit_storage_uri": "redis://127.0.0.1:28780/0",
    }
    for override in (
        {"database_url": "sqlite://", "cookie_secure": True, "frontend_origin": "https://example.com"},
        {
            "database_url": "mysql+pymysql://test:test@localhost/test",
            "cookie_secure": False,
            "frontend_origin": "https://example.com",
        },
        {
            "database_url": "mysql+pymysql://test:test@localhost/test",
            "cookie_secure": True,
            "frontend_origin": "http://example.com",
        },
    ):
        with pytest.raises(ValidationError):
            Settings(**values, **override)
    valid = Settings(
        **values,
        database_url="mysql+pymysql://test:test@localhost/test",
        cookie_secure=True,
        frontend_origin="https://example.com",
        storage_backend="s3",
        s3_bucket="candidora-production",
        s3_region="eu-west-1",
        antivirus_command="clamdscan --no-summary {path}",
    )
    assert valid.cookie_secure


def test_database_pool_settings_are_bounded():
    values = {
        "_env_file": None,
        "jwt_secret": "x" * 40,
        "encryption_key": Fernet.generate_key().decode(),
        "database_url": "sqlite://",
    }
    with pytest.raises(ValidationError):
        Settings(**values, db_pool_size=0)
    with pytest.raises(ValidationError):
        Settings(**values, db_max_overflow=1001)


def test_database_configuration_rejects_remote_hosts():
    values = {
        "_env_file": None,
        "jwt_secret": "x" * 40,
        "encryption_key": Fernet.generate_key().decode(),
        "database_url": "mysql+pymysql://test:test@db.example.com/jobagent",
    }
    with pytest.raises(ValidationError, match="local database"):
        Settings(**values)


def test_database_configuration_accepts_explicit_host_allowlist(monkeypatch):
    monkeypatch.setenv("DATABASE_ALLOWED_HOSTS", '["mysql"]')
    configured = Settings(
        _env_file=None,
        jwt_secret="x" * 40,
        encryption_key=Fernet.generate_key().decode(),
        database_url="mysql+pymysql://test:test@mysql/jobagent",
    )

    assert configured.database_allowed_hosts == ["mysql"]


def test_authentication_rate_limit_applies(client, db):
    db.add_all([m.AuthAttempt(key=hashlib.sha256(b"testclient").hexdigest()) for _ in range(20)])
    db.commit()
    response = client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "Testing-password-123"})
    assert response.status_code == 429


def test_public_adapter_network_errors_are_safe(monkeypatch):
    real_client = httpx.Client
    for status, payload in ((429, b"private provider payload"), (200, b"not json"), (302, b"redirect")):
        transport = httpx.MockTransport(lambda request: httpx.Response(status, content=payload, request=request))
        monkeypatch.setattr(httpx, "Client", lambda **kwargs: real_client(transport=transport, **kwargs))
        with pytest.raises(SourceUnavailable) as failure:
            GreenhouseAdapter({"board": "test"}).fetch("https://boards-api.greenhouse.io/test")
        assert "private provider payload" not in str(failure.value)


def test_smtp_tls_authentication_without_real_network(db, user, monkeypatch):
    calls = []

    class SMTP:
        def __init__(self, host, port, timeout):
            calls.append((host, port, timeout))

        def ehlo(self):
            calls.append("ehlo")

        def starttls(self, context):
            assert context.check_hostname
            calls.append("tls")

        def login(self, username, password):
            assert username == "sender@example.com" and password == "test-secret"
            calls.append("login")

        def close(self):
            calls.append("close")

    monkeypatch.setattr(emailer.smtplib, "SMTP", SMTP)
    monkeypatch.setattr(settings(), "smtp_host", "smtp.invalid")
    monkeypatch.setattr(settings(), "smtp_from", "sender@example.com")
    db.add(
        m.Connection(
            user_id=user["id"],
            provider="smtp",
            encrypted_secret=encrypt({"username": "sender@example.com", "password": "test-secret"}),
        )
    )
    db.commit()
    emailer.smtp_client(db, user["id"]).close()
    assert calls[1:] == ["ehlo", "tls", "ehlo", "login", "close"]
    monkeypatch.setattr(settings(), "app_env", "production")
    monkeypatch.setattr(settings(), "smtp_tls", False)
    with pytest.raises(ValueError, match="TLS"):
        emailer.smtp_client(db, user["id"])


def test_outbox_broker_failure_and_duplicate_dispatch(db, user, monkeypatch):
    task = m.Task(user_id=user["id"], kind="discovery", target_id="fixture")
    db.add(task)
    db.commit()
    calls = []

    def unavailable(**kwargs):
        raise ConnectionError("Synthetic broker outage")

    monkeypatch.setattr(execute, "apply_async", unavailable)
    dispatch(db)
    db.refresh(task)
    assert task.status == "RETRY" and task.error == "Broker unavailable"
    task.available_at = m.utcnow() - timedelta(seconds=1)
    db.commit()
    monkeypatch.setattr(execute, "apply_async", lambda **kwargs: calls.append(kwargs))
    dispatch(db)
    dispatch(db)
    assert len(calls) == 1 and calls[0]["task_id"] == task.id
    db.refresh(task)
    assert task.status == "DISPATCHED"


def test_legacy_job_status_logs_and_result_use_local_worker_task(client, db, user, role):
    run = m.Run(
        user_id=user["id"],
        role_id=role["id"],
        status="SUCCEEDED",
        counters={"processed": 2},
        logs=[{"message": "done"}],
    )
    db.add(run)
    db.flush()
    task = m.Task(user_id=user["id"], kind="discovery", target_id=run.id, status="SUCCEEDED")
    db.add(task)
    db.commit()
    status = client.get(f"/api/legacy-jobs/GetStatus?jobId={task.id}")
    logs = client.get(f"/api/legacy-jobs/GetLogs?jobId={task.id}")
    result = client.get(f"/api/legacy-jobs/GetResult?jobId={task.id}")
    assert status.status_code == 200, status.text
    assert logs.status_code == 200, logs.text
    assert result.status_code == 200, result.text
    assert status.json()[0]["data"]["status"] == "SUCCEEDED"
    assert logs.json()[0]["data"][0]["message"] == "done"
    assert result.json()[0]["data"]["result"]["processed"] == 2


def test_expired_discovery_leases_and_disabled_roles(db, role, user):
    run = m.Run(user_id=user["id"], role_id=role["id"], status="RUNNING")
    db.add(run)
    db.flush()
    task = m.Task(
        user_id=user["id"],
        kind="discovery",
        target_id=run.id,
        status="RUNNING",
        attempts=3,
        max_attempts=3,
        lease_until=m.utcnow() - timedelta(seconds=1),
    )
    db.add(task)
    db.add(m.Schedule(user_id=user["id"], role_id=role["id"], next_run=m.utcnow() - timedelta(hours=1)))
    db.get(m.Role, role["id"]).enabled = False
    db.commit()
    recover_leases(db)
    assert task.status == "DEAD" and run.status == "FAILED"
    assert tick(db) == []


def test_cancellation_between_task_claim_and_discovery_is_preserved(client, role, db, monkeypatch):
    run = client.post(f"/api/roles/{role['id']}/run").json()
    task = db.scalar(select(m.Task).where(m.Task.target_id == run["id"]))

    def cancel_after_claim(session, service):
        session.get(m.Run, run["id"]).status = "CANCELLED"
        session.get(m.Task, task.id).status = "CANCELLED"
        session.commit()

    monkeypatch.setattr(runner, "heartbeat", cancel_after_claim)
    runner.execute_task(task.id)
    assert client.get(f"/api/automation/{run['id']}").json()["status"] == "CANCELLED"


def test_outlook_oauth_callback_and_send_acceptance_are_not_delivery(client, user, db, monkeypatch):
    monkeypatch.setattr(settings(), "microsoft_client_id", "fixture-id")
    monkeypatch.setattr(settings(), "microsoft_client_secret", "fixture-secret")
    started = client.post("/api/connections/oauth/outlook/start")
    assert started.status_code == 200
    params = parse_qs(urlsplit(started.json()["url"]).query)
    assert params["code_challenge_method"] == ["S256"]
    calls = []

    def fixture(method, url, **kwargs):
        calls.append((url, kwargs))
        if url.endswith("/token"):
            return {"access_token": "fixture-access", "refresh_token": "fixture-refresh", "expires_in": 3600}
        if url.endswith("/me"):
            return {"mail": "sender@example.com"}
        return {}  # Graph's asynchronous HTTP 202 has no provider message ID.

    monkeypatch.setattr(oauth, "request_json", fixture)
    callback = client.get(
        "/api/connections/oauth/outlook/callback",
        params={"state": params["state"][0], "code": "fixture-code"},
        follow_redirects=False,
    )
    assert callback.status_code == 303 and "connected" in callback.headers["location"]
    connection = db.scalar(select(m.Connection).where(m.Connection.provider == "outlook"))
    transport = oauth.OAuthMailClient(db, connection)
    mail = EmailMessage()
    mail["Subject"], mail["From"], mail["To"], mail["Message-ID"] = (
        "Test",
        transport.sender,
        "hr@example.com",
        "<fixture@example.com>",
    )
    mail.set_content("Local fixture only")
    assert transport.send_message(mail) == {}
    assert transport.receipt == "outlook-accepted:<fixture@example.com>"
    assert calls[-1][1]["json"]["saveToSentItems"] is True


def test_oauth_missing_code_does_not_report_connected(client, user, monkeypatch):
    monkeypatch.setattr(settings(), "google_client_id", "fixture-id")
    monkeypatch.setattr(settings(), "google_client_secret", "fixture-secret")
    params = parse_qs(urlsplit(client.post("/api/connections/oauth/gmail/start").json()["url"]).query)
    result = client.get(
        "/api/connections/oauth/gmail/callback", params={"state": params["state"][0]}, follow_redirects=False
    )
    assert "oauth=connected" not in result.headers.get("location", ""), (
        "No code/token exchange, but UI claims connected"
    )
    assert client.get("/api/connections").json() == []


def test_oauth_expiry_revoked_session_and_missing_refresh(client, user, db, monkeypatch):
    monkeypatch.setattr(settings(), "google_client_id", "fixture-id")
    monkeypatch.setattr(settings(), "google_client_secret", "fixture-secret")
    params = parse_qs(urlsplit(client.post("/api/connections/oauth/gmail/start").json()["url"]).query)
    grant = db.scalar(select(m.OAuthGrant))
    grant.expires_at = m.utcnow() - timedelta(seconds=1)
    db.commit()
    assert (
        client.get(
            "/api/connections/oauth/gmail/callback", params={"state": params["state"][0], "code": "fixture"}
        ).status_code
        == 400
    )
    grant.expires_at = m.utcnow() + timedelta(minutes=1)
    db.get(m.Session, grant.session_id).revoked = True
    db.commit()
    assert (
        client.get(
            "/api/connections/oauth/gmail/callback", params={"state": params["state"][0], "code": "fixture"}
        ).status_code
        == 400
    )
    connection = m.Connection(
        user_id=user["id"],
        provider="gmail",
        encrypted_secret=encrypt({"access_token": "expired", "expires_at": time.time() - 1}),
    )
    db.add(connection)
    db.commit()
    with pytest.raises(ValueError, match="reconnect"):
        oauth.access_token(db, connection)
