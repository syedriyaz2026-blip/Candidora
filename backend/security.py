import hashlib
import json
import secrets
from datetime import timedelta

import jwt
from cryptography.fernet import Fernet
from fastapi import Depends, HTTPException, Request
from pwdlib import PasswordHash
from sqlalchemy import func, select
from sqlalchemy.orm import Session as DBSession

from backend.config import settings
from backend.db import get_db
from backend.models import Agency, AgencyMember, Audit, AuthAttempt, Session, User, utcnow

password_hasher = PasswordHash.recommended()
DUMMY_HASH = password_hasher.hash("not-a-real-user-password")


def encrypt(value: dict | bytes) -> str:
    raw = value if isinstance(value, bytes) else json.dumps(value).encode()
    return Fernet(settings().encryption_key.encode()).encrypt(raw).decode()


def decrypt(value: str) -> bytes:
    return Fernet(settings().encryption_key.encode()).decrypt(value.encode())


def audit(db, user_id, action, target_id, **detail):
    db.add(Audit(user_id=user_id, action=action, target_id=str(target_id), detail=detail))


def check_auth_rate(db, request):
    key = hashlib.sha256((request.client.host if request.client else "local").encode()).hexdigest()
    since = utcnow() - timedelta(minutes=15)
    count = db.scalar(
        select(func.count()).select_from(AuthAttempt).where(AuthAttempt.key == key, AuthAttempt.created_at > since)
    )
    if count >= 20:
        raise HTTPException(429, "Too many authentication attempts. Try again in 15 minutes.")
    db.add(AuthAttempt(key=key))
    db.commit()


def make_session(db, user, response):
    expires = utcnow() + timedelta(hours=settings().session_hours)
    session = Session(user_id=user.id, csrf=secrets.token_urlsafe(32), expires_at=expires)
    db.add(session)
    db.flush()
    token = jwt.encode(
        {"sub": user.id, "sid": session.id, "exp": expires, "iss": "job-agent", "aud": "job-agent-ui"},
        settings().jwt_secret,
        algorithm="HS256",
    )
    response.set_cookie(
        "jobagent_session",
        token,
        httponly=True,
        secure=settings().cookie_secure,
        samesite="strict",
        max_age=settings().session_hours * 3600,
        path="/api",
    )
    return session


def current_user(request: Request, db: DBSession = Depends(get_db)) -> User:
    token = request.cookies.get("jobagent_session")
    try:
        payload = jwt.decode(
            token,
            settings().jwt_secret,
            algorithms=["HS256"],
            issuer="job-agent",
            audience="job-agent-ui",
            options={"require": ["sub", "sid", "exp"]},
        )
        session = db.get(Session, payload["sid"])
        if not session or session.revoked or session.expires_at <= utcnow() or session.user_id != payload["sub"]:
            raise ValueError("Expired session")
        user = db.get(User, session.user_id)
        if not user or not user.active:
            raise ValueError("Inactive account")
    except (jwt.PyJWTError, ValueError, TypeError, KeyError):
        raise HTTPException(401, "Please sign in") from None
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        csrf = request.headers.get("x-csrf-token", "")
        if not secrets.compare_digest(csrf, session.csrf):
            raise HTTPException(403, "Invalid CSRF token")
    request.state.session = session
    return user


def admin_user(user: User = Depends(current_user)):
    if not user.is_admin:
        raise HTTPException(403, "Administrator access required")
    return user


def super_admin_user(user: User = Depends(current_user)):
    if not user.is_admin:
        raise HTTPException(403, "Super administrator access required")
    return user


def candidate_user(user: User = Depends(current_user)):
    if user.is_admin or user.account_type != "candidate":
        raise HTTPException(403, "Candidate access required")
    return user


def agency_user(user: User = Depends(current_user)):
    if user.is_admin or user.account_type != "agency":
        raise HTTPException(403, "Agency access required")
    return user


def verified_agency_user(user: User = Depends(current_user), db: DBSession = Depends(get_db)):
    if user.is_admin or user.account_type != "agency":
        raise HTTPException(403, "Agency access required")
    membership = db.scalar(
        select(AgencyMember).where(
            AgencyMember.user_id == user.id,
            AgencyMember.active.is_(True),
        ).order_by(AgencyMember.created_at, AgencyMember.id)
    )
    if not membership:
        raise HTTPException(403, "Agency verification is required for this action")
    agency = db.get(Agency, membership.agency_id)
    if not agency or agency.status not in {"VERIFIED", "APPROVED"}:
        raise HTTPException(403, "Agency verification is required for this action")
    return user


def agency_membership(db, user: User, agency_id: str | None = None, roles: set[str] | None = None):
    """Return an active membership, limited to the requested agency/roles."""
    statement = select(AgencyMember).where(AgencyMember.user_id == user.id, AgencyMember.active.is_(True))
    if agency_id:
        statement = statement.where(AgencyMember.agency_id == agency_id)
    membership = db.scalar(statement.order_by(AgencyMember.created_at, AgencyMember.id))
    if not membership or (roles and membership.role not in roles):
        raise HTTPException(403, "You are not authorized for this agency")
    agency = db.get(Agency, membership.agency_id)
    if not agency or agency.status not in {"VERIFIED", "APPROVED"}:
        raise HTTPException(403, "Agency verification is required for this action")
    return membership


def owned(db, model, object_id, user_id):
    record = db.scalar(select(model).where(model.id == object_id, model.user_id == user_id))
    if record is None:
        raise HTTPException(404, "Record not found")
    return record


def public(record):
    hidden = {
        "password_hash", "encrypted_secret", "encrypted_verifier", "state_hash", "storage_key", "csrf", "user_id",
        "owner_user_id", "agency_id",
    }
    result = {
        column.name: getattr(record, column.name) for column in record.__table__.columns if column.name not in hidden
    }
    if isinstance(record, User):
        result["account_type"] = "super_admin" if record.is_admin else record.account_type
    return result
