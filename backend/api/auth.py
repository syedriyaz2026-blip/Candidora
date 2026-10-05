from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from backend import models as m
from backend import schemas as s
from backend.config import settings
from backend.db import get_db
from backend.security import DUMMY_HASH, audit, check_auth_rate, current_user, make_session, password_hasher, public

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post("/register", status_code=201)
def register(data: s.Register, request: Request, response: Response, db=Depends(get_db)):
    if not settings().allow_registration:
        raise HTTPException(403, "Registration is disabled")
    check_auth_rate(db, request)
    user = m.User(
        email=str(data.email).lower(),
        name=data.name,
        account_type=data.account_type,
        agency_status="PENDING" if data.account_type == "agency" else "NOT_APPLICABLE",
        password_hash=password_hasher.hash(data.password),
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Unable to create account with this email") from None
    if user.account_type == "agency":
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
        db.add(m.AgencyMember(agency_id=agency.id, user_id=user.id, role="OWNER", active=True))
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
def login(data: s.Login, request: Request, response: Response, db=Depends(get_db)):
    check_auth_rate(db, request)
    user = db.scalar(select(m.User).where(m.User.email == str(data.email).lower()))
    valid = password_hasher.verify(data.password, user.password_hash if user else DUMMY_HASH)
    if not user or not valid or not user.active:
        raise HTTPException(401, "Email or password is incorrect")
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


@router.get("/me")
def me(request: Request, user=Depends(current_user)):
    return {"user": public(user), "csrf": request.state.session.csrf}


@router.post("/logout")
def logout(request: Request, response: Response, user=Depends(current_user), db=Depends(get_db)):
    request.state.session.revoked = True
    audit(db, user.id, "auth.logout", request.state.session.id)
    db.commit()
    response.delete_cookie("jobagent_session", path="/api")
    return {"ok": True}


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
