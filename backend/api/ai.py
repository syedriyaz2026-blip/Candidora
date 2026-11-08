from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select

from backend import models as m
from backend import schemas as s
from backend.ai_services import (
    analyze_job_match,
    analyze_resume_ats,
    generate_career_advice,
    generate_interview_prep,
)
from backend.db import get_db
from backend.security import company_user, owned, workspace_user

router = APIRouter(prefix="/api/ai", tags=["AI Services"])


@router.post("/resume/analyze")
def analyze_resume(
    resume_id: str,
    user=Depends(workspace_user),
    db=Depends(get_db),
):
    resume = owned(db, m.Resume, resume_id, user.id)
    if resume.archived or resume.deleted_at:
        raise HTTPException(404, "Resume not found")

    analysis = analyze_resume_ats(resume.parsed)
    return {
        "ats_score": analysis.ats_score,
        "missing_skills": analysis.missing_skills,
        "strengths": analysis.strengths,
        "weaknesses": analysis.weaknesses,
        "improvement_suggestions": analysis.improvement_suggestions,
        "keyword_density": analysis.keyword_density,
        "readability_score": analysis.readability_score,
        "section_completeness": analysis.section_completeness,
    }


@router.post("/jobs/{job_id}/match")
def analyze_job_match_endpoint(
    job_id: str,
    role_id: str,
    user=Depends(company_user),
    db=Depends(get_db),
):
    job = db.get(m.Job, job_id)
    if not job:
        raise HTTPException(404, "Job not found")

    role = owned(db, m.Role, role_id, user.id)
    if not role.enabled:
        raise HTTPException(409, "Enable this role first")

    resume = db.get(m.Resume, role.resume_id) if role.resume_id else None
    if not resume or resume.archived:
        raise HTTPException(422, "Select an active resume for this role")

    profile_row = db.scalar(select(m.Profile).where(m.Profile.user_id == user.id))
    profile = profile_row.data if profile_row else {}

    weights_row = db.scalar(select(m.MatchingConfig).where(m.MatchingConfig.user_id == user.id))
    weights = weights_row.weights if weights_row else s.DEFAULT_WEIGHTS

    match_analysis = analyze_job_match(job, profile, resume.parsed, role.config, weights)
    return {
        "match_percentage": match_analysis.match_percentage,
        "missing_skills": match_analysis.missing_skills,
        "experience_gap": match_analysis.experience_gap,
        "education_gap": match_analysis.education_gap,
        "salary_fit": match_analysis.salary_fit,
        "location_fit": match_analysis.location_fit,
        "matched_skills": match_analysis.matched_skills,
        "preferred_matched": match_analysis.preferred_matched,
        "recommendations": match_analysis.recommendations,
    }


@router.post("/interview/prepare")
def prepare_interview(
    job_id: str,
    role_id: str,
    user=Depends(company_user),
    db=Depends(get_db),
):
    job = db.get(m.Job, job_id)
    if not job:
        raise HTTPException(404, "Job not found")

    role = owned(db, m.Role, role_id, user.id)
    resume = db.get(m.Resume, role.resume_id) if role.resume_id else None
    if not resume or resume.archived:
        raise HTTPException(422, "Select an active resume for this role")

    profile_row = db.scalar(select(m.Profile).where(m.Profile.user_id == user.id))
    profile = profile_row.data if profile_row else {}

    prep = generate_interview_prep(job, resume.parsed, profile)
    return prep


@router.post("/career/advice")
def get_career_advice(
    data: s.CareerAdviceInput,
    user=Depends(company_user),
    db=Depends(get_db),
):
    profile_row = db.scalar(select(m.Profile).where(m.Profile.user_id == user.id))
    profile = profile_row.data if profile_row else {}

    resume = None
    if data.resume_id:
        resume_row = owned(db, m.Resume, data.resume_id, user.id)
        resume = resume_row.parsed
    else:
        default_resume = db.scalar(
            select(m.Resume).where(
                m.Resume.user_id == user.id, m.Resume.is_default.is_(True), m.Resume.deleted_at.is_(None)
            )
        )
        if default_resume:
            resume = default_resume.parsed

    if not resume:
        raise HTTPException(422, "No resume available for analysis")

    advice = generate_career_advice(profile, resume, data.target_roles)
    return advice


@router.get("/resume/compare")
def compare_resumes(
    resume_ids: str,
    user=Depends(workspace_user),
    db=Depends(get_db),
):
    ids = [rid.strip() for rid in resume_ids.split(",") if rid.strip()]
    if len(ids) < 2 or len(ids) > 3:
        raise HTTPException(422, "Provide 2-3 resume IDs to compare")

    resumes = []
    for rid in ids:
        resume = owned(db, m.Resume, rid, user.id)
        resumes.append(
            {
                "id": resume.id,
                "name": resume.name,
                "parsed": resume.parsed,
                "created_at": resume.created_at,
            }
        )

    comparison = {
        "resumes": [
            {
                "id": r["id"],
                "name": r["name"],
                "skills": r["parsed"].get("skills", []),
                "years_experience": r["parsed"].get("years_experience"),
                "education": r["parsed"].get("education", []),
                "certifications": r["parsed"].get("certifications", []),
                "projects_count": len(r["parsed"].get("projects", [])),
                "achievements_count": len(r["parsed"].get("achievements", [])),
            }
            for r in resumes
        ],
        "skills_added": [],
        "skills_removed": [],
        "experience_changes": [],
        "ats_improvement": [],
    }

    if len(resumes) >= 2:
        sorted_resumes = sorted(resumes, key=lambda r: r["created_at"])
        for i in range(1, len(sorted_resumes)):
            prev_skills = set(s.casefold() for s in sorted_resumes[i - 1]["parsed"].get("skills", []))
            curr_skills = set(s.casefold() for s in sorted_resumes[i]["parsed"].get("skills", []))
            added = curr_skills - prev_skills
            removed = prev_skills - curr_skills
            comparison["skills_added"].append({"version": sorted_resumes[i]["name"], "skills": list(added)})
            comparison["skills_removed"].append({"version": sorted_resumes[i]["name"], "skills": list(removed)})

            prev_exp = sorted_resumes[i - 1]["parsed"].get("years_experience")
            curr_exp = sorted_resumes[i]["parsed"].get("years_experience")
            if prev_exp and curr_exp:
                comparison["experience_changes"].append(
                    {
                        "from_version": sorted_resumes[i - 1]["name"],
                        "to_version": sorted_resumes[i]["name"],
                        "change": curr_exp - prev_exp,
                    }
                )

            prev_analysis = analyze_resume_ats(sorted_resumes[i - 1]["parsed"])
            curr_analysis = analyze_resume_ats(sorted_resumes[i]["parsed"])
            comparison["ats_improvement"].append(
                {
                    "from_version": sorted_resumes[i - 1]["name"],
                    "to_version": sorted_resumes[i]["name"],
                    "ats_score_change": round(curr_analysis.ats_score - prev_analysis.ats_score, 1),
                }
            )

    return comparison
