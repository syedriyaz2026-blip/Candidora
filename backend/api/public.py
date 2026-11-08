from re import I, search

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select

from backend import models as m
from backend.db import get_db
from backend.seo import public_job_predicate, public_job_projection

router = APIRouter(prefix="/api/public", tags=["Public SEO content"])


def _job_id_from_ref(job_ref: str) -> str:
    match = search(r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})$", job_ref, flags=I)
    return match.group(1) if match else job_ref


def _public_statement(now):
    return select(m.Job).where(*public_job_predicate(now))


@router.get("/jobs")
def public_jobs(
    q: str = "",
    work_mode: str = "",
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=24, ge=1, le=60),
    db=Depends(get_db),
):
    now = m.utcnow()
    statement = _public_statement(now)
    if q.strip():
        text = "%" + q.strip().replace("%", "\\%").replace("_", "\\_") + "%"
        statement = statement.where(
            m.Job.title.ilike(text, escape="\\")
            | m.Job.company.ilike(text, escape="\\")
            | m.Job.location.ilike(text, escape="\\")
        )
    if work_mode:
        statement = statement.where(m.Job.details["work_mode"].as_string() == work_mode)
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    rows = db.scalars(
        statement.order_by(m.Job.published_at.desc(), m.Job.posted_at.desc(), m.Job.created_at.desc(), m.Job.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return {
        "items": [public_job_projection(job) for job in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/jobs/{job_ref}")
def public_job(job_ref: str, db=Depends(get_db)):
    now = m.utcnow()
    job_id = _job_id_from_ref(job_ref)
    job = db.scalar(_public_statement(now).where(m.Job.id == job_id))
    if not job:
        raise HTTPException(404, "Public job not found")
    terms = [term for term in job.title.split() if len(term) > 3][:3]
    similar_statement = _public_statement(now).where(m.Job.id != job.id)
    if terms:
        similar_statement = similar_statement.where(
            m.Job.title.ilike("%" + terms[0].replace("%", "\\%") + "%", escape="\\")
        )
    similar = db.scalars(
        similar_statement.order_by(m.Job.published_at.desc(), m.Job.created_at.desc()).limit(6)
    ).all()
    return public_job_projection(job, similar_jobs=similar)
