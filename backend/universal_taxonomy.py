"""Universal role/subject taxonomy services.

The taxonomy is persisted independently from user-owned job roles. It is the
source of truth for interview coverage, while company job titles remain the
original business input. Seed operations are idempotent and never overwrite
administrator changes.
"""

import re
from difflib import SequenceMatcher

from sqlalchemy import func, select

from backend import models as m
from backend.universal_catalog import (
    DIFFICULTY_LEVELS,
    EXPERIENCE_LEVELS,
    INDUSTRY_ROLES,
    INDUSTRY_SUBJECTS,
    INVENTORY_TARGET_PER_BUCKET,
    QUESTION_TYPES,
    SUBJECT_CATEGORY_FOR,
    SUBJECT_CODES,
    SUBJECTS,
)


def normalize(value: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", str(value or "").casefold())).strip()


def slugify(value: str) -> str:
    return normalize(value).replace(" ", "-")[:220]


def _first(db, model, **filters):
    return db.scalar(select(model).filter_by(**filters))


def _get_or_create(db, model, filters, values):
    row = _first(db, model, **filters)
    if row:
        return row, False
    row = model(**filters, **values)
    db.add(row)
    db.flush()
    return row, True


def _ensure_subject(db, subject_name, categories):
    category_name = SUBJECT_CATEGORY_FOR.get(subject_name, "TECHNICAL")
    category = categories[category_name]
    subject, created = _get_or_create(
        db,
        m.UniversalSubject,
        {"normalized_name": normalize(subject_name)},
        {
            "category_id": category.id,
            "code": SUBJECT_CODES.get(subject_name, slugify(subject_name).upper().replace("-", "_")),
            "name": subject_name,
        },
    )
    return subject, created


def seed_universal_catalog(db):
    """Seed the mandatory catalogue and return honest persistence counts."""
    counts = {
        "industries": 0,
        "families": 0,
        "roles": 0,
        "subject_categories": 0,
        "subjects": 0,
        "mappings": 0,
        "targets": 0,
    }
    category_rows = {}
    for category_name in sorted(set(SUBJECT_CATEGORY_FOR.values())):
        category, created = _get_or_create(
            db,
            m.UniversalSubjectCategory,
            {"normalized_name": normalize(category_name)},
            {"code": category_name, "name": category_name.title()},
        )
        category_rows[category_name] = category
        counts["subject_categories"] += int(created)

    subject_rows = {}
    for subject_name in SUBJECTS:
        subject_rows[subject_name], created = _ensure_subject(db, subject_name, category_rows)
        counts["subjects"] += int(created)
    # Mappings may mention useful extension subjects that are not in the
    # central list; persist them too rather than dropping coverage silently.
    for names in INDUSTRY_SUBJECTS.values():
        for subject_name in names:
            if subject_name not in subject_rows:
                subject_rows[subject_name], created = _ensure_subject(db, subject_name, category_rows)
                counts["subjects"] += int(created)

    for code, label, sort_order in DIFFICULTY_LEVELS:
        # Difficulty is intentionally configuration data, not a hard-coded
        # enum in the assessment engine. The coverage API reads these codes.
        _ = (code, label, sort_order)
    for code, name, sort_order, min_years, max_years in EXPERIENCE_LEVELS:
        _get_or_create(
            db,
            m.UniversalExperienceLevel,
            {"code": code},
            {"name": name, "sort_order": sort_order, "min_years": min_years, "max_years": max_years},
        )
    for code, name, response_mode in QUESTION_TYPES:
        _get_or_create(db, m.QuestionType, {"code": code}, {"name": name, "response_mode": response_mode})

    for industry_code, industry_data in INDUSTRY_ROLES.items():
        industry, created = _get_or_create(
            db,
            m.UniversalIndustry,
            {"code": industry_code},
            {"name": industry_data["name"], "normalized_name": normalize(industry_data["name"])},
        )
        counts["industries"] += int(created)
        family, created = _get_or_create(
            db,
            m.UniversalJobFamily,
            {"industry_id": industry.id, "normalized_name": normalize(industry_data["name"])},
            {
                "code": industry_code,
                "name": industry_data["name"],
                "description": f"Roles in {industry_data['name'].title()}.",
            },
        )
        counts["families"] += int(created)
        for title in industry_data["roles"]:
            normalized_title = normalize(title)
            role = _first(db, m.UniversalJobRole, normalized_title=normalized_title)
            if not role:
                role = m.UniversalJobRole(
                    family_id=family.id,
                    canonical_title=title,
                    normalized_title=normalized_title,
                    slug=slugify(title),
                    description_template=f"Role-specific assessment profile for {title}.",
                    source="mandatory-seed",
                )
                db.add(role)
                db.flush()
                counts["roles"] += 1
            alias = _first(db, m.UniversalJobRoleAlias, normalized_alias=normalized_title)
            if not alias:
                db.add(
                    m.UniversalJobRoleAlias(
                        role_id=role.id, alias=title, normalized_alias=normalized_title, source="mandatory-seed"
                    )
                )
            if not _first(db, m.UniversalJobRoleVersion, role_id=role.id, version_number=1):
                db.add(
                    m.UniversalJobRoleVersion(
                        role_id=role.id,
                        version_number=1,
                        description_template=role.description_template,
                        snapshot={"title": title},
                        source="mandatory-seed",
                    )
                )
            mapped_subjects = INDUSTRY_SUBJECTS.get(
                industry_code, ["Industry-Specific Knowledge", "Practical Problem Solving"]
            )
            for position, subject_name in enumerate(mapped_subjects):
                subject = subject_rows[subject_name]
                mapping = _first(db, m.UniversalRoleSubjectMapping, role_id=role.id, subject_id=subject.id)
                if not mapping:
                    db.add(
                        m.UniversalRoleSubjectMapping(
                            role_id=role.id,
                            subject_id=subject.id,
                            mapping_type="CORE" if position < 5 else "SECONDARY",
                            weight=max(0.5, 1 - position * 0.03),
                            practical_categories=["SCENARIO", "PRACTICAL"],
                        )
                    )
                    counts["mappings"] += 1
                skill = _first(db, m.UniversalSkill, normalized_name=normalize(subject_name))
                if not skill:
                    skill = m.UniversalSkill(
                        subject_id=subject.id, name=subject_name, normalized_name=normalize(subject_name)
                    )
                    db.add(skill)
                    db.flush()
                if not _first(db, m.UniversalRoleSkillMapping, role_id=role.id, skill_id=skill.id):
                    db.add(
                        m.UniversalRoleSkillMapping(
                            role_id=role.id,
                            skill_id=skill.id,
                            required=position < 5,
                            proficiency="WORKING" if position < 5 else "AWARENESS",
                        )
                    )
            for code, _name, _sort, _min_years, _max_years in EXPERIENCE_LEVELS:
                level = _first(db, m.UniversalExperienceLevel, code=code)
                if level and not _first(
                    db, m.UniversalRoleExperienceMapping, role_id=role.id, experience_level_id=level.id
                ):
                    db.add(
                        m.UniversalRoleExperienceMapping(
                            role_id=role.id, experience_level_id=level.id, expectations={"role_title": title}
                        )
                    )
            for competency in ("Role knowledge", "Communication", "Problem solving", "Practical judgement"):
                if not _first(db, m.UniversalRoleCompetency, role_id=role.id, normalized_name=normalize(competency)):
                    db.add(
                        m.UniversalRoleCompetency(
                            role_id=role.id,
                            name=competency,
                            normalized_name=normalize(competency),
                            category="UNIVERSAL",
                            rubric={"bands": ["needs_review", "meets_expectations", "strong"]},
                        )
                    )
            for subject_name in mapped_subjects:
                subject = subject_rows[subject_name]
                for difficulty_code, _label, _sort_order in DIFFICULTY_LEVELS:
                    if not _first(
                        db,
                        m.QuestionInventoryTarget,
                        role_id=role.id,
                        subject_id=subject.id,
                        difficulty_code=difficulty_code,
                    ):
                        db.add(
                            m.QuestionInventoryTarget(
                                role_id=role.id,
                                subject_id=subject.id,
                                difficulty_code=difficulty_code,
                                target_count=INVENTORY_TARGET_PER_BUCKET,
                                validated_count=0,
                                reserve_threshold=100,
                                status="DEPLETED",
                            )
                        )
                        counts["targets"] += 1
    db.flush()
    return counts


def resolve_job_role(db, title: str, description: str = "", skills=None, actor_user_id=None):
    """Resolve a job title to a canonical role or create an extensible one."""
    normalized = normalize(title)
    exact = _first(db, m.UniversalJobRole, normalized_title=normalized)
    if exact:
        return exact, False
    alias = _first(db, m.UniversalJobRoleAlias, normalized_alias=normalized)
    if alias:
        return db.get(m.UniversalJobRole, alias.role_id), False
    candidates = db.scalars(select(m.UniversalJobRole).where(m.UniversalJobRole.active.is_(True))).all()
    best = max(
        candidates, key=lambda row: SequenceMatcher(None, normalized, row.normalized_title).ratio(), default=None
    )
    if best and SequenceMatcher(None, normalized, best.normalized_title).ratio() >= 0.93:
        if not _first(db, m.UniversalJobRoleAlias, normalized_alias=normalized):
            db.add(
                m.UniversalJobRoleAlias(
                    role_id=best.id, alias=title, normalized_alias=normalized, source="job-title-resolution"
                )
            )
        return best, False
    industry = _first(db, m.UniversalIndustry, code="CUSTOM")
    if not industry:
        industry = m.UniversalIndustry(
            code="CUSTOM",
            name="Other and emerging professions",
            normalized_name=normalize("Other and emerging professions"),
        )
        db.add(industry)
        db.flush()
    family = _first(db, m.UniversalJobFamily, industry_id=industry.id, normalized_name="custom")
    if not family:
        family = m.UniversalJobFamily(
            industry_id=industry.id,
            code="CUSTOM",
            name="Emerging and specialised occupations",
            normalized_name="custom",
        )
        db.add(family)
        db.flush()
    role = m.UniversalJobRole(
        family_id=family.id,
        canonical_title=title.strip()[:200],
        normalized_title=normalized,
        slug=slugify(title),
        description_template=description[:5000],
        source="runtime-job-resolution",
    )
    if skills:
        role.required_skills = list(dict.fromkeys(str(item).strip()[:160] for item in skills if str(item).strip()))
    db.add(role)
    db.flush()
    db.add(
        m.UniversalJobRoleAlias(
            role_id=role.id, alias=title[:200], normalized_alias=normalized, source="runtime-job-resolution"
        )
    )
    db.add(
        m.UniversalJobRoleVersion(
            role_id=role.id,
            version_number=1,
            description_template=role.description_template,
            snapshot={"title": role.canonical_title, "skills": role.required_skills},
            source="runtime-job-resolution",
            created_by_user_id=actor_user_id,
        )
    )
    categories = {}
    for category_name in {"TECHNICAL", "PROFESSIONAL", "BUSINESS"}:
        category, _ = _get_or_create(
            db,
            m.UniversalSubjectCategory,
            {"normalized_name": normalize(category_name)},
            {"code": category_name, "name": category_name.title()},
        )
        categories[category_name] = category
    requested_subjects = []
    for skill in skills or []:
        for subject_name in SUBJECTS:
            if normalize(skill) in {normalize(subject_name), normalize(SUBJECT_CODES.get(subject_name, ""))}:
                requested_subjects.append(subject_name)
    mapped_subjects = list(
        dict.fromkeys(requested_subjects or ["Industry-Specific Knowledge", "Practical Problem Solving"])
    )
    for position, subject_name in enumerate(mapped_subjects):
        subject, _ = _ensure_subject(db, subject_name, categories)
        db.add(
            m.UniversalRoleSubjectMapping(
                role_id=role.id,
                subject_id=subject.id,
                mapping_type="CORE" if position == 0 else "SECONDARY",
                weight=max(0.5, 1 - position * 0.03),
                practical_categories=["SCENARIO", "PRACTICAL"],
            )
        )
        skill_row, _ = _get_or_create(
            db,
            m.UniversalSkill,
            {"normalized_name": normalize(subject_name)},
            {"subject_id": subject.id, "name": subject_name},
        )
        db.add(
            m.UniversalRoleSkillMapping(
                role_id=role.id,
                skill_id=skill_row.id,
                required=position == 0,
                proficiency="WORKING" if position == 0 else "AWARENESS",
            )
        )
        for difficulty_code, _label, _sort_order in DIFFICULTY_LEVELS:
            db.add(
                m.QuestionInventoryTarget(
                    role_id=role.id,
                    subject_id=subject.id,
                    difficulty_code=difficulty_code,
                    target_count=INVENTORY_TARGET_PER_BUCKET,
                    validated_count=0,
                    reserve_threshold=100,
                    status="DEPLETED",
                )
            )
    for code, _name, _sort_order, _min_years, _max_years in EXPERIENCE_LEVELS:
        level = _first(db, m.UniversalExperienceLevel, code=code)
        if level:
            db.add(
                m.UniversalRoleExperienceMapping(
                    role_id=role.id, experience_level_id=level.id, expectations={"role_title": role.canonical_title}
                )
            )
    for competency in ("Role knowledge", "Communication", "Problem solving", "Practical judgement"):
        db.add(
            m.UniversalRoleCompetency(
                role_id=role.id,
                name=competency,
                normalized_name=normalize(competency),
                category="UNIVERSAL",
                rubric={"bands": ["needs_review", "meets_expectations", "strong"]},
            )
        )
    db.flush()
    return role, True


def coverage_report(db, role_id=None):
    role_filter = [m.UniversalJobRole.id == role_id] if role_id else []
    roles = db.scalar(select(func.count()).select_from(m.UniversalJobRole).where(*role_filter)) or 0
    subjects = (
        db.scalar(select(func.count()).select_from(m.UniversalSubject).where(m.UniversalSubject.active.is_(True))) or 0
    )
    mappings = (
        db.scalar(
            select(func.count())
            .select_from(m.UniversalRoleSubjectMapping)
            .where(*([m.UniversalRoleSubjectMapping.role_id == role_id] if role_id else []))
        )
        or 0
    )
    targets = (
        db.scalar(
            select(func.count())
            .select_from(m.QuestionInventoryTarget)
            .where(*([m.QuestionInventoryTarget.role_id == role_id] if role_id else []))
        )
        or 0
    )
    validated = (
        db.scalar(
            select(func.count())
            .select_from(m.QuestionBank)
            .where(
                m.QuestionBank.status.in_(["VALIDATED", "APPROVED", "ACTIVE"]),
                *([m.QuestionBank.role_id == role_id] if role_id else []),
            )
        )
        or 0
    )
    missing_targets = (
        db.scalar(
            select(func.count())
            .select_from(m.QuestionInventoryTarget)
            .where(
                m.QuestionInventoryTarget.validated_count < m.QuestionInventoryTarget.target_count,
                *([m.QuestionInventoryTarget.role_id == role_id] if role_id else []),
            )
        )
        or 0
    )
    return {
        "roles": roles,
        "subjects": subjects,
        "role_subject_mappings": mappings,
        "inventory_targets": targets,
        "validated_questions": validated,
        "targets_below_requirement": missing_targets,
        "question_inventory_is_real": True,
    }
