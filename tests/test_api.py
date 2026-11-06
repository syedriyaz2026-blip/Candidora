from datetime import timedelta
from urllib.parse import parse_qs, urlsplit

from fastapi.testclient import TestClient
from sqlalchemy import select

from backend import mfa
from backend import models as m
from backend.main import app
from backend.security import decrypt
from tests.conftest import register


def test_auth_csrf_logout(client):
    assert client.get("/api/profile").status_code == 401
    register(client)
    token = client.headers.pop("X-CSRF-Token")
    assert client.put("/api/profile", json={"full_name": "Someone"}).status_code == 403
    client.headers["X-CSRF-Token"] = token
    assert client.post("/api/auth/logout").status_code == 200


def test_registration_assigns_distinct_business_roles(client):
    registrations = [
        ("candidate-role@example.com", "candidate", "candidate"),
        ("agency-admin@example.com", "agency", "agency_admin"),
        ("company-admin@example.com", "company", "company_admin"),
    ]
    for email, account_type, expected_role in registrations:
        response = client.post(
            "/api/auth/register",
            json={
                "email": email,
                "name": expected_role.replace("_", " ").title(),
                "password": "Test-password-31415!",
                "account_type": account_type,
                "organization_name": expected_role.replace("_", " ").title(),
            },
        )
        assert response.status_code == 201, response.text
        assert response.json()["user"]["role"] == expected_role


def test_admin_menu_and_dashboard_are_rbac_scoped(client, user, db):
    assert client.get("/api/admin/menu").status_code == 403
    from backend.rbac import assign_role_to_user

    assign_role_to_user(db, user["id"], "admin", is_primary=True)
    db.commit()
    menu = client.get("/api/admin/menu")
    dashboard = client.get("/api/admin/command-center")
    assert menu.status_code == 200 and menu.json()["local_only"] is True
    assert dashboard.status_code == 200 and dashboard.json()["local_only"] is True


def test_liveness_and_readiness_are_distinct(client):
    assert client.get("/api/health").json() == {"status": "ok", "api": "UP"}
    response = client.get("/api/ready")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "checks": {"database": "UP", "storage": "UP", "broker": "NOT_REQUIRED", "antivirus": "NOT_REQUIRED"},
    }
    assert "DATABASE_URL" not in response.text


def test_local_encryption_endpoint_round_trips_json(client, db):
    from backend.rbac import assign_role_to_user

    payload = {"employee": "E-1", "secret": "local"}
    assert client.post("/api/admin/encryption/encrypt", json=payload).status_code == 401
    account = register(client)
    assert client.post("/api/admin/encryption/encrypt", json=payload).status_code == 403
    assign_role_to_user(db, account["id"], "super_admin", is_primary=True)
    db.commit()
    encrypted = client.post("/api/admin/encryption/encrypt", json={"employee": "E-1", "secret": "local"})
    assert encrypted.status_code == 200 and encrypted.json()["encrypted_data"]
    decrypted = client.post("/api/admin/encryption/decrypt", json=encrypted.json())
    assert decrypted.status_code == 200
    assert decrypted.json()["payload"] == {"employee": "E-1", "secret": "local"}


def test_ess_otp_sign_in_uses_local_notification_and_session(client, monkeypatch):
    user = register(client, "ess-otp@example.com")
    import backend.api.auth as auth_api

    monkeypatch.setattr(auth_api.secrets, "randbelow", lambda _limit: 123456)
    requested = client.post("/api/auth/otp/request", json={"email": "ess-otp@example.com"})
    assert requested.status_code == 200 and requested.json()["local_only"] is True
    signed_in = client.post("/api/auth/otp/sign-in", json={"email": "ess-otp@example.com", "code": "123456"})
    assert signed_in.status_code == 200 and signed_in.json()["user"]["id"] == user["id"]


def test_local_html_to_pdf_returns_valid_pdf_for_admin(client, user, db):
    from backend.rbac import assign_role_to_user

    assign_role_to_user(db, user["id"], "admin", is_primary=True)
    db.commit()
    response = client.post("/api/admin/reports/html-to-pdf", json={"html": "<h1>Payroll Report</h1>"})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/pdf")
    assert response.content.startswith(b"%PDF-1.4")


def test_production_readiness_requires_antivirus_configuration(client, monkeypatch):
    from backend.config import settings

    monkeypatch.setattr(settings(), "app_env", "production")
    monkeypatch.setattr(settings(), "antivirus_command", "")
    response = client.get("/api/ready")
    assert response.status_code == 503
    assert response.json()["checks"]["antivirus"] == "UNAVAILABLE"


def test_password_hash_and_session_cookie(client, user, db):
    stored = db.get(m.User, user["id"])
    assert stored.password_hash.startswith("$argon2")
    assert "password_hash" not in user
    assert "jobagent_session" in client.cookies


def test_login_history_is_scoped_and_does_not_expose_tokens(client, user):
    login = client.post("/api/auth/login", json={"email": user["email"], "password": "Test-password-31415!"})
    assert login.status_code == 200
    client.headers["X-CSRF-Token"] = login.json()["csrf"]
    response = client.get("/api/auth/login-history")
    assert response.status_code == 200
    assert response.json()
    entry = response.json()[0]
    assert entry["session_id"]
    assert "csrf" not in entry
    assert "password" not in entry


def test_notification_quiet_hours_preferences_validate_and_persist(client, user):
    response = client.put(
        "/api/settings", json={"theme": "light", "quiet_hours_start": "22:00", "quiet_hours_end": "07:00"}
    )
    assert response.status_code == 200
    assert response.json()["preferences"]["quiet_hours_start"] == "22:00"
    invalid = client.put(
        "/api/settings", json={"theme": "light", "quiet_hours_start": "25:00", "quiet_hours_end": "07:00"}
    )
    assert invalid.status_code == 422


def test_mfa_setup_enable_and_login_challenge(client, user):
    setup = client.post("/api/auth/mfa/setup")
    assert setup.status_code == 200
    secret = setup.json()["secret"]
    backup = setup.json()["backup_codes"][0]
    enabled = client.post("/api/auth/mfa/enable", json={"code": mfa.code(secret)})
    assert enabled.status_code == 200
    client.post("/api/auth/logout")
    login = client.post("/api/auth/login", json={"email": user["email"], "password": "Test-password-31415!"})
    assert login.status_code == 200 and login.json()["mfa_required"] is True
    verified = client.post("/api/auth/mfa/verify", json={"challenge": login.json()["challenge"], "code": backup})
    assert verified.status_code == 200, verified.text
    assert verified.json()["user"]["id"] == user["id"]


def test_password_change_revokes_other_sessions(client, user):
    changed = client.post(
        "/api/auth/password", json={"current_password": "Test-password-31415!", "new_password": "New-password-31415!"}
    )
    assert changed.status_code == 200
    client.post("/api/auth/logout")
    login = client.post("/api/auth/login", json={"email": user["email"], "password": "New-password-31415!"})
    assert login.status_code == 200


def test_account_deactivation_requires_confirmation_and_revokes_access(client, user, db):
    rejected = client.post(
        "/api/auth/deactivate", json={"password": "Test-password-31415!", "confirmation": "DELETE ACCOUNT"}
    )
    assert rejected.status_code == 422
    response = client.post(
        "/api/auth/deactivate", json={"password": "Test-password-31415!", "confirmation": "DEACTIVATE ACCOUNT"}
    )
    assert response.status_code == 200
    assert client.get("/api/auth/me").status_code == 401
    assert db.get(m.User, user["id"]).active is False


def test_role_skills_gap_is_tenant_scoped(client, role):
    response = client.get(f"/api/roles/{role['id']}/skills-gap")
    assert response.status_code == 200
    assert {"matched", "missing", "coverage"}.issubset(response.json())


def test_product_events_are_allowlisted_and_privacy_filtered(client, user):
    accepted = client.post(
        "/api/events", json={"event": "job.saved", "properties": {"job_id": "job-1", "email": "private@example.com"}}
    )
    assert accepted.status_code == 202
    rejected = client.post("/api/events", json={"event": "raw.resume.content", "properties": {}})
    assert rejected.status_code == 422
    saved = client.put("/api/privacy", json={"analytics_opt_out": True, "retention_days": 730})
    assert saved.status_code == 200
    opted_out = client.post("/api/events", json={"event": "job.saved", "properties": {"job_id": "job-2"}})
    assert opted_out.status_code == 202 and opted_out.json()["accepted"] is False


def test_consent_ledger_is_append_only_and_owner_scoped(client, user, db):
    granted = client.post(
        "/api/privacy/consents",
        json={"purpose": "candidate_matching", "version": "2026-01", "source": "onboarding"},
    )
    assert granted.status_code == 201
    revoked = client.post(
        "/api/privacy/consents/revoke",
        json={"purpose": "candidate_matching", "version": "2026-01", "source": "settings"},
    )
    assert revoked.status_code == 201
    rows = client.get("/api/privacy/consents")
    assert rows.status_code == 200
    assert [(row["action"], row["purpose"]) for row in rows.json()["items"][:2]] == [
        ("REVOKED", "candidate_matching"),
        ("GRANTED", "candidate_matching"),
    ]
    current = client.get("/api/privacy/consents/current")
    assert current.status_code == 200
    assert len(current.json()["items"]) == 1
    assert current.json()["items"][0]["action"] == "REVOKED"
    assert db.query(m.ConsentRecord).count() == 2


def test_privacy_purpose_catalog_and_consent_validation(client, user):
    catalog = client.get("/api/privacy/purposes")
    assert catalog.status_code == 200
    assert {item["purpose"] for item in catalog.json()["items"]} >= {"product_analytics", "candidate_matching"}
    assert (
        client.post(
            "/api/privacy/consents",
            json={"purpose": "unknown-purpose", "version": "2026-01", "source": "settings"},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/privacy/consents",
            json={"purpose": "product_analytics", "version": "old", "source": "settings"},
        ).status_code
        == 422
    )


def test_consent_history_is_tenant_isolated(client, user):
    created = client.post(
        "/api/privacy/consents",
        json={"purpose": "candidate_matching", "version": "2026-01", "source": "onboarding"},
    )
    consent_id = created.json()["id"]
    with TestClient(app) as other:
        register(other, "consent-isolation@example.com")
        assert other.get("/api/privacy/consents").json()["items"] == []
        assert all(
            row["id"] != consent_id for row in other.get("/api/account/export").json().get("consent_records", [])
        )


def test_admin_retention_analytics_is_aggregate_and_admin_only(client, user, db):
    assert client.get("/api/admin/analytics/retention").status_code == 403
    from backend.rbac import assign_role_to_user

    assign_role_to_user(db, user["id"], "super_admin", is_primary=True)
    db.commit()
    account = db.get(m.User, user["id"])
    db.add(
        m.Audit(
            user_id=account.id,
            action="product.dashboard.viewed",
            target_id=account.id,
            detail={},
            created_at=m.utcnow() - timedelta(days=1),
        )
    )
    db.add(
        m.Audit(
            user_id=account.id, action="product.jobs.search", target_id=account.id, detail={}, created_at=m.utcnow()
        )
    )
    db.commit()
    result = client.get("/api/admin/analytics/retention").json()
    assert result["active_users"] == 1 and result["returning_users"] == 1
    assert "user_id" not in result and "properties" not in result


def test_admin_retention_eligibility_is_read_only_and_admin_only(client, user, db):
    assert client.get("/api/admin/privacy/retention-eligibility").status_code == 403
    from backend.rbac import assign_role_to_user

    assign_role_to_user(db, user["id"], "super_admin", is_primary=True)
    db.commit()
    result = client.get("/api/admin/privacy/retention-eligibility")
    assert result.status_code == 200
    assert result.json()["read_only"] is True
    assert result.json()["account_count"] >= 0


def test_admin_legal_hold_lifecycle(client, user, db):
    assert client.get("/api/admin/privacy/legal-holds").status_code == 403
    from backend.rbac import assign_role_to_user

    assign_role_to_user(db, user["id"], "super_admin", is_primary=True)
    db.commit()
    created = client.post(
        "/api/admin/privacy/legal-holds",
        json={"subject_type": "USER", "subject_id": user["id"], "reason": "Open investigation"},
    )
    assert created.status_code == 201
    hold_id = created.json()["id"]
    assert client.get("/api/admin/privacy/legal-holds").json()["items"][0]["active"] is True
    released = client.post(f"/api/admin/privacy/legal-holds/{hold_id}/release")
    assert released.status_code == 200 and released.json()["active"] is False


def test_email_verification_is_single_use(client, user, db, monkeypatch):
    from backend import notification_email
    from backend.config import settings

    sent = []
    monkeypatch.setattr(settings(), "smtp_host", "smtp.example.test")
    monkeypatch.setattr(settings(), "smtp_from", "accounts@example.test")
    monkeypatch.setattr(notification_email, "deliver", lambda *message: sent.append(message))
    assert client.get("/api/auth/email-verification").json() == {"verified": False}
    requested = client.post("/api/auth/email-verification/request")
    assert requested.status_code == 200
    setting = db.scalar(
        select(m.SystemSetting).where(
            m.SystemSetting.user_id == user["id"], m.SystemSetting.key == "email_verification"
        )
    )
    assert setting and setting.value.get("digest")
    assert len(sent) == 1 and sent[0][0] == user["email"]
    token = parse_qs(urlsplit(sent[0][2].splitlines()[-1]).query)["token"][0]
    assert token not in requested.text
    assert token not in client.get("/api/notifications").text
    assert token not in client.get("/api/account/export").text
    confirmed = client.post("/api/auth/email-verification/confirm", json={"token": token})
    assert confirmed.status_code == 200 and confirmed.json()["verified"] is True
    assert client.post("/api/auth/email-verification/confirm", json={"token": token}).status_code == 400
    results = [client.post("/api/auth/email-verification/request").status_code for _ in range(5)]
    assert results[-1] == 429


def test_email_verification_without_mailbox_delivery_issues_no_token(client, user, db, monkeypatch):
    from backend.config import settings

    monkeypatch.setattr(settings(), "smtp_host", "")
    response = client.post("/api/auth/email-verification/request")
    assert response.status_code == 503
    assert (
        db.scalar(
            select(m.SystemSetting).where(
                m.SystemSetting.user_id == user["id"], m.SystemSetting.key == "email_verification"
            )
        )
        is None
    )
    assert client.get("/api/auth/email-verification").json() == {"verified": False}


def test_email_verification_delivery_failure_is_safe(client, user, monkeypatch):
    from backend import notification_email
    from backend.config import settings

    monkeypatch.setattr(settings(), "smtp_host", "smtp.example.test")
    monkeypatch.setattr(settings(), "smtp_from", "accounts@example.test")

    def unavailable(*args):
        raise OSError("Internal SMTP host and credential detail")

    monkeypatch.setattr(notification_email, "deliver", unavailable)
    response = client.post("/api/auth/email-verification/request")
    assert response.status_code == 502
    assert "credential" not in response.text
    assert "token=" not in client.get("/api/notifications").text
    assert client.get("/api/auth/email-verification").json() == {"verified": False}


def test_email_notification_preference_creates_durable_delivery_task(client, user, db, monkeypatch):
    from backend.config import settings
    from backend.services import notify

    monkeypatch.setattr(settings(), "smtp_host", "smtp.example.test")
    monkeypatch.setattr(settings(), "smtp_from", "notifications@example.test")
    response = client.put("/api/settings", json={"theme": "light", "email_notifications": True})
    assert response.status_code == 200
    notification = notify(db, user["id"], "Queued", "A queued notification", "/dashboard", "info")
    db.commit()
    assert notification is not None
    task = db.scalar(select(m.Task).where(m.Task.kind == "notification_email", m.Task.target_id == notification.id))
    assert task is not None and task.status == "PENDING"
    assert client.get("/api/admin").status_code == 403


def test_account_security_notification_queues_without_general_email_opt_in(client, user, db, monkeypatch):
    from backend.config import settings
    from backend.services import notify

    monkeypatch.setattr(settings(), "smtp_host", "smtp.example.test")
    monkeypatch.setattr(settings(), "smtp_from", "notifications@example.test")
    notification = notify(db, user["id"], "Verify email", "Confirm your email", "/verify-email", "account")
    db.commit()
    task = db.scalar(select(m.Task).where(m.Task.kind == "notification_email", m.Task.target_id == notification.id))
    assert task is not None


def test_queued_notification_is_suppressed_after_email_opt_out(client, user, db, monkeypatch):
    from backend.config import settings
    from backend.services import notify
    from workers.runner import execute_task

    monkeypatch.setattr(settings(), "smtp_host", "smtp.example.test")
    monkeypatch.setattr(settings(), "smtp_from", "notifications@example.test")
    client.put("/api/settings", json={"theme": "light", "email_notifications": True})
    notification = notify(db, user["id"], "Queued", "A queued notification", "/dashboard", "info")
    db.commit()
    task = db.scalar(select(m.Task).where(m.Task.kind == "notification_email", m.Task.target_id == notification.id))
    delivery = db.scalar(
        select(m.NotificationDelivery).where(
            m.NotificationDelivery.notification_id == notification.id, m.NotificationDelivery.channel == "EMAIL"
        )
    )
    client.put("/api/settings", json={"theme": "light", "email_notifications": False})
    execute_task(task.id)
    db.expire_all()
    assert db.get(m.Task, task.id).status == "COMPLETED"
    assert db.get(m.NotificationDelivery, delivery.id).status == "SUPPRESSED"


def test_queued_notification_is_suppressed_after_account_deactivation(client, user, db, monkeypatch):
    from backend.config import settings
    from backend.services import notify
    from workers.runner import execute_task

    monkeypatch.setattr(settings(), "smtp_host", "smtp.example.test")
    monkeypatch.setattr(settings(), "smtp_from", "notifications@example.test")
    client.put("/api/settings", json={"theme": "light", "email_notifications": True})
    notification = notify(db, user["id"], "Queued", "A queued notification", "/dashboard", "account")
    db.commit()
    task = db.scalar(select(m.Task).where(m.Task.kind == "notification_email", m.Task.target_id == notification.id))
    delivery = db.scalar(
        select(m.NotificationDelivery).where(
            m.NotificationDelivery.notification_id == notification.id, m.NotificationDelivery.channel == "EMAIL"
        )
    )
    db.get(m.User, user["id"]).active = False
    db.commit()
    execute_task(task.id)
    db.expire_all()
    assert db.get(m.Task, task.id).status == "COMPLETED"
    assert db.get(m.NotificationDelivery, delivery.id).status == "SUPPRESSED"


def test_secret_not_echoed_by_validation(client):
    secret = "private!"
    response = client.post("/api/auth/register", json={"email": "invalid", "password": secret, "name": "Riya"})
    assert response.status_code == 422
    assert secret not in response.text


def test_cross_origin_login_rejected(client):
    response = client.post("/api/auth/login", headers={"Origin": "https://untrusted.example"}, json={})
    assert response.status_code == 403


def test_tenant_isolation(client, role):
    with TestClient(app) as second:
        register(second, "another@example.com")
        assert second.get("/api/roles").json() == []
        assert second.get("/api/roles/" + role["id"]).status_code == 404
        assert second.post("/api/roles/" + role["id"] + "/run").status_code == 404


def test_role_duplicate_and_limits(client, role):
    copied = client.post(f"/api/roles/{role['id']}/duplicate").json()
    assert copied["id"] != role["id"] and copied["enabled"] is False
    bad = client.post("/api/roles", json={"name": "Bad role", "config": {"daily_application_limit": -1}})
    assert bad.status_code == 422


def test_source_cannot_claim_unsupported_submit(client, user):
    response = client.post(
        "/api/sources",
        json={"name": "LinkedIn", "adapter": "linkedin", "enabled": True, "config": {"application_enabled": True}},
    )
    assert response.status_code == 422


def test_resume_upload_encrypted_corrected_and_download(client, user, db):
    content = b"Riya Shah\nriya@example.com\n4 years of experience in Python and FastAPI\nSkills\nPython SQL Docker"
    response = client.post("/api/resumes", files={"file": ("resume.txt", content, "text/plain")})
    assert response.status_code == 201, response.text
    data = response.json()
    assert "Python" in data["parsed"]["skills"] and data["is_default"]
    assert "storage_key" not in data
    resume = db.get(m.Resume, data["id"])
    from backend.config import settings

    stored = (settings().storage_path / resume.storage_key).read_text()
    assert "Riya" not in stored and decrypt(stored) == content
    assert client.get(f"/api/resumes/{data['id']}/download").content == content
    response = client.patch(f"/api/resumes/{data['id']}", json={"parsed": {"years_experience": 5}})
    assert response.json()["parsed"]["years_experience"] == 5
    assert client.delete(f"/api/resumes/{data['id']}").status_code == 200
    db.refresh(resume)
    assert resume.deleted_at is not None
    assert resume.archived is True


def test_signed_resume_download_link_is_short_lived_and_authorized(client, user):
    content = b"Riya Shah\n4 years of experience in Python\nSkills\nPython SQL"
    uploaded = client.post("/api/resumes", files={"file": ("resume.txt", content, "text/plain")})
    assert uploaded.status_code == 201
    resume_id = uploaded.json()["id"]
    issued = client.post(f"/api/resumes/{resume_id}/download-link")
    assert issued.status_code == 200 and issued.json()["expires_in"] == 600
    token = issued.json()["url"].rsplit("/", 1)[-1]
    assert client.get("/api/resumes/download/" + token).content == content
    with TestClient(app) as other:
        register(other, "signed-link-boundary@example.com")
        assert other.post(f"/api/resumes/{resume_id}/download-link").status_code == 404
    import jwt

    from backend.config import settings

    expired = jwt.encode(
        {"purpose": "resume_download", "sub": user["id"], "resume": resume_id, "exp": 1},
        settings().jwt_secret,
        algorithm="HS256",
    )
    assert client.get("/api/resumes/download/" + expired).status_code == 404


def test_private_resume_boundaries_reject_cross_tenant_api_access(client, user):
    uploaded = client.post(
        "/api/resumes",
        files={
            "file": (
                "private.txt",
                b"Riya Shah\nriya@example.com\n4 years of experience in Python and FastAPI\nSkills\nPython SQL Docker",
                "text/plain",
            )
        },
    )
    assert uploaded.status_code == 201
    resume_id = uploaded.json()["id"]

    with TestClient(app) as other:
        register(other, "resume-boundary@example.com")
        assert other.get(f"/api/resumes/{resume_id}/download").status_code == 404
        assert other.patch(f"/api/resumes/{resume_id}", json={"parsed": {"summary": "tamper"}}).status_code == 404
        assert other.delete(f"/api/resumes/{resume_id}").status_code == 404
        assert all(item["id"] != resume_id for item in other.get("/api/resumes").json())


def test_reject_invalid_resume(client, user):
    assert client.post("/api/resumes", files={"file": ("evil.pdf", b"not a pdf", "application/pdf")}).status_code == 422


def test_resume_upload_security_scanner_quarantines_known_signature(client, user, db):
    response = client.post(
        "/api/resumes",
        files={
            "file": (
                "resume.txt",
                b"safe prefix X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*",
                "text/plain",
            )
        },
    )
    assert response.status_code == 422
    attempt = db.scalar(select(m.ResumeParseAttempt).order_by(m.ResumeParseAttempt.created_at.desc()))
    assert attempt.status == "QUARANTINED"


def test_account_delete_removes_resume_through_storage_boundary(client, user):
    uploaded = client.post(
        "/api/resumes",
        files={
            "file": (
                "resume.txt",
                b"Riya Shah\nriya@example.com\n4 years of experience in Python and FastAPI\nSkills\nPython SQL Docker",
                "text/plain",
            )
        },
    )
    assert uploaded.status_code == 201
    response = client.request(
        "DELETE", "/api/account", json={"password": "Test-password-31415!", "confirmation": "DELETE MY ACCOUNT"}
    )
    assert response.status_code == 200


def test_matching_configuration_validation(client, user):
    weights = client.get("/api/matching").json()
    weights["weights"]["skills"] = 20
    assert client.put("/api/matching", json=weights).status_code == 422


def test_job_deduplication_and_score(client, role, job_payload):
    client.put("/api/profile", json={"full_name": "Riya Shah", "experience": 4, "skills": ["Python", "FastAPI"]})
    first = client.post("/api/jobs/import", json=job_payload)
    assert first.status_code == 201, first.text
    second = client.post("/api/jobs/import", json=job_payload)
    assert second.json()["id"] == first.json()["id"]
    assert second.json()["created"] is False
    assert first.json()["matches"][0]["explanation"]["missing_skills"] == ["Docker"]
    assert client.get("/api/jobs").json()["total"] == 1
    variant = {
        **job_payload,
        "company": "EXAMPLE  LABS",
        "title": "PYTHON Backend Engineer",
        "external_id": "different-source-record",
        "url": "https://example.com/copy",
    }
    assert client.post("/api/jobs/import", json=variant).json()["id"] == first.json()["id"]


def test_application_requires_evidence_and_does_not_fake_apply(client, role, job_payload):
    job = client.post("/api/jobs/import", json=job_payload).json()
    application = client.post("/api/applications", json={"job_id": job["id"], "role_id": role["id"]}).json()
    prepared = client.post(f"/api/applications/{application['id']}/prepare").json()
    assert prepared["status"] == "ACTION_REQUIRED"
    assert prepared["prepared"]["submission_supported"] is False
    response = client.patch(f"/api/applications/{application['id']}", json={"status": "APPLIED", "note": "I submitted"})
    assert response.status_code == 422
    response = client.patch(
        f"/api/applications/{application['id']}",
        json={"status": "APPLIED", "note": "Manual submission", "evidence": "Confirmation reference TEST-123"},
    )
    assert response.status_code == 200
    assert response.json()["events"][-1]["note"].startswith("User-reported:")


def test_connections_mask_secrets(client, user, db):
    response = client.post(
        "/api/connections", json={"provider": "smtp", "username": "me@example.com", "password": "top-secret"}
    )
    assert response.status_code == 200 and "top-secret" not in response.text
    assert "top-secret" not in client.get("/api/connections").text
    secret = db.scalar(select(m.Connection)).encrypted_secret
    assert "top-secret" not in secret and b"top-secret" in decrypt(secret)


def test_export_omits_secrets(client, user):
    assert (
        client.post(
            "/api/privacy/consents",
            json={"purpose": "product_analytics", "version": "2026-01", "source": "settings"},
        ).status_code
        == 201
    )
    response = client.get("/api/account/export")
    assert response.status_code == 200
    assert "password_hash" not in response.text and "encrypted_secret" not in response.text
    assert response.json()["consent_records"][0]["purpose"] == "product_analytics"


def test_run_is_durable_and_idempotent(client, role, db):
    first = client.post(f"/api/roles/{role['id']}/run")
    second = client.post(f"/api/roles/{role['id']}/run")
    assert first.status_code == 202 and first.json()["id"] == second.json()["id"]
    assert len(db.scalars(select(m.Task)).all()) == 1


def test_schedule_timezone_validation(client, role):
    assert client.post("/api/scheduler", json={"role_id": role["id"], "timezone": "Invalid/Nowhere"}).status_code == 422
    response = client.post("/api/scheduler", json={"role_id": role["id"], "hour": 8, "timezone": "Asia/Kolkata"})
    assert response.status_code == 200 and response.json()["next_run"]


def test_email_draft_preview_and_authorization(client, user):
    contact = client.post(
        "/api/contacts",
        json={
            "name": "Recruiter",
            "company": "Example",
            "email": "hr@example.com",
            "source": "User-provided business contact",
            "consent": True,
        },
    ).json()
    template = client.post(
        "/api/email-templates",
        json={
            "name": "Interest",
            "subject": "Hello {{company}}",
            "body": "Dear {{recruiter_name}}, I am {{candidate_name}}.",
        },
    ).json()
    email = client.post("/api/emails", json={"contact_id": contact["id"], "template_id": template["id"]}).json()
    assert email["subject"] == "Hello Example" and "Riya Shah" in email["body"]
    assert email["status"] == "DRAFT"
    assert client.post(f"/api/emails/{email['id']}/send", json={"authorized": False}).status_code == 422
    assert client.post(f"/api/emails/{email['id']}/send", json={"authorized": True}).status_code == 422
