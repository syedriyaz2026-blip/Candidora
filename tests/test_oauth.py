import hashlib
import json
import time
from urllib.parse import parse_qs, urlsplit

import pytest
from sqlalchemy import select

from backend import models as m
from backend import oauth
from backend.config import settings
from backend.security import decrypt, encrypt


@pytest.fixture
def configured(monkeypatch):
    monkeypatch.setattr(settings(), "google_client_id", "test-client-id")
    monkeypatch.setattr(settings(), "google_client_secret", "test-client-secret")


def test_oauth_disabled_without_operator_configuration(client, user):
    assert client.post("/api/connections/oauth/gmail/start").status_code == 409
    assert client.get("/api/connections/oauth/providers").json()[0]["configured"] is False


def test_oauth_state_pkce_and_encrypted_token_storage(client, user, db, configured, monkeypatch):
    result = client.post("/api/connections/oauth/gmail/start")
    assert result.status_code == 200
    params = parse_qs(urlsplit(result.json()["url"]).query)
    assert params["code_challenge_method"] == ["S256"]
    state = params["state"][0]
    grant = db.scalar(select(m.OAuthGrant))
    assert grant.state_hash == hashlib.sha256(state.encode()).hexdigest()
    assert len(decrypt(grant.encrypted_verifier)) > 40
    assert "test-client-secret" not in result.text

    def request(method, url, **kwargs):
        if method == "POST":
            assert kwargs["data"]["code_verifier"]
            return {"access_token": "test-access", "refresh_token": "test-refresh", "expires_in": 3600}
        return {"email": "sender@example.com"}

    monkeypatch.setattr(oauth, "request_json", request)
    response = client.get(
        "/api/connections/oauth/gmail/callback", params={"state": state, "code": "test-code"}, follow_redirects=False
    )
    assert response.status_code == 303 and "connected" in response.headers["location"]
    db.rollback()
    connection = db.scalar(select(m.Connection).where(m.Connection.provider == "gmail"))
    assert connection.status == "CONNECTED"
    assert "test-access" not in connection.encrypted_secret
    assert json.loads(decrypt(connection.encrypted_secret))["account_email"] == "sender@example.com"
    assert "test-access" not in client.get("/api/connections").text
    assert (
        client.get("/api/connections/oauth/gmail/callback", params={"state": state, "code": "test-code"}).status_code
        == 400
    )


def test_oauth_rejects_wrong_browser_state(client, user, configured):
    client.post("/api/connections/oauth/gmail/start")
    response = client.get("/api/connections/oauth/gmail/callback", params={"state": "wrong", "code": "test"})
    assert response.status_code == 400


def test_oauth_refresh_and_provider_send_receipt(db, user, configured, monkeypatch):
    connection = m.Connection(
        user_id=user["id"],
        provider="gmail",
        encrypted_secret=encrypt(
            {
                "access_token": "old-token",
                "refresh_token": "refresh-token",
                "expires_at": time.time() - 1,
                "account_email": "sender@example.com",
            }
        ),
        status="CONNECTED",
    )
    db.add(connection)
    db.commit()
    requests = []

    def request(method, url, **kwargs):
        requests.append((url, kwargs))
        if url.endswith("/token"):
            return {"access_token": "new-token", "expires_in": 3600}
        return {"id": "actual-provider-receipt"}

    monkeypatch.setattr(oauth, "request_json", request)
    client = oauth.OAuthMailClient(db, connection)
    from email.message import EmailMessage

    mail = EmailMessage()
    mail["From"], mail["To"], mail["Subject"] = client.sender, "hr@example.com", "Test"
    mail.set_content("This is a test fixture; no real provider is contacted.")
    assert client.send_message(mail) == {}
    assert client.receipt == "gmail:actual-provider-receipt"
    assert requests[0][1]["data"]["grant_type"] == "refresh_token"
    assert requests[1][1]["headers"]["Authorization"] == "Bearer new-token"
