import hashlib
import secrets
import smtplib
import time
from datetime import timedelta

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from backend import mfa
from backend import models as m
from backend import schemas as s
from backend.api_gateway import limiter
from backend.config import settings
from backend.db import get_db
from backend.platform_governance import record_security_event
from backend.rbac import assign_role_to_user, init_rbac
from backend.security import (
    DUMMY_HASH,
    TOKEN_AUDIENCE,
    TOKEN_ISSUER,
    audit,
    check_auth_rate,
    current_user,
    decrypt,
    encrypt,
    make_session,
    password_hasher,
    public,
    recovery_digest,
)
from backend.services import notify

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


def valid_mfa_code(row, value: str, consume: bool = False) -> bool:
    secret = decrypt(row.value.get("secret", "")).decode() if row.value.get("secret") else ""
    if secret and mfa.verify(secret, value):
        return True
    digest = mfa.backup_hash(value)
    hashes = row.value.get("backup_hashes", [])
    if digest not in hashes:
        return False
    if consume:
        row.value = {**row.value, "backup_hashes": [item for item in hashes if item != digest]}
    return True


def get_default_role_for_registration(account_type: str) -> str:
    if account_type == "agency":
        return "agency_admin"
    if account_type == "candidate":
        return "candidate"
    return "company_admin"


@router.post("/register", status_code=201)
def register(data: s.Register, request: Request, response: Response, db=Depends(get_db)):
    if not settings().allow_registration:
        raise HTTPException(403, "Registration is disabled")
    check_auth_rate(db, request)

    init_rbac(db)

    default_role = get_default_role_for_registration(data.account_type)
    user = m.User(
        email=str(data.email).lower(),
        name=data.name,
        account_type=data.account_type,
        password_hash=password_hasher.hash(data.password),
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Unable to create account with this email") from None

    assign_role_to_user(db, user.id, default_role, is_primary=True)

    if data.account_type == "agency":
        agency = m.Agency(
            owner_user_id=user.id,
            name=data.organization_name or user.name,
            status="PENDING",
            contact_email=str(data.organization_contact_email or data.email).lower(),
            contact_phone=data.organization_phone,
            website=str(data.organization_website or ""),
            verification_info={"submitted": data.verification_information} if data.verification_information else {},
        )
        db.add(agency)
        db.flush()
        db.add(m.AgencyMember(agency_id=agency.id, user_id=user.id, role="OWNER", role_id=None, active=True))
    elif data.account_type == "company":
        organization = m.Organization(
            name=data.organization_name or user.name,
            normalized_name=(data.organization_name or user.name).strip().casefold(),
            status="PENDING",
            contact_email=str(data.organization_contact_email or data.email).lower(),
            contact_phone=data.organization_phone,
            website=str(data.organization_website or ""),
            org_metadata={"verification_information": data.verification_information},
        )
        db.add(organization)
        db.flush()
        user.organization_id = organization.id

    db.add(
        m.Profile(user_id=user.id, data=s.ProfileInput(full_name=user.name, email=user.email).model_dump(mode="json"))
    )
    db.add(m.MatchingConfig(user_id=user.id, weights=s.DEFAULT_WEIGHTS))
    for name, adapter in [
        ("LinkedIn", "linkedin"),
        ("Naukri", "naukri"),
        ("Indeed", "indeed"),
        ("Manual import", "manual"),
    ]:
        db.add(
            m.Source(
                user_id=user.id,
                name=name,
                adapter=adapter,
                status="MANUAL",
                enabled=adapter == "manual",
                config=s.SourceConfig().model_dump(),
            )
        )
    session = make_session(db, user, response)
    audit(db, user.id, "auth.register", user.id)
    db.commit()
    return {"user": public(user), "csrf": session.csrf}


@router.post("/login")
@limiter.limit("10/minute")
def login(data: s.Login, request: Request, response: Response, db=Depends(get_db)):
    email = str(data.email).lower().strip()
    check_auth_rate(db, request, email)
    user = db.scalar(select(m.User).where(m.User.email == email))
    if user and user.locked_until and user.locked_until > m.utcnow():
        raise HTTPException(429, "This account is temporarily locked. Try again later.")
    valid = password_hasher.verify(data.password, user.password_hash if user else DUMMY_HASH)
    if not user or not valid or not user.active:
        if user:
            user.login_failure_count += 1
            if user.login_failure_count >= 5:
                user.locked_until = m.utcnow() + timedelta(minutes=15)
        record_security_event(
            db,
            event_type="auth.login_failed",
            severity="MEDIUM",
            actor_user_id=user.id if user else None,
            target_type="USER" if user else None,
            target_id=user.id if user else None,
            ip_address=request.client.host if request.client else None,
            user_agent=request.headers.get("user-agent", "")[:300],
            action_taken="Login rejected",
        )
        db.commit()
        raise HTTPException(401, "Email or password is incorrect")
    user.last_login_at = m.utcnow()
    user.login_failure_count = 0
    user.locked_until = None
    mfa_setting = db.scalar(
        select(m.SystemSetting).where(m.SystemSetting.user_id == user.id, m.SystemSetting.key == "mfa")
    )
    if mfa_setting and mfa_setting.value.get("enabled"):
        challenge = jwt.encode(
            {
                "sub": user.id,
                "purpose": "mfa",
                "exp": int(time.time()) + 300,
                "iss": TOKEN_ISSUER,
                "aud": TOKEN_AUDIENCE,
            },
            settings().jwt_secret,
            algorithm="HS256",
        )
        return {"mfa_required": True, "challenge": challenge}
    session = make_session(db, user, response)
    audit(
        db,
        user.id,
        "auth.login",
        session.id,
        ip=request.client.host if request.client else "unknown",
        user_agent=request.headers.get("user-agent", "")[:300],
    )
    db.commit()
    return {"user": public(user), "csrf": session.csrf}


@router.post("/otp/request")
def request_ess_otp(data: dict, request: Request, db=Depends(get_db)):
    """Issue a short-lived ESS sign-in code through the local notification channel."""
    check_auth_rate(db, request, str(data.get("email") or ""))
    email = str(data.get("email") or "").lower().strip()
    user = db.scalar(select(m.User).where(m.User.email == email, m.User.active.is_(True)))
    if user:
        code = f"{secrets.randbelow(1_000_000):06d}"
        row = db.scalar(
            select(m.SystemSetting).where(m.SystemSetting.user_id == user.id, m.SystemSetting.key == "ess_otp")
        )
        if not row:
            row = m.SystemSetting(user_id=user.id, key="ess_otp")
            db.add(row)
        row.value = {"digest": hashlib.sha256(code.encode()).hexdigest(), "expires_at": m.utcnow().timestamp() + 300}
        notify(
            db,
            user.id,
            "Your Candidora ESS sign-in code",
            f"Your one-time sign-in code is {code}. It expires in five minutes.",
            "/self-service",
            "account",
        )
        audit(db, user.id, "auth.ess_otp.requested", user.id)
    db.commit()
    return {
        "ok": True,
        "message": "If that account exists, a sign-in code was sent through the local notification channel.",
        "local_only": True,
    }


@router.post("/otp/sign-in")
@limiter.limit("10/minute")
def ess_otp_sign_in(data: dict, request: Request, response: Response, db=Depends(get_db)):
    check_auth_rate(db, request, str(data.get("email") or ""))
    email = str(data.get("email") or "").lower().strip()
    code = str(data.get("code") or "").strip()
    user = db.scalar(select(m.User).where(m.User.email == email, m.User.active.is_(True)))
    row = (
        db.scalar(
            select(m.SystemSetting).where(
                m.SystemSetting.user_id == (user.id if user else ""), m.SystemSetting.key == "ess_otp"
            )
        )
        if user
        else None
    )
    if (
        not user
        or not row
        or row.value.get("expires_at", 0) < m.utcnow().timestamp()
        or not secrets.compare_digest(row.value.get("digest", ""), hashlib.sha256(code.encode()).hexdigest())
    ):
        raise HTTPException(401, "The ESS sign-in code is invalid or expired")
    row.value = {"used": True, "used_at": m.utcnow().isoformat()}
    session = make_session(db, user, response)
    audit(db, user.id, "auth.ess_otp.signed_in", session.id)
    db.commit()
    return {"user": public(user), "csrf": session.csrf, "local_only": True}


@router.post("/password/recovery")
def request_password_recovery(data: s.PasswordRecoveryRequest, request: Request, db=Depends(get_db)):
    """Create a single-use, short-lived recovery request without disclosing account existence."""
    check_auth_rate(db, request, str(data.email))
    user = db.scalar(select(m.User).where(m.User.email == str(data.email).lower(), m.User.active.is_(True)))
    if user:
        token = jwt.encode(
            {
                "sub": user.id,
                "purpose": "password_recovery",
                "exp": int(time.time()) + 900,
                "nonce": secrets.token_urlsafe(16),
                "iss": TOKEN_ISSUER,
                "aud": TOKEN_AUDIENCE,
            },
            settings().jwt_secret,
            algorithm="HS256",
        )
        row = db.scalar(
            select(m.SystemSetting).where(
                m.SystemSetting.user_id == user.id, m.SystemSetting.key == "password_recovery"
            )
        )
        if not row:
            row = m.SystemSetting(user_id=user.id, key="password_recovery")
            db.add(row)
        row.value = {"digest": recovery_digest(token), "expires_at": m.utcnow().timestamp() + 900}
        notify(
            db,
            user.id,
            "Reset your Candidora password",
            "Use the password recovery link before it expires.",
            "/reset-password?token=" + token,
            "account",
        )
        audit(db, user.id, "auth.password.recovery.requested", user.id)
    db.commit()
    return {"ok": True, "message": "If that account exists, a recovery message will be sent."}


@router.get("/email-verification")
def email_verification_status(user=Depends(current_user), db=Depends(get_db)):
    row = db.scalar(
        select(m.SystemSetting).where(m.SystemSetting.user_id == user.id, m.SystemSetting.key == "email_verification")
    )
    return {"verified": bool(row and row.value.get("verified"))}


@router.post("/email-verification/request")
def request_email_verification(user=Depends(current_user), db=Depends(get_db)):
    from backend.notification_email import deliver
    from backend.services import quota

    config = settings()
    if not config.smtp_host or not config.smtp_from:
        raise HTTPException(503, "Secure mailbox verification is not configured; no verification token was issued")
    quota(db, user.id, "email-verification", 5, hourly=True)
    expires_at = int(time.time()) + 900
    token = jwt.encode(
        {
            "sub": user.id,
            "purpose": "email_verification",
            "exp": expires_at,
            "nonce": secrets.token_urlsafe(24),
            "iss": TOKEN_ISSUER,
            "aud": TOKEN_AUDIENCE,
        },
        config.jwt_secret,
        algorithm="HS256",
    )
    row = db.scalar(
        select(m.SystemSetting).where(m.SystemSetting.user_id == user.id, m.SystemSetting.key == "email_verification")
    )
    if not row:
        row = m.SystemSetting(user_id=user.id, key="email_verification")
        db.add(row)
    row.value = {"verified": False, "digest": recovery_digest(token), "expires_at": expires_at}
    audit(db, user.id, "auth.email_verification.requested", user.id)
    # Persist before SMTP so an accepted message always has a usable token.
    # Neither API responses nor in-app notifications receive the secret link.
    db.commit()
    link = config.frontend_origin.rstrip("/") + "/verify-email?token=" + token
    try:
        deliver(user.email, "Verify your Candidora email", "Verify your email within 15 minutes:\n\n" + link)
    except (OSError, smtplib.SMTPException):
        audit(db, user.id, "auth.email_verification.delivery_failed", user.id)
        db.commit()
        raise HTTPException(502, "The verification email could not be sent. Please try again later.") from None
    return {"ok": True, "channel": "email"}


@router.post("/email-verification/confirm")
def confirm_email_verification(data: s.EmailVerification, db=Depends(get_db)):
    try:
        payload = jwt.decode(
            data.token,
            settings().jwt_secret,
            algorithms=["HS256"],
            issuer=TOKEN_ISSUER,
            audience=TOKEN_AUDIENCE,
            options={"require": ["sub", "purpose", "exp", "iss", "aud", "nonce"]},
        )
        if payload.get("purpose") != "email_verification":
            raise ValueError
    except (jwt.PyJWTError, ValueError, TypeError):
        raise HTTPException(400, "Verification link is invalid or expired") from None
    user = db.get(m.User, payload.get("sub"))
    row = (
        db.scalar(
            select(m.SystemSetting).where(
                m.SystemSetting.user_id == payload.get("sub"), m.SystemSetting.key == "email_verification"
            )
        )
        if user
        else None
    )
    if (
        not user
        or not user.active
        or not row
        or row.value.get("digest") != recovery_digest(data.token)
        or float(row.value.get("expires_at", 0)) < time.time()
    ):
        raise HTTPException(400, "Verification link is invalid or expired")
    row.value = {"verified": True, "verified_at": time.time()}
    audit(db, user.id, "auth.email_verification.completed", user.id)
    db.commit()
    return {"verified": True}


@router.post("/password/recovery/reset")
def reset_password(data: s.PasswordRecoveryReset, response: Response, db=Depends(get_db)):
    try:
        payload = jwt.decode(
            data.token,
            settings().jwt_secret,
            algorithms=["HS256"],
            issuer=TOKEN_ISSUER,
            audience=TOKEN_AUDIENCE,
            options={"require": ["sub", "purpose", "exp", "iss", "aud", "nonce"]},
        )
        user_id = payload.get("sub")
        if payload.get("purpose") != "password_recovery":
            raise ValueError
    except (jwt.PyJWTError, ValueError, TypeError):
        raise HTTPException(400, "Recovery link is invalid or expired") from None
    user = db.get(m.User, user_id)
    row = (
        db.scalar(
            select(m.SystemSetting).where(
                m.SystemSetting.user_id == user_id, m.SystemSetting.key == "password_recovery"
            )
        )
        if user
        else None
    )
    if (
        not user
        or not user.active
        or not row
        or row.value.get("digest") != recovery_digest(data.token)
        or float(row.value.get("expires_at", 0)) < time.time()
    ):
        raise HTTPException(400, "Recovery link is invalid or expired")
    user.password_hash = password_hasher.hash(data.new_password)
    row.value = {"used_at": time.time()}
    db.execute(update(m.Session).where(m.Session.user_id == user.id).values(revoked=True))
    audit(db, user.id, "auth.password.recovery.completed", user.id)
    db.commit()
    response.delete_cookie("jobagent_session", path="/api")
    return {"ok": True}


@router.post("/mfa/verify")
@limiter.limit("10/minute")
def verify_mfa(data: s.MfaCode, request: Request, response: Response, db=Depends(get_db)):
    check_auth_rate(db, request)
    try:
        payload = jwt.decode(
            data.challenge or "",
            settings().jwt_secret,
            algorithms=["HS256"],
            issuer=TOKEN_ISSUER,
            audience=TOKEN_AUDIENCE,
            options={"require": ["sub", "purpose", "exp", "iss", "aud"]},
        )
        if payload.get("purpose") != "mfa":
            raise ValueError
    except (jwt.PyJWTError, ValueError, TypeError):
        raise HTTPException(401, "MFA challenge expired") from None
    user = db.get(m.User, payload.get("sub"))
    setting = (
        db.scalar(select(m.SystemSetting).where(m.SystemSetting.user_id == user.id, m.SystemSetting.key == "mfa"))
        if user
        else None
    )
    if not user or not user.active or not setting or not valid_mfa_code(setting, data.code, consume=True):
        raise HTTPException(401, "MFA code is incorrect")
    session = make_session(db, user, response)
    audit(db, user.id, "auth.mfa.login", session.id)
    db.commit()
    return {"user": public(user), "csrf": session.csrf}


@router.post("/mfa/setup")
def setup_mfa(user=Depends(current_user), db=Depends(get_db)):
    secret = mfa.new_secret()
    recovery_codes = mfa.backup_codes()
    row = db.scalar(select(m.SystemSetting).where(m.SystemSetting.user_id == user.id, m.SystemSetting.key == "mfa"))
    if not row:
        row = m.SystemSetting(user_id=user.id, key="mfa")
        db.add(row)
    row.value = {
        "enabled": False,
        "secret": encrypt(secret.encode()),
        "backup_hashes": [mfa.backup_hash(code) for code in recovery_codes],
    }
    db.commit()
    return {
        "secret": secret,
        "backup_codes": recovery_codes,
        "otpauth": f"otpauth://totp/Candidora:{user.email}?secret={secret}&issuer=Candidora",
    }


@router.get("/mfa")
def mfa_status(user=Depends(current_user), db=Depends(get_db)):
    row = db.scalar(select(m.SystemSetting).where(m.SystemSetting.user_id == user.id, m.SystemSetting.key == "mfa"))
    return {"enabled": bool(row and row.value.get("enabled"))}


@router.post("/mfa/enable")
def enable_mfa(data: s.MfaCode, user=Depends(current_user), db=Depends(get_db)):
    row = db.scalar(select(m.SystemSetting).where(m.SystemSetting.user_id == user.id, m.SystemSetting.key == "mfa"))
    if not row or not valid_mfa_code(row, data.code):
        raise HTTPException(422, "Enter the current code from your authenticator")
    row.value = {**row.value, "enabled": True}
    audit(db, user.id, "auth.mfa.enabled", user.id)
    db.commit()
    return {"enabled": True}


@router.delete("/mfa")
def disable_mfa(data: s.MfaCode, user=Depends(current_user), db=Depends(get_db)):
    row = db.scalar(select(m.SystemSetting).where(m.SystemSetting.user_id == user.id, m.SystemSetting.key == "mfa"))
    if not row or not valid_mfa_code(row, data.code, consume=True):
        raise HTTPException(403, "Enter the current code to disable MFA")
    row.value = {"enabled": False}
    audit(db, user.id, "auth.mfa.disabled", user.id)
    db.commit()
    return {"enabled": False}


@router.get("/me")
def me(request: Request, user=Depends(current_user)):
    return {"user": public(user), "csrf": request.state.session.csrf}


@router.post("/websocket-ticket")
def websocket_ticket(request: Request, user=Depends(current_user), db=Depends(get_db)):
    """Issue a short-lived browser-readable ticket without exposing the session cookie."""
    expires_in_seconds = 60
    nonce = secrets.token_urlsafe(16)
    ticket = jwt.encode(
        {
            "sub": user.id,
            "sid": request.state.session.id,
            "purpose": "websocket_connect",
            "exp": int(time.time()) + expires_in_seconds,
            "nonce": nonce,
            "iss": TOKEN_ISSUER,
            "aud": "job-agent-websocket",
        },
        settings().jwt_secret,
        algorithm="HS256",
    )
    outstanding = db.scalars(
        select(m.SystemSetting).where(
            m.SystemSetting.user_id == user.id,
            m.SystemSetting.key.like("ws_ticket_%"),
        )
    ).all()
    for existing in outstanding:
        if float(existing.value.get("expires_at", 0)) <= time.time():
            db.delete(existing)
    db.add(
        m.SystemSetting(
            user_id=user.id,
            key="ws_ticket_" + hashlib.sha256(nonce.encode()).hexdigest(),
            value={"session_id": request.state.session.id, "expires_at": time.time() + expires_in_seconds},
        )
    )
    db.commit()
    return {"ticket": ticket, "expires_in_seconds": expires_in_seconds}


@router.post("/logout")
def logout(request: Request, response: Response, user=Depends(current_user), db=Depends(get_db)):
    request.state.session.revoked = True
    audit(db, user.id, "auth.logout", request.state.session.id)
    db.commit()
    response.delete_cookie("jobagent_session", path="/api")
    return {"ok": True}


@router.post("/password")
def change_password(data: s.PasswordChange, request: Request, user=Depends(current_user), db=Depends(get_db)):
    if not password_hasher.verify(data.current_password, user.password_hash):
        raise HTTPException(403, "Current password is incorrect")
    if data.current_password == data.new_password:
        raise HTTPException(422, "New password must be different")
    user.password_hash = password_hasher.hash(data.new_password)
    db.execute(
        update(m.Session)
        .where(m.Session.user_id == user.id, m.Session.id != request.state.session.id)
        .values(revoked=True)
    )
    audit(db, user.id, "auth.password.changed", user.id)
    db.commit()
    return {"ok": True, "sessions_revoked": True}


@router.post("/deactivate")
def deactivate_account(data: s.AccountDeactivate, response: Response, user=Depends(current_user), db=Depends(get_db)):
    if not password_hasher.verify(data.password, user.password_hash):
        raise HTTPException(403, "Password is incorrect")
    user.active = False
    db.execute(update(m.Session).where(m.Session.user_id == user.id).values(revoked=True))
    audit(db, user.id, "auth.account.deactivated", user.id)
    db.commit()
    response.delete_cookie("jobagent_session", path="/api")
    return {"ok": True, "deactivated": True}


@router.get("/sessions")
def sessions(user=Depends(current_user), db=Depends(get_db)):
    return [
        public(row)
        for row in db.scalars(
            select(m.Session).where(
                m.Session.user_id == user.id, m.Session.expires_at > m.utcnow(), m.Session.revoked.is_(False)
            )
        ).all()
    ]


@router.get("/login-history")
def login_history(user=Depends(current_user), db=Depends(get_db)):
    """Return recent successful sign-ins without exposing session tokens."""
    rows = db.scalars(
        select(m.Audit)
        .where(m.Audit.user_id == user.id, m.Audit.action == "auth.login")
        .order_by(m.Audit.created_at.desc())
        .limit(20)
    ).all()
    return [
        {
            "id": row.id,
            "created_at": row.created_at,
            "session_id": row.target_id,
            "ip": row.detail.get("ip", "unknown"),
            "user_agent": row.detail.get("user_agent", ""),
        }
        for row in rows
    ]


@router.delete("/sessions/{session_id}")
def revoke(session_id: str, user=Depends(current_user), db=Depends(get_db)):
    from backend.security import owned

    row = owned(db, m.Session, session_id, user.id)
    row.revoked = True
    db.commit()
    return {"ok": True}
