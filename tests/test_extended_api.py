"""Broader acceptance probes. Tests never send email or submit external applications."""

import io
from datetime import timedelta, timezone

import pytest
from docx import Document
from fastapi.testclient import TestClient
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
from sqlalchemy import func, select

from backend import models as m
from backend.config import settings
from backend.db import Base
from backend.main import app
from backend.rbac import assign_role_to_user
from backend.security import password_hasher
from tests.conftest import register
from workers.runner import execute_task


@pytest.fixture
def api(client, user):
    # Observe HTTP 500 responses rather than letting the client re-raise server exceptions.
    with TestClient(app, raise_server_exceptions=False) as probe:
        probe.cookies.update(client.cookies)
        probe.headers["X-CSRF-Token"] = client.headers["X-CSRF-Token"]
        yield probe


def upload(api, filename="resume.txt"):
    response = api.post(
        "/api/resumes",
        files={"file": (filename, b"Riya Shah\n5 years of experience in Python FastAPI Docker SQL")},
    )
    assert response.status_code == 201, response.text
    return response.json()


def contact(api):
    response = api.post(
        "/api/contacts",
        json={
            "name": "Hiring team",
            "company": "Example Labs",
            "email": "hr@example.com",
            "source": "Synthetic test fixture; no outreach",
            "consent": True,
        },
    )
    assert response.status_code == 201
    return response.json()


def test_all_private_list_endpoints_reject_anonymous_requests():
    with TestClient(app) as anonymous:
        for path in (
            "auth/me",
            "auth/sessions",
            "profile",
            "resumes",
            "roles",
            "sources",
            "connections",
            "jobs",
            "applications",
            "answer-bank",
            "contacts",
            "email-templates",
            "emails",
            "matching",
            "scheduler",
            "automation",
            "notifications",
            "companies",
            "dashboard",
            "daily-summary",
            "system-health",
            "admin",
            "settings",
            "account/export",
            "connections/oauth/providers",
        ):
            response = anonymous.get("/api/" + path)
            assert response.status_code == 401, (path, response.status_code)


def test_login_duplicate_accounts_revocation_and_cookie_flags(api, user):
    duplicate = api.post(
        "/api/auth/register",
        json={
            "name": "Duplicate",
            "email": user["email"].upper(),
            "password": "Test-password-31415!",
        },
    )
    assert duplicate.status_code == 409
    original = api.get("/api/auth/sessions").json()[0]
    with TestClient(app) as second:
        denied = second.post("/api/auth/login", json={"email": user["email"], "password": "Wrong-password-111"})
        assert denied.status_code == 401
        login = second.post(
            "/api/auth/login", json={"email": user["email"].upper(), "password": "Test-password-31415!"}
        )
        assert login.status_code == 200
        cookie = login.headers["set-cookie"].lower()
        assert "httponly" in cookie and "samesite=strict" in cookie and "path=/api" in cookie
        second.headers["X-CSRF-Token"] = login.json()["csrf"]
        assert api.delete("/api/auth/sessions/" + original["id"]).status_code == 200
        assert len(second.get("/api/auth/sessions").json()) == 1


def test_registration_operator_switch_and_privilege_injection(client, monkeypatch):
    payload = {"name": "Test", "email": "test@example.com", "password": "Test-password-31415!"}
    assert client.post("/api/auth/register", json={**payload, "is_admin": True}).status_code == 422
    monkeypatch.setattr(settings(), "allow_registration", False)
    assert client.post("/api/auth/register", json=payload).status_code == 403


def test_generic_resource_create_edit_delete_and_tenant_isolation(api, user):
    resources = {
        "contacts": {
            "name": "Hiring team",
            "company": "Example",
            "email": "hr@example.com",
            "source": "Test provenance",
        },
        "answer-bank": {"question": "Work authorization?", "answer": "Requires review", "category": "General"},
        "email-templates": {"name": "Introduction", "subject": "Hello {{company}}", "body": "Hello {{candidate_name}}"},
    }
    with TestClient(app) as other:
        register(other, "second@example.com")
        for path, payload in resources.items():
            row = api.post("/api/" + path, json=payload)
            assert row.status_code == 201
            target = "/api/" + path + "/" + row.json()["id"]
            assert other.get("/api/" + path).json() == []
            assert other.put(target, json=payload).status_code == 404
            assert other.delete(target).status_code == 404
            key = "answer" if path == "answer-bank" else "name"
            edited = {**payload, key: "Updated test value"}
            assert api.put(target, json=edited).json()[key] == "Updated test value"
            assert api.delete(target).status_code == 200
            assert api.get("/api/" + path).json() == []


def test_resume_formats_docx_and_pdf(api):
    doc = Document()
    doc.add_paragraph("Riya Shah")
    doc.add_paragraph("5 years of experience in Python FastAPI Docker")
    table = doc.add_table(rows=1, cols=1)
    table.cell(0, 0).text = "PostgreSQL and Kubernetes"
    data = io.BytesIO()
    doc.save(data)
    docx = api.post("/api/resumes", files={"file": ("resume.docx", data.getvalue())})
    assert docx.status_code == 201, docx.text
    assert "Kubernetes" in docx.json()["parsed"]["skills"]
    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})}
    )
    content = DecodedStreamObject()
    content.set_data(b"BT /F1 12 Tf 40 740 Td (Riya Shah - 5 years of experience in Python and FastAPI) Tj ET")
    page[NameObject("/Contents")] = writer._add_object(content)
    data = io.BytesIO()
    writer.write(data)
    pdf = api.post("/api/resumes", files={"file": ("resume.pdf", data.getvalue())})
    assert pdf.status_code == 201, pdf.text
    assert "Python" in pdf.json()["parsed"]["skills"]


def test_resume_defaults_archiving_and_foreign_download(api, role):
    first, second = upload(api), upload(api, "second.txt")
    assert first["is_default"] and not second["is_default"]
    assert api.patch(f"/api/resumes/{second['id']}", json={"is_default": True}).status_code == 200
    assert sum(row["is_default"] for row in api.get("/api/resumes").json()) == 1
    assert api.patch(f"/api/resumes/{second['id']}", json={"archived": True}).json()["is_default"] is False
    assert (
        api.put(f"/api/roles/{role['id']}", json={"name": role["name"], "resume_id": second["id"]}).status_code == 422
    )
    with TestClient(app) as other:
        register(other, "other@example.com")
        assert other.get(f"/api/resumes/{first['id']}/download").status_code == 404
        assert other.delete(f"/api/resumes/{first['id']}").status_code == 404


def test_null_resume_correction_never_causes_server_error(api):
    resume = upload(api)
    response = api.patch(f"/api/resumes/{resume['id']}", json={"parsed": None})
    assert response.status_code in {200, 422}, response.text


def test_contact_follow_up_requires_timezone_and_is_stored_as_utc(api):
    payload = {
        "name": "Hiring team",
        "company": "Example Labs",
        "email": "hr@example.com",
        "source": "Synthetic test fixture; no outreach",
        "follow_up_at": "2030-06-01T09:30",
    }
    assert api.post("/api/contacts", json=payload).status_code == 422
    payload["follow_up_at"] = "2030-06-01T09:30:00+05:30"
    created = api.post("/api/contacts", json=payload)
    assert created.status_code == 201, created.text
    assert created.json()["follow_up_at"].startswith("2030-06-01T04:00:00")


def test_non_numeric_resume_correction_is_rejected(api):
    resume = upload(api)
    for invalid in ("five", -1, 71):
        response = api.patch(f"/api/resumes/{resume['id']}", json={"parsed": {"years_experience": invalid}})
        assert response.status_code == 422


def test_resume_structured_fields_are_typed(api):
    resume = upload(api)
    response = api.patch(f"/api/resumes/{resume['id']}", json={"parsed": {"summary": {"unexpected": "object"}}})
    assert response.status_code == 422, "Non-text summary accepted into a text field"


def test_request_size_limits_cover_chunked_requests(api, monkeypatch):
    monkeypatch.setattr(settings(), "max_upload_mb", 1)
    body = b'{"summary":"' + b"x" * (2 * 1024 * 1024 + 1) + b'"}'
    assert api.put("/api/profile", content=body, headers={"Content-Type": "application/json"}).status_code == 413
    chunks = (body[offset : offset + 65536] for offset in range(0, len(body), 65536))
    response = api.put("/api/profile", content=chunks, headers={"Content-Type": "application/json"})
    assert response.status_code == 413, "Chunked body bypassed request-size guard"


def test_source_edits_delete_references_and_manual_health(api, role):
    source = api.post("/api/sources", json={"name": "Test manual source", "adapter": "manual", "enabled": True}).json()
    assert api.post(f"/api/sources/{source['id']}/test").json()["status"] == "MANUAL"
    config = {**role["config"], "source_ids": [source["id"]]}
    assert api.put(f"/api/roles/{role['id']}", json={"name": role["name"], "config": config}).status_code == 200
    assert (
        api.put(f"/api/sources/{source['id']}", json={"name": "Edited source", "adapter": "manual"}).status_code == 200
    )
    assert api.delete(f"/api/sources/{source['id']}").status_code == 200
    assert api.get(f"/api/roles/{role['id']}").json()["config"]["source_ids"] == []


def test_job_search_filter_pagination_ignore_and_foreign_references(api, role, job_payload):
    job = api.post("/api/jobs/import", json=job_payload).json()
    assert api.get("/api/jobs", params={"q": "Python", "work_mode": "Hybrid", "page_size": 1}).json()["total"] == 1
    assert api.get("/api/jobs", params={"q": "' OR 1=1 --"}).json()["total"] == 0
    assert api.get("/api/jobs", params={"q": "%"}).json()["total"] == 0
    assert api.get("/api/jobs", params={"page": 0}).status_code == 422
    assert api.get("/api/jobs", params={"page": 2, "page_size": 1}).json()["items"] == []
    assert api.post(f"/api/jobs/{job['id']}/ignore").json()["ignored"]
    assert api.get("/api/jobs").json()["total"] == 0
    assert api.get("/api/jobs?show_ignored=true").json()["total"] == 1
    with TestClient(app) as other:
        register(other, "foreign@example.com")
        assert other.get(f"/api/jobs/{job['id']}").status_code == 404
        assert other.post("/api/jobs/import", json=job_payload).status_code == 404
        assert other.post("/api/applications", json={"job_id": job["id"], "role_id": role["id"]}).status_code == 404


def test_application_duplicate_quota_and_post_submission_preparation(api, role, job_payload):
    role["config"]["daily_application_limit"] = 0
    assert api.put(f"/api/roles/{role['id']}", json={"name": role["name"], "config": role["config"]}).status_code == 200
    job = api.post("/api/jobs/import", json=job_payload).json()
    data = {"job_id": job["id"], "role_id": role["id"]}
    application = api.post("/api/applications", json=data).json()
    assert api.post("/api/applications", json=data).json()["id"] == application["id"]
    status = {"status": "APPLIED", "note": "Synthetic reported submission", "evidence": "TEST ONLY"}
    assert api.patch(f"/api/applications/{application['id']}", json=status).status_code == 429
    role["config"]["daily_application_limit"] = 1
    api.put(f"/api/roles/{role['id']}", json={"name": role["name"], "config": role["config"]})
    assert api.patch(f"/api/applications/{application['id']}", json=status).status_code == 200
    assert api.post(f"/api/applications/{application['id']}/prepare").status_code == 409


def test_scheduler_edit_cancel_retry_and_role_delete(api, role, db):
    data = {"role_id": role["id"], "timezone": "Asia/Kolkata", "enabled": False}
    first = api.post("/api/scheduler", json=data).json()
    second = api.post("/api/scheduler", json={**data, "hour": 11}).json()
    assert first["id"] == second["id"] and len(api.get("/api/scheduler").json()) == 1
    run = api.post(f"/api/roles/{role['id']}/run").json()
    assert api.post(f"/api/automation/{run['id']}/retry").status_code == 409
    assert api.post(f"/api/automation/{run['id']}/cancel").json()["status"] == "CANCELLED"
    task = db.scalar(select(m.Task).where(m.Task.target_id == run["id"]))
    execute_task(task.id)
    assert api.get(f"/api/automation/{run['id']}").json()["status"] == "CANCELLED"
    assert api.post(f"/api/automation/{run['id']}/retry").json()["status"] == "QUEUED"
    assert api.delete(f"/api/roles/{role['id']}").status_code == 200
    assert api.get("/api/scheduler").json() == []
    db.refresh(task)
    assert task.status == "CANCELLED"


def test_email_schedule_cancel_and_disconnect_without_transport(api, db, user):
    recipient = contact(api)
    db.add(m.Connection(user_id=user["id"], provider="gmail", status="CONNECTED", encrypted_secret="fixture-not-used"))
    db.commit()
    draft = api.post(
        "/api/emails",
        json={
            "contact_id": recipient["id"],
            "provider": "gmail",
            "subject": "Test only",
            "body": "Never send this fixture",
        },
    ).json()
    path = f"/api/emails/{draft['id']}"
    assert api.patch(path, json={"subject": "Edited", "body": "Draft edit"}).status_code == 200
    assert (
        api.post(path + "/send", json={"authorized": True, "scheduled_at": "2020-01-01T10:00:00Z"}).status_code == 422
    )
    when = (m.utcnow().replace(tzinfo=timezone.utc) + timedelta(days=2)).isoformat()
    scheduled = api.post(path + "/send", json={"authorized": True, "scheduled_at": when})
    assert scheduled.status_code == 202 and scheduled.json()["status"] == "SCHEDULED"
    assert api.post(path + "/send", json={"authorized": True}).status_code == 409
    assert api.patch(path, json={"subject": "Changed", "body": "Forbidden after authorization"}).status_code == 409
    assert api.post(path + "/cancel").json()["status"] == "CANCELLED"
    assert db.scalar(select(m.Task).where(m.Task.target_id == draft["id"])).status == "CANCELLED"
    connection_id = api.get("/api/connections").json()[0]["id"]
    assert api.delete("/api/connections/" + connection_id).status_code == 200
    assert api.get("/api/connections").json() == []


def test_notifications_preferences_dashboard_admin_and_summary(api, user, db):
    db.add(m.Notification(user_id=user["id"], title="Test notification", body="Synthetic only"))
    db.commit()
    assert api.post("/api/notifications/read-all").status_code == 200
    assert all(row["read"] for row in api.get("/api/notifications").json())
    payload = {"theme": "dark", "daily_summary": False, "high_match_notifications": False}
    assert api.put("/api/settings", json=payload).json()["preferences"] == payload
    assert api.get("/api/settings").json()["preferences"] == payload
    assert len(api.get("/api/dashboard?days=30").json()["activity"]) == 30
    assert api.get("/api/dashboard?days=1000").status_code == 422
    assert api.get("/api/daily-summary").json()["jobs_found"] == 0
    assert api.get("/api/admin").status_code == 403
    admin = db.get(m.User, user["id"])
    admin.is_admin = True
    db.commit()
    assert api.get("/api/admin").status_code == 403
    assign_role_to_user(db, admin.id, "super_admin", is_primary=True)
    db.commit()
    result = api.get("/api/admin")
    assert result.status_code == 200 and "password_hash" not in result.text


def test_admin_menu_configuration_is_local_and_rbac_backed(api, user, db):
    admin = db.get(m.User, user["id"])
    admin.is_admin = True
    organization = m.Organization(name="Menu organization", normalized_name="menu-organization")
    db.add(organization)
    db.flush()
    admin.organization_id = organization.id
    assign_role_to_user(db, admin.id, "super_admin", is_primary=True)
    db.commit()
    saved = api.put(
        "/api/admin/menu-config",
        json={"items": [{"key": "custom_reports", "label": "Custom reports", "route": "/reports"}]},
    )
    assert saved.status_code == 200, saved.text
    menu = api.get("/api/admin/menu")
    assert menu.status_code == 200
    assert menu.json()["custom_items"][0]["key"] == "custom_reports"


def test_admin_password_recovery_links_never_export_plaintext_passwords(api, user, db):
    admin = db.get(m.User, user["id"])
    admin.is_admin = True
    organization = m.Organization(name="Recovery organization", normalized_name="recovery-organization")
    db.add(organization)
    db.flush()
    admin.organization_id = organization.id
    assign_role_to_user(db, admin.id, "super_admin", is_primary=True)
    target = m.User(
        email="target@example.com",
        name="Target",
        password_hash=password_hasher.hash("Initial-password-31415!"),
        organization_id=organization.id,
    )
    db.add(target)
    db.commit()
    response = api.post("/api/admin/users/password-recovery-links", json={"user_ids": [target.id]})
    assert response.status_code == 200, response.text
    assert response.json()["plaintext_passwords"] is False
    notice = db.scalar(
        select(m.Notification).where(m.Notification.user_id == target.id, m.Notification.category == "account")
    )
    assert notice and "/reset-password?token=" in notice.href


def test_notification_deduplication_and_pagination(api, user, db):
    from backend.services import notify

    first = notify(db, user["id"], "Same event", "Do not duplicate", "/dashboard", "application")
    second = notify(db, user["id"], "Same event", "Do not duplicate", "/dashboard", "application")
    db.commit()
    assert first.id == second.id
    page = api.get("/api/notifications?page=1&page_size=1")
    assert page.status_code == 200 and page.json()["total"] >= 1 and len(page.json()["items"]) == 1


def test_notification_dedupe_constraint_preserves_null_legacy_rows(db, user):
    from sqlalchemy.exc import IntegrityError

    first = m.Notification(user_id=user["id"], title="First", body="One", dedupe_key="stable-key")
    second = m.Notification(user_id=user["id"], title="Second", body="Two", dedupe_key="stable-key")
    db.add(first)
    db.commit()
    db.add(second)
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()
    db.add_all(
        [
            m.Notification(user_id=user["id"], title="Legacy one", body="One", dedupe_key=None),
            m.Notification(user_id=user["id"], title="Legacy two", body="Two", dedupe_key=None),
        ]
    )
    db.commit()
    assert db.query(m.Notification).filter(m.Notification.dedupe_key.is_(None)).count() == 2


def test_account_delete_requires_password_and_cascades_only_own_data(api, user, db):
    resume = upload(api)
    stored_file = settings().storage_path / db.get(m.Resume, resume["id"]).storage_key
    contact(api)
    with TestClient(app) as other:
        other_user = register(other, "surviving@example.com")
        assert (
            api.request(
                "DELETE", "/api/account", json={"password": "wrong", "confirmation": "DELETE MY ACCOUNT"}
            ).status_code
            == 403
        )
        assert (
            api.request(
                "DELETE", "/api/account", json={"password": "Test-password-31415!", "confirmation": "DELETE MY ACCOUNT"}
            ).status_code
            == 200
        )
        assert not stored_file.exists()
        assert api.get("/api/auth/me").status_code == 401
        assert other.get("/api/auth/me").json()["user"]["id"] == other_user["id"]
    db.expire_all()
    assert db.get(m.User, user["id"]) is None
    for mapper in Base.registry.mappers:
        model = mapper.class_
        if hasattr(model, "user_id"):
            assert db.scalar(select(func.count()).select_from(model).where(model.user_id == user["id"])) == 0
