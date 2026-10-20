from fastapi.testclient import TestClient

from backend.main import app


def test_saved_searches_are_tenant_scoped_and_persisted(client, user):
    payload = [{"name": "Remote Python", "query": "q=Python&work_mode=Remote"}]
    saved = client.put("/api/saved-searches", json=payload)
    assert saved.status_code == 200
    assert saved.json()["items"] == payload
    assert client.get("/api/saved-searches").json()["items"] == payload

    with TestClient(app) as other:
        response = other.post(
            "/api/auth/register",
            json={"email": "saved@example.com", "name": "Other User", "password": "Test-password-31415!"},
        )
        assert response.status_code == 201
        other.headers["X-CSRF-Token"] = response.json()["csrf"]
        assert other.get("/api/saved-searches").json()["items"] == []


def test_saved_search_alert_preferences_are_persisted(client, user):
    payload = [{"name": "Daily remote roles", "query": "work_mode=Remote", "alert_enabled": True, "frequency": "daily"}]
    response = client.put("/api/saved-searches", json=payload)
    assert response.status_code == 200
    assert response.json()["items"] == payload


def test_saved_jobs_are_tenant_scoped_and_deduplicated(client, user):
    response = client.put("/api/saved-jobs", json=["missing", "missing"])
    assert response.status_code == 200
    assert response.json()["items"] == []
    assert client.get("/api/saved-jobs").json()["items"] == []
    assert client.get("/api/jobs?saved_only=true").json()["items"] == []
