from backend.resume_parser import contains, extract_skills

ENGINE_VERSION = "rules-v2"

_PROFICIENCY_RANK = {"beginner": 1, "intermediate": 2, "advanced": 3, "expert": 4}


def _candidate_skill_evidence(value):
    if isinstance(value, dict):
        name = str(value.get("name") or value.get("skill") or "").strip()
        level = str(value.get("proficiency") or value.get("level") or "").casefold()
        return name, _PROFICIENCY_RANK.get(level, 2)
    return str(value).strip(), 2


def analyze_job_description(job):
    """Normalize job requirements without inferring facts that are not in the posting."""
    text = f"{job.title}\n{job.description}"
    details = getattr(job, "details", None) or {}
    explicit_mandatory = list(getattr(job, "mandatory_skills", None) or [])
    mandatory = explicit_mandatory or list(job.skills or []) or extract_skills(text)
    preferred = list(getattr(job, "preferred_skills", None) or [])
    required_text = getattr(job, "required_qualifications", "") or ""
    education = getattr(job, "education", "") or details.get("education", "")
    certifications = list(getattr(job, "certifications", None) or [])
    if not certifications:
        certifications = [
            item for item in extract_skills(required_text, ["AWS", "Azure", "GCP", "PMP", "CPA", "CFA"]) if item
        ]
    return {
        "title": job.title,
        "mandatory_skills": sorted(set(mandatory), key=str.casefold),
        "preferred_skills": sorted(set(preferred), key=str.casefold),
        "required_qualifications": required_text,
        "responsibilities": getattr(job, "responsibilities", "") or "",
        "education": education,
        "certifications": certifications,
        "mandatory_skill_proficiency": details.get("mandatory_skill_proficiency", {}),
        "preferred_skill_proficiency": details.get("preferred_skill_proficiency", {}),
        "experience_min": details.get("experience_min"),
        "experience_max": details.get("experience_max"),
        "work_mode": details.get("work_mode"),
        "employment_type": details.get("employment_type"),
        "uncertain": ["experience", "education"] if details.get("experience_min") is None and not education else [],
        "parser": ENGINE_VERSION,
    }


def estimate(job, profile, resume, config, weights):
    """Unknown criteria do not earn points; weights are renormalized across known criteria."""
    text = f"{job.title}\n{job.description}"
    candidate_values = profile.get("skills", []) + resume.get("skills", []) + resume.get("tools", [])
    candidate = {}
    for value in candidate_values:
        name, level = _candidate_skill_evidence(value)
        if name:
            candidate[name.casefold()] = max(level, candidate.get(name.casefold(), 0))
    details = job.details or {}
    requirements = getattr(job, "requirements", None) or analyze_job_description(job)
    required = list(
        dict.fromkeys(
            requirements.get("mandatory_skills")
            or job.skills
            or extract_skills(text, config.get("required_skills", []))
        )
    )
    preferred = list(dict.fromkeys(requirements.get("preferred_skills", [])))
    mandatory_levels = requirements.get("mandatory_skill_proficiency", {}) or details.get(
        "mandatory_skill_proficiency", {}
    )
    preferred_levels = requirements.get("preferred_skill_proficiency", {}) or details.get(
        "preferred_skill_proficiency", {}
    )
    matched = [s for s in required if s.casefold() in candidate]
    missing = [s for s in required if s.casefold() not in candidate]
    preferred_matched = [s for s in preferred if s.casefold() in candidate]
    concerns, components = [], dict.fromkeys(weights)
    if required:
        skill_points = 0.0
        for skill in required:
            actual = candidate.get(skill.casefold())
            if actual is None:
                continue
            requested = _PROFICIENCY_RANK.get(str(mandatory_levels.get(skill, "")).casefold(), 2)
            skill_points += min(1.0, actual / requested)
        components["skills"] = round(100 * skill_points / len(required), 1)
    years = resume.get("years_experience")
    years = profile.get("experience") if years is None else years
    minimum = details.get("experience_min")
    if minimum is None:
        minimum = requirements.get("experience_min")
    if minimum is not None and years is not None:
        components["experience"] = 100 if minimum == 0 else min(100, 100 * years / minimum)
        if years < minimum:
            concerns.append(f"Job asks for {minimum:g} years; profile/resume lists {years:g}.")
    locations = config.get("locations") or profile.get("preferred_locations", [])
    if job.location and locations:
        components["location"] = 100 if any(loc.casefold() in job.location.casefold() for loc in locations) else 0
    desired_salary = config.get("salary_min") or profile.get("expected_salary")
    upper_salary = details.get("salary_max")
    if upper_salary is not None and desired_salary and details.get("currency") == config.get("currency", "INR"):
        components["salary"] = min(100, upper_salary / desired_salary * 100)
    mode = config.get("work_mode", "Any")
    if mode != "Any" and details.get("work_mode") in {"Remote", "Hybrid", "Onsite"}:
        components["work_mode"] = 100 if mode == details["work_mode"] else 0
    required_education = requirements.get("education") or details.get("education")
    if required_education and (profile.get("education") or resume.get("education")):
        education = " ".join([str(profile.get("education", "")), " ".join(resume.get("education", []))])
        components["education"] = 100 if contains(education, required_education) else 0
    keywords = config.get("keywords", [])
    if keywords:
        components["keywords"] = 100 * sum(contains(text, k) for k in keywords) / len(keywords)
    known_weight = sum(weights[k] for k, v in components.items() if v is not None)
    score = sum(weights[k] * v for k, v in components.items() if v is not None) / known_weight if known_weight else 0
    unknown = [k for k, v in components.items() if v is None and weights[k] > 0]
    if unknown:
        concerns.append("Insufficient data for: " + ", ".join(unknown))
    excluded = [term for term in config.get("excluded_keywords", []) if contains(text, term)]
    if excluded:
        concerns.append("Excluded terms: " + ", ".join(excluded))
    evidence = []
    if matched:
        evidence.append("Matched mandatory skills: " + ", ".join(matched))
    if preferred_matched:
        evidence.append("Matched preferred skills: " + ", ".join(preferred_matched))
    proficiency_requirements = {**mandatory_levels, **preferred_levels}
    if proficiency_requirements:
        evidence.append("Proficiency requirements recorded for: " + ", ".join(sorted(proficiency_requirements)))
    if years is not None and minimum is not None:
        evidence.append(f"Experience evidence: {years:g} years reported against {minimum:g} requested")
    return {
        "score": round(score, 1),
        "matched_skills": matched,
        "missing_skills": missing,
        "mandatory_missing": missing,
        "preferred_matched": preferred_matched,
        "evidence": evidence,
        "uncertain": unknown,
        "components": components,
        "weights": weights,
        "known_weight": known_weight,
        "concerns": concerns,
        "excluded": bool(excluded),
        "label": "System-generated matching estimate",
        "method": "Weighted, explainable requirements engine; not a hiring prediction or an LLM assessment.",
        "semantic": {"available": False, "reason": "No semantic model provider is configured."},
    }
