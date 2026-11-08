from types import SimpleNamespace

from backend.seo import public_job_path, public_job_projection, slugify


def make_job(**overrides):
    values = {
        "id": "12345678-1234-1234-1234-123456789012",
        "title": "Senior Product Designer",
        "company": "Example Company",
        "location": "Bengaluru",
        "description": "Design useful product experiences.",
        "url": "https://example.test/jobs/1",
        "skills": ["Figma", "Research"],
        "details": {"work_mode": "Hybrid", "employment_type": "FULL_TIME", "salary_min": 1000000},
        "responsibilities": "Work with product and engineering.",
        "required_qualifications": "Relevant experience.",
        "education": "",
        "certifications": [],
        "application_deadline": None,
        "expires_at": None,
        "posted_at": None,
        "published_at": None,
        "created_at": None,
        "recruiter_contact": "private@example.test",
        "user_id": "private-user",
        "organization_id": "private-org",
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_job_slug_and_canonical_path_are_stable():
    job = make_job()
    assert slugify("Senior Product Designer!") == "senior-product-designer"
    assert public_job_path(job) == "/jobs/senior-product-designer-12345678-1234-1234-1234-123456789012"


def test_public_job_projection_excludes_private_owner_and_contact_data():
    projection = public_job_projection(make_job())
    assert projection["title"] == "Senior Product Designer"
    assert projection["details"]["work_mode"] == "Hybrid"
    assert "recruiter_contact" not in projection
    assert "user_id" not in projection
    assert "organization_id" not in projection
    assert "similar_jobs" not in projection
