"""Universal role, subject and assessment coverage APIs."""

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from backend import models as m
from backend.db import get_db
from backend.security import current_user, public, require_any_permission, super_admin_user
from backend.universal_taxonomy import coverage_report, normalize, resolve_job_role, seed_universal_catalog

router = APIRouter(prefix="/api/universal", tags=["Universal taxonomy"])
taxonomy_manager = require_any_permission(["taxonomy.manage", "assessment.manage"])


class RoleResolveInput(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    description: str = Field(default="", max_length=10000)
    skills: list[str] = Field(default_factory=list, max_length=100)


def _role_projection(db, role):
    family = db.get(m.UniversalJobFamily, role.family_id)
    industry = db.get(m.UniversalIndustry, family.industry_id) if family else None
    mappings = db.scalars(
        select(m.UniversalRoleSubjectMapping)
        .where(m.UniversalRoleSubjectMapping.role_id == role.id)
        .order_by(m.UniversalRoleSubjectMapping.created_at)
    ).all()
    subjects = []
    for mapping in mappings:
        subject = db.get(m.UniversalSubject, mapping.subject_id)
        if subject:
            subjects.append(
                {
                    "id": subject.id,
                    "code": subject.code,
                    "name": subject.name,
                    "mapping_type": mapping.mapping_type,
                    "weight": mapping.weight,
                    "practical_categories": mapping.practical_categories,
                }
            )
    levels = db.scalars(
        select(m.UniversalRoleExperienceMapping)
        .where(m.UniversalRoleExperienceMapping.role_id == role.id)
        .order_by(m.UniversalRoleExperienceMapping.created_at)
    ).all()
    inventory = db.execute(
        select(
            m.QuestionInventoryTarget.difficulty_code,
            func.sum(m.QuestionInventoryTarget.target_count),
            func.sum(m.QuestionInventoryTarget.validated_count),
        )
        .where(m.QuestionInventoryTarget.role_id == role.id)
        .group_by(m.QuestionInventoryTarget.difficulty_code)
    ).all()
    return {
        "id": role.id,
        "canonical_title": role.canonical_title,
        "normalized_title": role.normalized_title,
        "slug": role.slug,
        "description_template": role.description_template,
        "status": role.status,
        "industry": {"code": industry.code, "name": industry.name} if industry else None,
        "job_family": {"code": family.code, "name": family.name} if family else None,
        "subjects": subjects,
        "experience_levels": [
            db.get(m.UniversalExperienceLevel, item.experience_level_id).code
            for item in levels
            if db.get(m.UniversalExperienceLevel, item.experience_level_id)
        ],
        "inventory": [
            {"difficulty": difficulty, "target": int(target or 0), "validated": int(validated or 0)}
            for difficulty, target, validated in inventory
        ],
    }


@router.get("/industries")
def list_universal_industries(user=Depends(current_user), db=Depends(get_db)):
    _ = user
    return [
        public(row)
        for row in db.scalars(
            select(m.UniversalIndustry).where(m.UniversalIndustry.active.is_(True)).order_by(m.UniversalIndustry.name)
        ).all()
    ]


@router.get("/subjects")
def list_universal_subjects(user=Depends(current_user), db=Depends(get_db), category: str | None = None):
    _ = user
    query = select(m.UniversalSubject).where(m.UniversalSubject.active.is_(True)).order_by(m.UniversalSubject.name)
    if category:
        query = query.join(m.UniversalSubjectCategory).where(m.UniversalSubjectCategory.code == category.upper())
    return [public(row) for row in db.scalars(query).all()]


@router.get("/roles")
def list_universal_roles(
    user=Depends(current_user),
    db=Depends(get_db),
    q: str = Query(default="", max_length=160),
    limit: int = Query(default=100, ge=1, le=1000),
):
    _ = user
    query = (
        select(m.UniversalJobRole)
        .where(m.UniversalJobRole.active.is_(True))
        .order_by(m.UniversalJobRole.canonical_title)
        .limit(limit)
    )
    if q.strip():
        query = query.where(m.UniversalJobRole.normalized_title.like(f"%{normalize(q)}%"))
    return [_role_projection(db, row) for row in db.scalars(query).all()]


@router.get("/roles/{role_id}")
def get_universal_role(role_id: str, user=Depends(current_user), db=Depends(get_db)):
    _ = user
    row = db.get(m.UniversalJobRole, role_id)
    if not row or not row.active:
        raise HTTPException(404, "Universal role not found")
    return _role_projection(db, row)


@router.post("/resolve-role")
def resolve_universal_role(data: RoleResolveInput, user=Depends(taxonomy_manager), db=Depends(get_db)):
    role, created = resolve_job_role(db, data.title, data.description, data.skills, user.id)
    db.commit()
    return {"role": _role_projection(db, role), "created": created}


@router.get("/coverage")
def universal_coverage(user=Depends(super_admin_user), db=Depends(get_db)):
    _ = user
    report = coverage_report(db)
    report["incomplete_roles"] = [
        {"id": role.id, "title": role.canonical_title, "coverage": coverage_report(db, role.id)}
        for role in db.scalars(select(m.UniversalJobRole).where(m.UniversalJobRole.active.is_(True))).all()
        if coverage_report(db, role.id)["targets_below_requirement"] > 0
    ][:200]
    return report


@router.post("/seed", status_code=202)
def seed_universal(user=Depends(super_admin_user), db=Depends(get_db)):
    counts = seed_universal_catalog(db)
    db.commit()
    return {"status": "seeded", "counts": counts, "coverage": coverage_report(db)}
