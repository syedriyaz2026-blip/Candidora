"""Provider OAuth and send-only email transport. No tokens are returned to the browser."""

import base64
import hashlib
import json
import re
import secrets
import time
from datetime import timedelta
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from sqlalchemy import select

from backend import models as m
from backend.config import settings
from backend.db import get_db
from backend.security import audit, current_user, decrypt, encrypt

router = APIRouter(prefix="/api/connections/oauth", tags=["Email OAuth"])


def provider_config(provider):
    config = settings()
    if provider in {"gmail", "google_calendar"}:
        return {
            "client_id": config.google_client_id,
            "client_secret": config.google_client_secret,
            "authorize": "https://accounts.google.com/o/oauth2/v2/auth",
            "token": "https://oauth2.googleapis.com/token",
            "profile": "https://openidconnect.googleapis.com/v1/userinfo",
            "scope": "openid email "
            + (
                "https://www.googleapis.com/auth/calendar.events"
                if provider == "google_calendar"
                else "https://www.googleapis.com/auth/gmail.send"
            ),
        }
    if provider in {"outlook", "outlook_calendar"}:
        if not re.fullmatch(r"[A-Za-z0-9.-]{1,100}", config.microsoft_tenant):
            raise ValueError("Invalid Microsoft tenant configuration")
        root = f"https://login.microsoftonline.com/{config.microsoft_tenant}/oauth2/v2.0"
        return {
            "client_id": config.microsoft_client_id,
            "client_secret": config.microsoft_client_secret,
            "authorize": root + "/authorize",
            "token": root + "/token",
            "profile": "https://graph.microsoft.com/v1.0/me",
            "scope": "offline_access https://graph.microsoft.com/User.Read "
            + (
                "https://graph.microsoft.com/Calendars.ReadWrite"
                if provider == "outlook_calendar"
                else "https://graph.microsoft.com/Mail.Send"
            ),
        }
    raise HTTPException(404, "Unknown email provider")


def callback_url(provider):
    return settings().frontend_origin.rstrip("/") + "/api/connections/oauth/" + provider + "/callback"


def request_json(method, url, **kwargs):
    try:
        with httpx.Client(timeout=20, follow_redirects=False, trust_env=False) as client:
            response = client.request(method, url, **kwargs)
            response.raise_for_status()
            return response.json() if response.content else {}
    except (httpx.HTTPError, ValueError):
        raise ValueError("Email provider request failed; reconnect or review the provider configuration") from None


@router.get("/providers")
def availability(user=Depends(current_user)):
    return [
        {
            "provider": name,
            "configured": bool(provider_config(name)["client_id"] and provider_config(name)["client_secret"]),
        }
        for name in ("gmail", "outlook", "google_calendar", "outlook_calendar")
    ]


@router.post("/{provider}/start")
def start(provider: str, request: Request, response: Response, user=Depends(current_user), db=Depends(get_db)):
    config = provider_config(provider)
    if not config["client_id"] or not config["client_secret"]:
        raise HTTPException(409, "An administrator must configure this provider's OAuth client ID and secret")
    from backend.services import quota

    quota(db, user.id, "oauth-start", 10, hourly=True)
    state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    grant = m.OAuthGrant(
        user_id=user.id,
        provider=provider,
        session_id=request.state.session.id,
        state_hash=hashlib.sha256(state.encode()).hexdigest(),
        encrypted_verifier=encrypt(verifier.encode()),
        expires_at=m.utcnow() + timedelta(minutes=10),
    )
    db.add(grant)
    db.commit()
    # Strict session cookies are not sent on the cross-site provider callback. This short-lived Lax nonce
    # binds the callback browser to the single-use grant and the original unrevoked session.
    response.set_cookie(
        "jobagent_oauth_" + provider,
        state,
        httponly=True,
        secure=settings().cookie_secure,
        samesite="lax",
        max_age=600,
        path="/api/connections/oauth/" + provider,
    )
    params = {
        "client_id": config["client_id"],
        "redirect_uri": callback_url(provider),
        "response_type": "code",
        "scope": config["scope"],
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    if provider == "gmail":
        params.update(access_type="offline", prompt="consent")
    return {"url": config["authorize"] + "?" + urlencode(params)}


@router.get("/{provider}/callback")
def callback(provider: str, request: Request, state: str = "", code: str = "", error: str = "", db=Depends(get_db)):
    config = provider_config(provider)
    cookie = request.cookies.get("jobagent_oauth_" + provider, "")
    if not state or not cookie or not secrets.compare_digest(state, cookie):
        raise HTTPException(400, "OAuth state did not match the initiating browser")
    grant = db.scalar(
        select(m.OAuthGrant)
        .where(m.OAuthGrant.state_hash == hashlib.sha256(state.encode()).hexdigest(), m.OAuthGrant.provider == provider)
        .with_for_update()
    )
    if not grant or grant.expires_at <= m.utcnow():
        raise HTTPException(400, "OAuth request expired or was already used")
    session = db.get(m.Session, grant.session_id)
    user = db.get(m.User, grant.user_id)
    if (
        not session
        or session.revoked
        or session.expires_at <= m.utcnow()
        or (
            session.last_activity_at
            and session.last_activity_at <= m.utcnow() - timedelta(minutes=settings().session_idle_minutes)
        )
        or not user
        or not user.active
    ):
        raise HTTPException(400, "The initiating session is no longer active")
    verifier = decrypt(grant.encrypted_verifier).decode()
    db.delete(grant)
    db.commit()  # Consume before token exchange, including denied/failed attempts.

    def redirect(outcome):
        response = RedirectResponse(settings().frontend_origin + "/connections?oauth=" + outcome, 303)
        response.delete_cookie("jobagent_oauth_" + provider, path="/api/connections/oauth/" + provider)
        return response

    if error:
        return redirect("denied")
    if not code:
        return redirect("failed")
    try:
        token = request_json(
            "POST",
            config["token"],
            data={
                "grant_type": "authorization_code",
                "code": code,
                "client_id": config["client_id"],
                "client_secret": config["client_secret"],
                "redirect_uri": callback_url(provider),
                "code_verifier": verifier,
            },
        )
        identity = request_json("GET", config["profile"], headers={"Authorization": "Bearer " + token["access_token"]})
        account = identity.get("email") or identity.get("mail") or identity.get("userPrincipalName")
        if not account or "@" not in account:
            raise ValueError("Provider did not identify an email account")
        token["account_email"] = account
        token["expires_at"] = time.time() + int(token.get("expires_in", 3600))
        connection = db.scalar(
            select(m.Connection).where(m.Connection.user_id == user.id, m.Connection.provider == provider)
        )
        if not connection:
            connection = m.Connection(user_id=user.id, provider=provider)
            db.add(connection)
        elif not token.get("refresh_token"):
            old = json.loads(decrypt(connection.encrypted_secret))
            token["refresh_token"] = old.get("refresh_token")
        connection.encrypted_secret = encrypt(token)
        connection.status, connection.tested_at = "CONNECTED", m.utcnow()
        db.flush()
        audit(db, user.id, "connection.oauth_connected", connection.id)
        db.commit()
        return redirect("connected")
    except (ValueError, KeyError, TypeError):
        return redirect("failed")


def access_token(db, connection):
    db.refresh(connection, with_for_update=True)
    token = json.loads(decrypt(connection.encrypted_secret))
    if token.get("expires_at", 0) <= time.time() + 60:
        if not token.get("refresh_token"):
            raise ValueError("Email authorization expired; reconnect this provider")
        config = provider_config(connection.provider)
        updated = request_json(
            "POST",
            config["token"],
            data={
                "grant_type": "refresh_token",
                "refresh_token": token["refresh_token"],
                "client_id": config["client_id"],
                "client_secret": config["client_secret"],
            },
        )
        token.update(updated)
        token["expires_at"] = time.time() + int(updated.get("expires_in", 3600))
        connection.encrypted_secret = encrypt(token)
        db.commit()
    return token


def test_oauth(db, connection):
    token = access_token(db, connection)
    request_json(
        "GET",
        provider_config(connection.provider)["profile"],
        headers={"Authorization": "Bearer " + token["access_token"]},
    )


class OAuthMailClient:
    def __init__(self, db, connection):
        self.provider = connection.provider
        self.token = access_token(db, connection)
        self.sender = self.token["account_email"]
        self.receipt = None

    def send_message(self, mail):
        headers = {"Authorization": "Bearer " + self.token["access_token"]}
        if self.provider == "gmail":
            payload = {"raw": base64.urlsafe_b64encode(mail.as_bytes()).decode()}
            result = request_json(
                "POST", "https://gmail.googleapis.com/gmail/v1/users/me/messages/send", headers=headers, json=payload
            )
            if not result.get("id"):
                raise ValueError("Gmail returned no send receipt")
            self.receipt = "gmail:" + result["id"]
        else:
            payload = {
                "message": {
                    "subject": str(mail["Subject"]),
                    "body": {"contentType": "Text", "content": mail.get_content()},
                    "toRecipients": [{"emailAddress": {"address": str(mail["To"])}}],
                },
                "saveToSentItems": True,
            }
            request_json("POST", "https://graph.microsoft.com/v1.0/me/sendMail", headers=headers, json=payload)
            # Graph accepts asynchronously and does not return a message ID. Preserve the local Message-ID
            # as a correlation reference, not as a fabricated provider delivery receipt.
            self.receipt = "outlook-accepted:" + str(mail["Message-ID"])
        return {}

    def close(self):
        pass
