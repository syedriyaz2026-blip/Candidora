from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from backend import models as m
from backend.adapters import GreenhouseAdapter, JobSourceAdapter, LeverAdapter, NotSupported
from backend.emailer import render
from backend.matching import estimate
from backend.schemas import DEFAULT_WEIGHTS
from backend.services import canonical_url, quota
from scheduler.service import next_occurrence, tick
from workers.runner import execute_task


def test_matching_unknown_criteria_not_full_score():
    job = SimpleNamespace(
        title="Python Developer", description="Python APIs", skills=["Python", "Docker"], location="", details={}
    )
    result = estimate(job, {"skills": ["Python"]}, {}, {}, DEFAULT_WEIGHTS)
    assert result["score"] == 50 and result["known_weight"] == 40
    assert result["components"]["salary"] is None


def test_no_substring_skill_match():
    from backend.resume_parser import extract_skills

    assert "Java" not in extract_skills("JavaScript development")
    assert "Go" not in extract_skills("Google Cloud")


def test_canonical_preserves_job_identifier():
    assert canonical_url("https://EXAMPLE.com/jobs/?id=3&utm_source=mail#apply") == "https://example.com/jobs?id=3"
    assert canonical_url("https://example.com/jobs?id=4") != canonical_url("https://example.com/jobs?id=3")


def test_contact_finder_only_suggests_public_business_role_mailboxes():
    from backend.contact_finder import business_contacts

    job = SimpleNamespace(
        description=(
            "Contact careers@example.com or jane@gmail.com or private.person@example.com "
            "or chris@example.com or careers.jane@example.com"
        ),
        company="Example",
        url="https://example.com/jobs/1",
    )
    contacts = business_contacts(job)
    assert len(contacts) == 1 and contacts[0]["email"] == "careers@example.com"
    assert contacts[0]["consent"] is False


def test_daily_summary_is_published_once_and_honors_opt_out(db, user):
    from backend.summary import publish_daily_summaries

    publish_daily_summaries(db)
    publish_daily_summaries(db)
    assert len(db.scalars(select(m.Notification).where(m.Notification.category == "summary")).all()) == 1
    preference = m.SystemSetting(user_id=user["id"], key="preferences", value={"daily_summary": False})
    db.add(preference)
    marker = db.scalar(select(m.SystemSetting).where(m.SystemSetting.key == "daily_summary"))
    marker.value = {"published_date": "1900-01-01"}
    db.commit()
    publish_daily_summaries(db)
    assert len(db.scalars(select(m.Notification).where(m.Notification.category == "summary")).all()) == 1


def test_unsupported_adapter_never_submits():
    with pytest.raises(NotSupported):
        JobSourceAdapter({}).submit_application({})


def test_greenhouse_normalization(monkeypatch):
    monkeypatch.setattr(
        GreenhouseAdapter,
        "fetch",
        lambda *args: {
            "jobs": [
                {
                    "id": 42,
                    "title": "Python Developer",
                    "content": "&lt;p&gt;Python and FastAPI&lt;/p&gt;",
                    "location": {"name": "Remote"},
                    "absolute_url": "https://example.com/42",
                }
            ]
        },
    )
    jobs = GreenhouseAdapter({"board": "example", "company": "Example"}).search_jobs()
    assert jobs[0]["external_id"] == "42" and "FastAPI" in jobs[0]["skills"]
    assert "<p>" not in jobs[0]["description"]


def test_lever_normalization(monkeypatch):
    monkeypatch.setattr(
        LeverAdapter,
        "fetch",
        lambda *args: [
            {
                "id": "a",
                "text": "Engineer",
                "descriptionPlain": "Python APIs",
                "applyUrl": "https://example.com/a",
                "categories": {"location": "Remote"},
                "workplaceType": "remote",
            }
        ],
    )
    assert LeverAdapter({"board": "example"}).search_jobs()[0]["work_mode"] == "Remote"


def test_adapter_rejects_arbitrary_host_slug():
    with pytest.raises(Exception):
        GreenhouseAdapter({"board": "../../localhost"}).search_jobs()


def test_template_is_not_executable():
    assert render("{{candidate_name}}", {"candidate_name": "Riya"}) == "Riya"
    with pytest.raises(ValueError):
        render("{{unknown}}", {})
    assert render("{{7*7}}", {}) == "{{7*7}}"


def test_timezone_schedule_and_dst():
    now = datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc)
    assert next_occurrence(8, 0, "Asia/Kolkata", now) == datetime(2026, 1, 1, 2, 30)
    after = datetime(2026, 1, 1, 3, 0, tzinfo=timezone.utc)
    assert next_occurrence(8, 0, "Asia/Kolkata", after) == datetime(2026, 1, 2, 2, 30)
    spring = datetime(2026, 3, 8, 5, 0, tzinfo=timezone.utc)
    assert next_occurrence(2, 30, "America/New_York", spring) > spring.replace(tzinfo=None)


def test_quota_enforced(db, user):
    quota(db, user["id"], "test", 1)
    db.commit()
    with pytest.raises(Exception) as error:
        quota(db, user["id"], "test", 1)
    assert error.value.status_code == 429


def test_scheduler_only_enqueues_once(db, role, user):
    schedule = m.Schedule(
        user_id=user["id"],
        role_id=role["id"],
        hour=8,
        minute=0,
        timezone="Asia/Kolkata",
        next_run=m.utcnow() - timedelta(minutes=1),
    )
    db.add(schedule)
    db.commit()
    assert len(tick(db)) == 1
    assert tick(db) == []


def test_discovery_worker_end_to_end(client, role, job_payload, db, user):
    client.put(
        "/api/profile",
        json={
            "full_name": "Riya Shah",
            "email": "riya@example.com",
            "phone": "1234567890",
            "skills": ["Python", "FastAPI", "Docker"],
            "experience": 4,
        },
    )
    resume = client.post(
        "/api/resumes", files={"file": ("resume.txt", b"Riya Shah\n4 years of experience\nPython FastAPI Docker SQL")}
    ).json()
    client.post("/api/jobs/import", json=job_payload)
    contact = client.post(
        "/api/contacts",
        json={
            "name": "Example hiring team",
            "company": job_payload["company"],
            "email": "careers@example.com",
            "source": job_payload["url"],
        },
    )
    assert contact.status_code == 201
    template = client.post(
        "/api/email-templates",
        json={
            "name": "Introduction",
            "subject": "{{job_title}} interest",
            "body": "Hello {{recruiter_name}}, {{candidate_name}} here.",
        },
    ).json()
    role["config"].update({"source_ids": [job_payload["source_id"]], "application_mode": "semi", "minimum_match": 30})
    role["config"].update({"email_enabled": True, "email_template_id": template["id"]})
    client.put(
        f"/api/roles/{role['id']}", json={"name": role["name"], "resume_id": resume["id"], "config": role["config"]}
    )
    run = client.post(f"/api/roles/{role['id']}/run").json()
    task = db.scalar(select(m.Task).where(m.Task.target_id == run["id"]))
    execute_task(task.id)
    result = client.get(f"/api/automation/{run['id']}").json()
    assert result["status"] == "COMPLETED", result
    assert result["counters"]["matched"] == 1
    assert result["counters"]["email_drafts"] == 1
    email = client.get("/api/emails").json()[0]
    assert email["status"] == "DRAFT" and email["authorized"] is False
    applications = client.get("/api/applications").json()
    assert applications[0]["status"] == "MANUAL_REVIEW"
    assert applications[0]["applied_at"] is None
    execute_task(task.id)
    assert len(client.get("/api/applications").json()) == 1


def test_worker_retry_and_dead_letter(db, user):
    task = m.Task(user_id=user["id"], kind="invalid-kind", target_id="missing", max_attempts=2)
    db.add(task)
    db.commit()
    execute_task(task.id)
    db.refresh(task)
    assert task.status == "RETRY" and task.available_at > m.utcnow()
    task.available_at = m.utcnow() - timedelta(seconds=1)
    db.commit()
    execute_task(task.id)
    db.refresh(task)
    assert task.status == "DEAD" and task.attempts == 2
