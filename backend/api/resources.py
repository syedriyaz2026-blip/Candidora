import hashlib
import time
from datetime import timezone
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from sqlalchemy import select, update

from backend import models as m
from backend import schemas as s
from backend import storage, storage_manifest
from backend.candidate_lifecycle import profile_completeness, record_candidate_status
from backend.config import settings
from backend.db import get_db
from backend.resume_parser import PARSER_VERSION, parse_resume
from backend.security import audit, owned, public, workspace_user
from backend.services import enqueue_run, rematch_candidate
from backend.upload_security import scan_upload

router = APIRouter(prefix="/api", tags=["Workspace configuration"])
TOKEN_ISSUER = "job-agent"
TOKEN_AUDIENCE = "job-agent-download"


def signed_resume_token(row):
    import jwt

    return jwt.encode(
        {
            "purpose": "resume_download",
            "sub": row.user_id,
            "resume": row.id,
            "exp": int(time.time()) + 600,
            "iss": TOKEN_ISSUER,
            "aud": TOKEN_AUDIENCE,
            "jti": uuid4().hex,
        },
        settings().jwt_secret,
        algorithm="HS256",
    )


def utc_naive(value):
    """Persist user-entered instants consistently in the UTC-naive DB format."""
    if value is None:
        return None
    if value.tzinfo is None:
        raise HTTPException(422, "Follow-up time must include a timezone")
    return value.astimezone(timezone.utc).replace(tzinfo=None)


@router.get("/profile")
def get_profile(user=Depends(workspace_user), db=Depends(get_db)):
    return db.scalar(select(m.Profile).where(m.Profile.user_id == user.id)).data


@router.put("/profile")
def save_profile(data: s.ProfileInput, user=Depends(workspace_user), db=Depends(get_db)):
    row = db.scalar(select(m.Profile).where(m.Profile.user_id == user.id))
    values = data.model_dump(mode="json")
    if row.data and row.data.get("privacy"):
        values["privacy"] = row.data["privacy"]
    row.data = values
    if user.account_type == "candidate":
        completeness = profile_completeness(row.data)
        target_status = "PROFILE_READY" if completeness["score"] >= 75 else "PROFILE_INCOMPLETE"
        if (
            user.candidate_status in {"REGISTERED", "PROFILE_INCOMPLETE", "PROFILE_READY"}
            and user.candidate_status != target_status
        ):
            record_candidate_status(db, user, target_status, note="Candidate profile updated.")
    audit(db, user.id, "profile.updated", row.id)
    rematch_candidate(db, user.id)
    db.commit()
    return row.data


@router.get("/resumes")
def resumes(user=Depends(workspace_user), db=Depends(get_db)):
    return [
        public(row)
        for row in db.scalars(
            select(m.Resume)
            .where(m.Resume.user_id == user.id, m.Resume.deleted_at.is_(None))
            .order_by(m.Resume.created_at.desc())
        ).all()
    ]


@router.post("/resumes", status_code=201)
def upload_resume(file: UploadFile = File(...), user=Depends(workspace_user), db=Depends(get_db)):
    filename = Path((file.filename or "resume.txt").replace("\\", "/")).name[:255]
    attempt = m.ResumeParseAttempt(user_id=user.id, filename=filename, status="RUNNING", parser_version=PARSER_VERSION)
    db.add(attempt)
    db.flush()
    content = file.file.read(settings().max_upload_mb * 1024 * 1024 + 1)
    if len(content) > settings().max_upload_mb * 1024 * 1024:
        attempt.status, attempt.error = "FAILED", "File exceeds the configured upload limit"
        db.commit()
        raise HTTPException(413, "Resume is larger than the configured upload limit")
    scan_error = scan_upload(content, filename)
    if scan_error:
        attempt.status, attempt.error = "QUARANTINED", scan_error
        db.commit()
        raise HTTPException(422, "This upload was rejected by the security scanner")
    try:
        parsed = parse_resume(content, Path(filename).suffix.lower())
    except Exception as exc:
        attempt.status, attempt.error = "FAILED", str(exc)[:500]
        db.commit()
        raise HTTPException(
            422, "Unable to parse this file. Use a readable, unencrypted PDF, DOCX or UTF-8 TXT."
        ) from None
    key = uuid4().hex
    storage.put(key, content)
    try:
        first = db.scalar(select(m.Resume.id).where(m.Resume.user_id == user.id, m.Resume.deleted_at.is_(None))) is None
        row = m.Resume(
            user_id=user.id,
            name=Path(filename).stem,
            filename=filename,
            storage_key=key,
            parsed=parsed,
            is_default=first,
        )
        db.add(row)
        db.flush()
        storage_manifest.register(
            db,
            key,
            content,
            user_id=user.id,
            organization_id=user.organization_id,
            owner_type="USER",
            owner_id=user.id,
            source_type="RESUME",
            source_id=row.id,
            document_category="resume",
            retention_category="resumes",
        )
        attempt.status = "COMPLETED"
        db.add(
            m.ResumeVersion(
                user_id=user.id,
                resume_id=row.id,
                sha256=hashlib.sha256(content).hexdigest(),
                parser_version=PARSER_VERSION,
                parsed=parsed,
            )
        )
        audit(db, user.id, "resume.uploaded", row.id)
        rematch_candidate(db, user.id)
        db.commit()
    except Exception:
        storage.remove(key)
        raise
    return public(row)


@router.patch("/resumes/{resume_id}")
def update_resume(resume_id: str, data: s.ResumeUpdate, user=Depends(workspace_user), db=Depends(get_db)):
    row = owned(db, m.Resume, resume_id, user.id)
    if data.is_default:
        db.execute(update(m.Resume).where(m.Resume.user_id == user.id).values(is_default=False))
    for field, value in data.model_dump(exclude_unset=True).items():
        if field == "parsed":
            if value is None:
                continue
            row.parsed = {**row.parsed, **value}
        elif value is not None:
            setattr(row, field, value)
    if row.archived:
        row.is_default = False
    audit(db, user.id, "resume.updated", row.id)
    rematch_candidate(db, user.id)
    db.commit()
    return public(row)


@router.post("/resumes/{resume_id}/reparse")
def reparse_resume(resume_id: str, user=Depends(workspace_user), db=Depends(get_db)):
    row = owned(db, m.Resume, resume_id, user.id)
    if not storage.exists(row.storage_key):
        raise HTTPException(404, "Resume file is missing; upload it again")
    content = storage.get(row.storage_key)
    attempt = m.ResumeParseAttempt(
        user_id=user.id, filename=row.filename, status="RUNNING", parser_version=PARSER_VERSION
    )
    db.add(attempt)
    db.flush()
    try:
        parsed = parse_resume(content, Path(row.filename).suffix.lower())
    except Exception as exc:
        error = str(exc)[:500]
        attempt.status, attempt.error = "FAILED", error
        db.add(
            m.ResumeVersion(
                user_id=user.id,
                resume_id=row.id,
                sha256=hashlib.sha256(content).hexdigest(),
                parser_version=PARSER_VERSION,
                status="FAILED",
                error=error,
                parsed=row.parsed,
            )
        )
        db.commit()
        raise HTTPException(422, "Unable to reprocess this resume safely") from None
    row.parsed = parsed
    attempt.status = "COMPLETED"
    db.add(
        m.ResumeVersion(
            user_id=user.id,
            resume_id=row.id,
            sha256=hashlib.sha256(content).hexdigest(),
            parser_version=PARSER_VERSION,
            parsed=parsed,
        )
    )
    audit(db, user.id, "resume.reparsed", row.id)
    rematch_candidate(db, user.id)
    db.commit()
    return public(row)


@router.get("/resumes/{resume_id}/download")
def download_resume(resume_id: str, user=Depends(workspace_user), db=Depends(get_db)):
    row = owned(db, m.Resume, resume_id, user.id)
    if not storage.exists(row.storage_key):
        raise HTTPException(404, "Resume file is missing; upload it again")
    audit(db, user.id, "resume.downloaded", row.id, delivery="authenticated")
    db.commit()
    from urllib.parse import quote

    return Response(
        storage.get(row.storage_key),
        media_type="application/octet-stream",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(row.filename)}"},
    )


@router.post("/resumes/{resume_id}/download-link")
def resume_download_link(resume_id: str, user=Depends(workspace_user), db=Depends(get_db)):
    row = owned(db, m.Resume, resume_id, user.id)
    if not storage.exists(row.storage_key):
        raise HTTPException(404, "Resume file is missing; upload it again")
    audit(db, user.id, "resume.download_link.created", row.id)
    db.commit()
    return {"url": "/api/resumes/download/" + signed_resume_token(row), "expires_in": 600}


@router.get("/resumes/download/{token}")
def download_resume_by_token(token: str, db=Depends(get_db)):
    import jwt

    try:
        payload = jwt.decode(
            token,
            settings().jwt_secret,
            algorithms=["HS256"],
            issuer=TOKEN_ISSUER,
            audience=TOKEN_AUDIENCE,
            options={"require": ["sub", "resume", "purpose", "exp", "iss", "aud", "jti"]},
        )
        if payload.get("purpose") != "resume_download":
            raise ValueError
    except (jwt.PyJWTError, ValueError, TypeError):
        raise HTTPException(404, "Download link is invalid or expired") from None
    row = db.scalar(
        select(m.Resume).where(m.Resume.id == payload.get("resume"), m.Resume.user_id == payload.get("sub"))
    )
    if not row or row.deleted_at or not storage.exists(row.storage_key):
        raise HTTPException(404, "Resume file is unavailable")
    audit(db, row.user_id, "resume.downloaded", row.id, delivery="signed_link")
    db.commit()
    from urllib.parse import quote

    return Response(
        storage.get(row.storage_key),
        media_type="application/octet-stream",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(row.filename)}"},
    )


@router.delete("/resumes/{resume_id}")
def delete_resume(resume_id: str, user=Depends(workspace_user), db=Depends(get_db)):
    row = owned(db, m.Resume, resume_id, user.id)
    if row.deleted_at:
        return {"ok": True}
    audit(db, user.id, "resume.deleted", row.id)
    row.deleted_at = m.utcnow()
    row.archived = True
    db.commit()
    return {"ok": True}


@router.post("/resumes/{resume_id}/restore")
def restore_resume(resume_id: str, user=Depends(workspace_user), db=Depends(get_db)):
    row = owned(db, m.Resume, resume_id, user.id)
    if not row.deleted_at:
        return {"ok": True, "restored": False}
    row.deleted_at = None
    row.archived = False
    audit(db, user.id, "resume.restored", row.id)
    db.commit()
    return {"ok": True, "restored": True}


def validate_role_links(db, user_id, data):
    if data.resume_id:
        resume = owned(db, m.Resume, data.resume_id, user_id)
        if resume.archived:
            raise HTTPException(422, "Select an active resume")
    for source_id in data.config.source_ids:
        owned(db, m.Source, source_id, user_id)
    if data.config.email_template_id:
        owned(db, m.EmailTemplate, data.config.email_template_id, user_id)


@router.get("/roles")
def roles(user=Depends(workspace_user), db=Depends(get_db)):
    return [
        public(row)
        for row in db.scalars(select(m.Role).where(m.Role.user_id == user.id).order_by(m.Role.created_at)).all()
    ]


@router.get("/roles/{role_id}")
def get_role(role_id: str, user=Depends(workspace_user), db=Depends(get_db)):
    return public(owned(db, m.Role, role_id, user.id))


@router.get("/roles/{role_id}/skills-gap")
def role_skills_gap(role_id: str, user=Depends(workspace_user), db=Depends(get_db)):
    role = owned(db, m.Role, role_id, user.id)
    resume = db.get(m.Resume, role.resume_id) if role.resume_id else None
    required = role.config.get("required_skills", []) or role.config.get("keywords", [])
    resume_skills = resume.parsed.get("skills", []) if resume else []
    normalized = {str(skill).strip().casefold() for skill in resume_skills}
    matched = [skill for skill in required if str(skill).strip().casefold() in normalized]
    missing = [skill for skill in required if str(skill).strip().casefold() not in normalized]
    return {
        "role_id": role.id,
        "resume_id": resume.id if resume else None,
        "matched": matched,
        "missing": missing,
        "coverage": round(len(matched) / len(required) * 100, 1) if required else 100,
    }


@router.post("/roles", status_code=201)
def create_role(data: s.RoleInput, user=Depends(workspace_user), db=Depends(get_db)):
    validate_role_links(db, user.id, data)
    row = m.Role(user_id=user.id, **data.model_dump())
    db.add(row)
    db.flush()
    audit(db, user.id, "role.created", row.id)
    db.commit()
    return public(row)


@router.put("/roles/{role_id}")
def update_role(role_id: str, data: s.RoleInput, user=Depends(workspace_user), db=Depends(get_db)):
    row = owned(db, m.Role, role_id, user.id)
    validate_role_links(db, user.id, data)
    for key, value in data.model_dump().items():
        setattr(row, key, value)
    audit(db, user.id, "role.updated", row.id)
    db.commit()
    return public(row)


@router.post("/roles/{role_id}/duplicate", status_code=201)
def duplicate_role(role_id: str, user=Depends(workspace_user), db=Depends(get_db)):
    row = owned(db, m.Role, role_id, user.id)
    duplicate = m.Role(
        user_id=user.id,
        name=(row.name + " (copy)")[:160],
        enabled=False,
        resume_id=row.resume_id,
        config=dict(row.config),
    )
    db.add(duplicate)
    db.commit()
    return public(duplicate)


@router.post("/roles/{role_id}/run", status_code=202)
def run_role(role_id: str, user=Depends(workspace_user), db=Depends(get_db)):
    run = enqueue_run(db, user.id, role_id)
    db.commit()
    return public(run)


@router.delete("/roles/{role_id}")
def delete_role(role_id: str, user=Depends(workspace_user), db=Depends(get_db)):
    row = owned(db, m.Role, role_id, user.id)
    audit(db, user.id, "role.deleted", row.id)
    # Pending jobs belonging to deleted runs must be cancelled before cascading the role.
    run_ids = select(m.Run.id).where(m.Run.role_id == role_id)
    db.execute(update(m.Task).where(m.Task.target_id.in_(run_ids)).values(status="CANCELLED"))
    db.delete(row)
    db.commit()
    return {"ok": True}


@router.get("/sources")
def sources(user=Depends(workspace_user), db=Depends(get_db)):
    return [public(row) for row in db.scalars(select(m.Source).where(m.Source.user_id == user.id)).all()]


@router.post("/sources", status_code=201)
def create_source(data: s.SourceInput, user=Depends(workspace_user), db=Depends(get_db)):
    row = m.Source(
        user_id=user.id, status="UNTESTED" if data.adapter in {"greenhouse", "lever"} else "MANUAL", **data.model_dump()
    )
    db.add(row)
    db.flush()
    audit(db, user.id, "source.created", row.id)
    db.commit()
    return public(row)


@router.put("/sources/{source_id}")
def update_source(source_id: str, data: s.SourceInput, user=Depends(workspace_user), db=Depends(get_db)):
    row = owned(db, m.Source, source_id, user.id)
    for key, value in data.model_dump().items():
        setattr(row, key, value)
    row.status = "UNTESTED" if data.adapter in {"greenhouse", "lever"} else "MANUAL"
    audit(db, user.id, "source.updated", row.id)
    db.commit()
    return public(row)


@router.post("/sources/{source_id}/test")
def test_source(source_id: str, user=Depends(workspace_user), db=Depends(get_db)):
    from backend.adapters import SourceUnavailable, adapter_for
    from backend.services import quota

    row = owned(db, m.Source, source_id, user.id)
    quota(db, user.id, f"source:{row.id}", row.config.get("requests_per_hour", 5), hourly=True)
    db.commit()
    try:
        result = adapter_for(row).health_check()
        row.status = result["status"]
        if row.status == "CONNECTED":
            row.last_success = m.utcnow()
        row.last_error = None
    except SourceUnavailable as exc:
        row.status, row.last_error = "ERROR", str(exc)
    db.commit()
    return public(row)


@router.delete("/sources/{source_id}")
def delete_source(source_id: str, user=Depends(workspace_user), db=Depends(get_db)):
    row = owned(db, m.Source, source_id, user.id)
    for role in db.scalars(select(m.Role).where(m.Role.user_id == user.id)).all():
        role.config = {
            **role.config,
            "source_ids": [sid for sid in role.config.get("source_ids", []) if sid != source_id],
        }
    db.delete(row)
    db.commit()
    return {"ok": True}


@router.get("/matching")
def matching_config(user=Depends(workspace_user), db=Depends(get_db)):
    row = db.scalar(select(m.MatchingConfig).where(m.MatchingConfig.user_id == user.id))
    return {"weights": row.weights}


@router.put("/matching")
def save_matching(data: s.Weights, user=Depends(workspace_user), db=Depends(get_db)):
    row = db.scalar(select(m.MatchingConfig).where(m.MatchingConfig.user_id == user.id))
    row.weights = data.weights
    audit(db, user.id, "matching.updated", row.id)
    db.commit()
    return {"weights": row.weights}


def register_resource(path, model, schema):
    def list_items(user=Depends(workspace_user), db=Depends(get_db)):
        return [
            public(row)
            for row in db.scalars(
                select(model).where(model.user_id == user.id).order_by(model.created_at.desc()).limit(1000)
            ).all()
        ]

    def create_item(data, user=Depends(workspace_user), db=Depends(get_db)):
        values = data.model_dump()
        if model is m.Contact and "follow_up_at" in values:
            values["follow_up_at"] = utc_naive(values["follow_up_at"])
        if values.get("role_id"):
            owned(db, m.Role, values["role_id"], user.id)
        row = model(user_id=user.id, **values)
        db.add(row)
        db.flush()
        audit(db, user.id, path + ".created", row.id)
        db.commit()
        return public(row)

    def update_item(object_id: str, data, user=Depends(workspace_user), db=Depends(get_db)):
        row = owned(db, model, object_id, user.id)
        values = data.model_dump()
        if model is m.Contact and "follow_up_at" in values:
            values["follow_up_at"] = utc_naive(values["follow_up_at"])
        if values.get("role_id"):
            owned(db, m.Role, values["role_id"], user.id)
        for key, value in values.items():
            setattr(row, key, value)
        audit(db, user.id, path + ".updated", row.id)
        db.commit()
        return public(row)

    def delete_item(object_id: str, user=Depends(workspace_user), db=Depends(get_db)):
        row = owned(db, model, object_id, user.id)
        audit(db, user.id, path + ".deleted", row.id)
        db.delete(row)
        db.commit()
        return {"ok": True}

    create_item.__annotations__["data"] = schema
    update_item.__annotations__["data"] = schema
    router.add_api_route("/" + path, list_items, methods=["GET"], name="list_" + path)
    router.add_api_route("/" + path, create_item, methods=["POST"], status_code=201, name="create_" + path)
    router.add_api_route("/" + path + "/{object_id}", update_item, methods=["PUT"], name="update_" + path)
    router.add_api_route("/" + path + "/{object_id}", delete_item, methods=["DELETE"], name="delete_" + path)


register_resource("answer-bank", m.Answer, s.AnswerInput)
register_resource("contacts", m.Contact, s.ContactInput)
register_resource("email-templates", m.EmailTemplate, s.TemplateInput)
