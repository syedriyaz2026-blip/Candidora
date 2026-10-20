from types import SimpleNamespace

from sqlalchemy import select

from backend import models as m
from backend.matching import ENGINE_VERSION, estimate
from backend.resume_parser import PARSER_VERSION, parse_resume
from backend.schemas import DEFAULT_WEIGHTS


def job(**overrides):
    values = {
        "title": "Senior Python Engineer",
        "description": "Build APIs and data services for our platform.",
        "skills": ["Python", "FastAPI"],
        "location": "Bangalore",
        "details": {"experience_min": 3, "work_mode": "Hybrid"},
        "requirements": {
            "mandatory_skills": ["Python", "FastAPI"],
            "preferred_skills": ["Docker"],
            "education": "",
            "experience_min": 3,
        },
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_matching_explains_strong_weak_and_missing_information():
    strong = estimate(
        job(),
        {"skills": ["Python", "FastAPI"], "experience": 5},
        {"tools": ["Docker"], "years_experience": 5},
        {},
        DEFAULT_WEIGHTS,
    )
    weak = estimate(job(), {"skills": ["JavaScript"]}, {}, {}, DEFAULT_WEIGHTS)
    assert strong["score"] > weak["score"]
    assert strong["mandatory_missing"] == []
    assert "Docker" in strong["preferred_matched"]
    assert "FastAPI" in weak["mandatory_missing"]
    assert weak["uncertain"]
    assert weak["semantic"]["available"] is False


def test_matching_does_not_use_misleading_substrings_as_skills():
    result = estimate(
        job(),
        {"skills": ["Pythonista"]},
        {"text": "Pythonista; no API framework experience"},
        {},
        DEFAULT_WEIGHTS,
    )
    assert result["mandatory_missing"] == ["Python", "FastAPI"]


def test_resume_parser_preserves_structured_sections_without_inventing_facts():
    parsed = parse_resume(
        b"Riya Shah\nriya@example.com\n\nEmployment History\nBackend Engineer - Example Labs\n\nEducation\nB.Tech Computer Science\n\nCertifications\nAWS Certified\n\nProjects\nHiring analytics API\n\nAchievements\nReduced latency by 30%\n\nTechnical Skills\nPython FastAPI Docker",
        ".txt",
    )
    assert parsed["parser"] == PARSER_VERSION
    assert parsed["employment_history"] == ["Backend Engineer - Example Labs"]
    assert parsed["education"] == ["B.Tech Computer Science"]
    assert parsed["certifications"] == ["AWS Certified"]
    assert parsed["projects"] == ["Hiring analytics API"]
    assert parsed["achievements"] == ["Reduced latency by 30%"]
    assert "Python" in parsed["tools"]
    assert parsed["years_experience"] is None


def test_malformed_resume_is_recorded_as_failed_attempt(client, db, user):
    response = client.post("/api/resumes", files={"file": ("broken.pdf", b"not-a-pdf")})
    assert response.status_code == 422
    attempt = db.scalar(select(m.ResumeParseAttempt).where(m.ResumeParseAttempt.user_id == user["id"]))
    assert attempt.status == "FAILED"
    assert "valid PDF" in attempt.error


def test_resume_upload_creates_version_and_reparse_creates_new_version(client, db, user):
    uploaded = client.post(
        "/api/resumes",
        files={"file": ("resume.txt", b"Riya Shah\nBackend Engineer\nPython FastAPI\n3 years of experience")},
    )
    assert uploaded.status_code == 201, uploaded.text
    resume_id = uploaded.json()["id"]
    first_count = len(db.scalars(select(m.ResumeVersion)).all())
    reparsed = client.post(f"/api/resumes/{resume_id}/reparse")
    assert reparsed.status_code == 200, reparsed.text
    versions = db.scalars(select(m.ResumeVersion).where(m.ResumeVersion.resume_id == resume_id)).all()
    assert len(versions) == first_count + 1
    assert all(version.status == "COMPLETED" for version in versions)


def test_persisted_match_records_input_versions(client, db, user, role, job_payload):
    client.put(
        "/api/profile",
        json={"full_name": "Riya Shah", "email": "riya@example.com", "skills": ["Python", "FastAPI"], "experience": 4},
    )
    resume = client.post(
        "/api/resumes", files={"file": ("resume.txt", b"Riya Shah\nPython FastAPI\n4 years of experience")}
    ).json()
    role_payload = {
        "name": role["name"],
        "enabled": role["enabled"],
        "resume_id": resume["id"],
        "config": role["config"],
    }
    updated = client.put(f"/api/roles/{role['id']}", json=role_payload)
    assert updated.status_code == 200
    imported = client.post("/api/jobs/import", json=job_payload)
    assert imported.status_code == 201
    match = db.scalar(select(m.Match).where(m.Match.role_id == role["id"]))
    assert match is not None
    assert match.engine_version == ENGINE_VERSION
    assert match.resume_version_id is not None
    assert match.input_hash
