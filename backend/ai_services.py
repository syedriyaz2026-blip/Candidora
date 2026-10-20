"""AI-powered resume analysis and job matching enhancements."""

import re
from dataclasses import dataclass
from typing import Optional

from backend.resume_parser import SKILLS


@dataclass
class ResumeAnalysis:
    ats_score: float
    missing_skills: list[str]
    strengths: list[str]
    weaknesses: list[str]
    improvement_suggestions: list[str]
    keyword_density: dict[str, int]
    readability_score: float
    section_completeness: dict[str, bool]


@dataclass
class JobMatchAnalysis:
    match_percentage: float
    missing_skills: list[str]
    experience_gap: Optional[str]
    education_gap: Optional[str]
    salary_fit: Optional[str]
    location_fit: Optional[str]
    matched_skills: list[str]
    preferred_matched: list[str]
    recommendations: list[str]


COMMON_RESUME_KEYWORDS = {
    "action_verbs": [
        "achieved",
        "improved",
        "trained",
        "mentored",
        "led",
        "managed",
        "developed",
        "created",
        "designed",
        "implemented",
        "optimized",
        "automated",
        "reduced",
        "increased",
        "delivered",
        "launched",
        "built",
        "architected",
        "scaled",
    ],
    "quantifiable": [
        "percent",
        "percentage",
        "%",
        "dollar",
        "$",
        "revenue",
        "cost",
        "budget",
        "team",
        "members",
        "users",
        "customers",
        "clients",
        "projects",
        "x",
    ],
    "technical_depth": [
        "architecture",
        "design",
        "implementation",
        "deployment",
        "monitoring",
        "testing",
        "debugging",
        "refactoring",
        "migration",
        "integration",
        "api",
        "microservices",
        "database",
        "pipeline",
        "infrastructure",
    ],
}

EDUCATION_LEVELS = {
    "phd": 5,
    "doctorate": 5,
    "doctor": 5,
    "master": 4,
    "msc": 4,
    "ma": 4,
    "mba": 4,
    "mtech": 4,
    "m.e.": 4,
    "bachelor": 3,
    "bsc": 3,
    "ba": 3,
    "btech": 3,
    "b.e.": 3,
    "be": 3,
    "associate": 2,
    "diploma": 2,
    "high school": 1,
    "secondary": 1,
}


def analyze_resume_ats(resume_data: dict) -> ResumeAnalysis:
    """Analyze resume for ATS compatibility and provide improvement suggestions."""
    text = resume_data.get("text", "")
    skills = resume_data.get("skills", [])
    experience_sections = resume_data.get("experience", []) + resume_data.get("employment_history", [])
    education = resume_data.get("education", [])
    certifications = resume_data.get("certifications", [])
    projects = resume_data.get("projects", [])
    achievements = resume_data.get("achievements", [])

    all_text = text.casefold()

    missing_skills = []
    for skill in SKILLS:
        if skill.casefold() not in all_text and skill not in skills:
            missing_skills.append(skill)

    keyword_density = {}
    for skill in skills:
        count = len(re.findall(r"(?<!\w)" + re.escape(skill.casefold()) + r"(?!\w)", all_text))
        if count > 0:
            keyword_density[skill] = count

    action_verb_count = sum(1 for verb in COMMON_RESUME_KEYWORDS["action_verbs"] if verb in all_text)
    quantifiable_count = sum(1 for kw in COMMON_RESUME_KEYWORDS["quantifiable"] if kw in all_text)
    technical_depth_count = sum(1 for kw in COMMON_RESUME_KEYWORDS["technical_depth"] if kw in all_text)

    section_completeness = {
        "summary": bool(resume_data.get("summary")),
        "skills": len(skills) > 0,
        "experience": len(experience_sections) > 0,
        "education": len(education) > 0,
        "certifications": len(certifications) > 0,
        "projects": len(projects) > 0,
        "achievements": len(achievements) > 0,
        "contact": bool(resume_data.get("email") and resume_data.get("phone")),
    }

    completed_sections = sum(1 for v in section_completeness.values() if v)
    section_score = (completed_sections / len(section_completeness)) * 30

    skill_coverage = min(len(skills) / 15 * 25, 25)
    action_verb_score = min(action_verb_count / 8 * 15, 15)
    quantifiable_score = min(quantifiable_count / 5 * 15, 15)
    tech_depth_score = min(technical_depth_count / 5 * 15, 15)

    ats_score = round(section_score + skill_coverage + action_verb_score + quantifiable_score + tech_depth_score, 1)

    strengths = []
    weaknesses = []
    suggestions = []

    if section_completeness["summary"]:
        strengths.append("Professional summary present")
    else:
        weaknesses.append("Missing professional summary")
        suggestions.append("Add a 2-3 sentence professional summary highlighting your value proposition")

    if section_completeness["skills"] and len(skills) >= 10:
        strengths.append(f"Strong skills section ({len(skills)} skills)")
    elif section_completeness["skills"]:
        weaknesses.append("Limited skills listed")
        suggestions.append(f"Add more relevant technical skills (currently {len(skills)})")
    else:
        weaknesses.append("No skills section found")
        suggestions.append("Add a dedicated skills section with relevant technologies")

    if section_completeness["experience"]:
        strengths.append("Work experience section present")
        if action_verb_count >= 5:
            strengths.append("Good use of action verbs")
        else:
            suggestions.append("Use more action verbs (achieved, led, developed, optimized) in experience bullets")
    else:
        weaknesses.append("Missing work experience section")
        suggestions.append("Add detailed work experience with dates and responsibilities")

    if section_completeness["education"]:
        strengths.append("Education section present")
    else:
        weaknesses.append("Missing education section")
        suggestions.append("Add your education background including degrees and institutions")

    if section_completeness["certifications"]:
        strengths.append(f"Certifications listed ({len(certifications)})")
    else:
        suggestions.append("Consider adding relevant certifications to strengthen your profile")

    if section_completeness["projects"]:
        strengths.append("Projects section demonstrates practical experience")
    else:
        suggestions.append("Add a projects section to showcase hands-on work")

    if section_completeness["achievements"]:
        strengths.append("Achievements highlighted")
    else:
        suggestions.append("Quantify achievements with metrics (e.g., 'Reduced latency by 40%')")

    if quantifiable_count >= 3:
        strengths.append("Good use of quantifiable metrics")
    else:
        weaknesses.append("Insufficient quantifiable achievements")
        suggestions.append("Add numbers, percentages, and dollar amounts to demonstrate impact")

    if len(skills) < 5:
        suggestions.append(
            f"Expand skills section - consider adding: {', '.join([s for s in SKILLS if s not in skills][:5])}"
        )

    if not resume_data.get("years_experience"):
        suggestions.append("Add total years of experience for better matching")

    word_count = len(text.split())
    if word_count < 200:
        weaknesses.append(f"Resume is brief ({word_count} words)")
        suggestions.append("Expand resume content - aim for 400-800 words for experienced professionals")
    elif word_count > 1200:
        weaknesses.append("Resume may be too long")
        suggestions.append("Consider condensing to 2 pages maximum")

    readability_score = min(100, max(0, 100 - (word_count / 20)))

    return ResumeAnalysis(
        ats_score=ats_score,
        missing_skills=missing_skills[:20],
        strengths=strengths,
        weaknesses=weaknesses,
        improvement_suggestions=suggestions,
        keyword_density=keyword_density,
        readability_score=readability_score,
        section_completeness=section_completeness,
    )


def analyze_job_match(job, profile: dict, resume: dict, config: dict, weights: dict) -> JobMatchAnalysis:
    """Enhanced job match analysis with gap identification."""
    from backend.matching import analyze_job_description, estimate

    base_estimate = estimate(job, profile, resume, config, weights)
    requirements = analyze_job_description(job)
    details = job.details or {}

    matched_skills = base_estimate.get("matched_skills", [])
    missing_skills = base_estimate.get("missing_skills", [])
    preferred_matched = base_estimate.get("preferred_matched", [])

    candidate_years = resume.get("years_experience") or profile.get("experience")
    required_years = details.get("experience_min") or requirements.get("experience_min")

    experience_gap = None
    if required_years is not None:
        if candidate_years is None:
            experience_gap = f"Required: {required_years} years; Your experience: Not specified"
        elif candidate_years < required_years:
            experience_gap = f"Gap: {required_years - candidate_years:.1f} years short (Required: {required_years}, You have: {candidate_years})"
        else:
            experience_gap = f"Meets requirement: {candidate_years} years vs {required_years} required"

    required_education = requirements.get("education") or details.get("education")
    candidate_education = " ".join([str(profile.get("education", "")), " ".join(resume.get("education", []))])

    education_gap = None
    if required_education:
        req_level = 0
        cand_level = 0
        req_lower = required_education.casefold()
        cand_lower = candidate_education.casefold()
        for level, score in EDUCATION_LEVELS.items():
            if level in req_lower:
                req_level = max(req_level, score)
            if level in cand_lower:
                cand_level = max(cand_level, score)
        if req_level > 0 and cand_level == 0:
            education_gap = f"Required: {required_education}; Not found in your profile"
        elif cand_level < req_level:
            education_gap = f"Gap: Required {required_education} (level {req_level}), you have level {cand_level}"
        else:
            education_gap = f"Meets requirement: {required_education}"

    salary_fit = None
    desired_salary = config.get("salary_min") or profile.get("expected_salary")
    job_max_salary = details.get("salary_max")
    currency = details.get("currency", config.get("currency", "INR"))
    if job_max_salary and desired_salary and currency == config.get("currency", "INR"):
        ratio = job_max_salary / desired_salary
        if ratio >= 1.0:
            salary_fit = f"Excellent fit: Job max ₹{job_max_salary:,.0f} ≥ Your expectation ₹{desired_salary:,.0f}"
        elif ratio >= 0.8:
            salary_fit = f"Good fit: Job max ₹{job_max_salary:,.0f} close to your ₹{desired_salary:,.0f}"
        else:
            salary_fit = f"Below expectation: Job max ₹{job_max_salary:,.0f} vs your ₹{desired_salary:,.0f}"

    location_fit = None
    desired_locations = config.get("locations") or profile.get("preferred_locations", [])
    if job.location and desired_locations:
        matched = any(loc.casefold() in job.location.casefold() for loc in desired_locations)
        if matched:
            location_fit = f"Match: {job.location} in your preferred locations"
        else:
            location_fit = f"Mismatch: Job in {job.location}, you prefer {', '.join(desired_locations)}"
    elif job.location:
        location_fit = f"Job location: {job.location} (no preference set)"

    recommendations = []
    if missing_skills:
        recommendations.append(f"Learn missing mandatory skills: {', '.join(missing_skills[:5])}")
    if experience_gap and "short" in (experience_gap or ""):
        recommendations.append(
            "Highlight transferable experience and relevant projects to compensate for experience gap"
        )
    if education_gap and "Gap" in (education_gap or ""):
        recommendations.append("Emphasize certifications, bootcamps, or equivalent practical experience")
    if salary_fit and "Below" in salary_fit:
        recommendations.append(
            "Salary expectation may exceed this role's range - consider negotiating or searching higher-paying roles"
        )
    if location_fit and "Mismatch" in location_fit:
        recommendations.append("Consider if you're willing to relocate or if remote work is possible")

    return JobMatchAnalysis(
        match_percentage=base_estimate.get("score", 0),
        missing_skills=missing_skills,
        experience_gap=experience_gap,
        education_gap=education_gap,
        salary_fit=salary_fit,
        location_fit=location_fit,
        matched_skills=matched_skills,
        preferred_matched=preferred_matched,
        recommendations=recommendations,
    )


def generate_interview_prep(job, resume: dict, profile: dict) -> dict:
    """Generate interview preparation materials based on job requirements and candidate profile."""
    from backend.matching import analyze_job_description

    requirements = analyze_job_description(job)
    mandatory = requirements.get("mandatory_skills", [])
    candidate_skills = set(s.casefold() for s in resume.get("skills", []) + profile.get("skills", []))

    strong_areas = [s for s in mandatory if s.casefold() in candidate_skills]
    weak_areas = [s for s in mandatory if s.casefold() not in candidate_skills]

    technical_questions = []
    for skill in mandatory[:8]:
        if skill.casefold() in candidate_skills:
            technical_questions.append(
                {
                    "skill": skill,
                    "question": f"Describe a challenging project where you used {skill}. What was your approach and outcome?",
                    "expected_points": [
                        f"Specific {skill} project example",
                        "Technical challenges faced",
                        "Solution approach and reasoning",
                        "Measurable results or learnings",
                    ],
                    "difficulty": "moderate",
                }
            )
        else:
            technical_questions.append(
                {
                    "skill": skill,
                    "question": f"How would you approach learning {skill} for this role? What similar technologies have you used?",
                    "expected_points": [
                        "Learning strategy and resources",
                        "Transferable skills from similar technologies",
                        "Willingness to upskill",
                        "Relevant adjacent experience",
                    ],
                    "difficulty": "easy",
                }
            )

    hr_questions = [
        {
            "category": "Behavioral",
            "question": "Tell me about a time you had to learn a new technology quickly. How did you approach it?",
            "expected_points": [
                "Learning methodology",
                "Time management",
                "Application of new knowledge",
                "Outcome",
            ],
        },
        {
            "category": "Situational",
            "question": "If you join and find the tech stack differs from what you expected, how would you handle it?",
            "expected_points": [
                "Adaptability",
                "Communication with team",
                "Proactive learning",
                "Managing expectations",
            ],
        },
        {
            "category": "Motivation",
            "question": f"Why are you interested in this {job.title} role at {job.company}?",
            "expected_points": [
                "Company research",
                "Role alignment with career goals",
                "Specific interest in domain/tech",
                "Long-term vision",
            ],
        },
    ]

    scenario_questions = []
    if "AWS" in mandatory or "cloud" in str(requirements).lower():
        scenario_questions.append(
            {
                "scenario": "Cloud Architecture",
                "question": "Design a scalable, cost-effective architecture for a web application with variable traffic. How would you handle sudden traffic spikes?",
                "expected_points": [
                    "Auto-scaling groups",
                    "Load balancing",
                    "CDN for static assets",
                    "Database read replicas",
                    "Caching strategy",
                    "Cost optimization",
                ],
            }
        )

    return {
        "technical_questions": technical_questions,
        "hr_questions": hr_questions,
        "scenario_questions": scenario_questions,
        "strong_areas": strong_areas,
        "weak_areas": weak_areas,
        "preparation_tips": [
            f"Deep dive into: {', '.join(weak_areas[:3])}" if weak_areas else "Review all mandatory skills",
            "Prepare STAR method stories for behavioral questions",
            f"Research {job.company} - products, culture, recent news",
            "Prepare questions about team structure, tech stack, growth opportunities",
            "Review your resume - be ready to discuss every project and skill listed",
        ],
    }


def generate_career_advice(profile: dict, resume: dict, target_roles: list[str]) -> dict:
    """Generate AI career advice based on profile and target roles."""
    current_skills = set(s.casefold() for s in resume.get("skills", []) + profile.get("skills", []))

    role_skill_map = {
        "backend engineer": [
            "Python",
            "SQL",
            "Docker",
            "Kubernetes",
            "AWS",
            "REST",
            "PostgreSQL",
            "Redis",
            "CI/CD",
            "Testing",
        ],
        "frontend engineer": [
            "React",
            "TypeScript",
            "JavaScript",
            "HTML",
            "CSS",
            "Node.js",
            "Git",
            "Testing",
            "CI/CD",
            "REST",
        ],
        "full stack engineer": [
            "Python",
            "React",
            "SQL",
            "Docker",
            "AWS",
            "TypeScript",
            "JavaScript",
            "Git",
            "CI/CD",
            "REST",
        ],
        "devops engineer": [
            "Docker",
            "Kubernetes",
            "AWS",
            "Terraform",
            "CI/CD",
            "Linux",
            "Python",
            "Monitoring",
            "Git",
            "Bash",
        ],
        "data engineer": [
            "Python",
            "SQL",
            "Spark",
            "Airflow",
            "AWS",
            "Kafka",
            "PostgreSQL",
            "Docker",
            "ETL",
            "Data Modeling",
        ],
        "ml engineer": [
            "Python",
            "TensorFlow",
            "PyTorch",
            "Machine Learning",
            "NLP",
            "SQL",
            "Docker",
            "AWS",
            "MLOps",
            "Pandas",
        ],
    }

    all_target_skills = set()
    for role in target_roles:
        role_lower = role.casefold()
        for key, skills in role_skill_map.items():
            if key in role_lower or role_lower in key:
                all_target_skills.update(s.casefold() for s in skills)

    missing = [s for s in all_target_skills if s not in current_skills]
    have = [s for s in all_target_skills if s in current_skills]

    priority_skills = sorted(
        missing,
        key=lambda s: sum(1 for skills in role_skill_map.values() if s in [x.casefold() for x in skills]),
        reverse=True,
    )[:10]

    learning_path = []
    for skill in priority_skills[:5]:
        learning_path.append(
            {
                "skill": skill,
                "priority": "high" if priority_skills.index(skill) < 3 else "medium",
                "resources": [
                    f"Official {skill} documentation",
                    f"{skill} tutorial on freeCodeCamp/YouTube",
                    f"Build a small project using {skill}",
                ],
                "estimated_weeks": 4 if priority_skills.index(skill) < 3 else 6,
            }
        )

    return {
        "current_skills": list(have)[:20],
        "missing_skills_for_target": list(missing)[:20],
        "priority_learning": priority_skills,
        "learning_path": learning_path,
        "career_advice": [
            f"You have {len(have)} of {len(all_target_skills)} skills for your target roles",
            f"Focus on: {', '.join(priority_skills[:3])}"
            if priority_skills
            else "Your skills align well with target roles",
            "Build portfolio projects demonstrating missing skills",
            "Contribute to open source to gain practical experience",
            "Network with professionals in target roles",
            "Consider relevant certifications for credibility",
        ],
    }
