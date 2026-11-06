from types import SimpleNamespace

import pytest

from backend import models as m
from scripts import e2e_recruitment_fixture as fixture


def test_fixture_rejects_production_even_with_local_database(monkeypatch):
    monkeypatch.setattr(
        fixture,
        "settings",
        lambda: SimpleNamespace(app_env="production", database_url="sqlite:///.runtime/dev.db"),
    )

    with pytest.raises(SystemExit, match="forbidden in production"):
        fixture.require_safe_database()


def test_fixture_rejects_sqlite_database_outside_runtime_tests(monkeypatch, tmp_path):
    monkeypatch.setattr(
        fixture,
        "settings",
        lambda: SimpleNamespace(app_env="testing", database_url=f"sqlite:///{tmp_path / 'outside_test.db'}"),
    )

    with pytest.raises(SystemExit, match="Refusing recruitment fixture database"):
        fixture.require_safe_database()


def test_fixture_rejects_nonfixture_email_before_lookup(db):
    with pytest.raises(SystemExit, match="Fixture email must match"):
        fixture.require_test_user(db, "real-user@example.com")


def test_fixture_cannot_moderate_a_job_owned_by_another_user(db):
    fixture_owner = m.User(
        email="recruitment-browser-owner@example.com",
        name="Disposable Owner",
        password_hash="unused",
        account_type="company",
    )
    other_owner = m.User(
        email="other-owner@example.com",
        name="Other Owner",
        password_hash="unused",
        account_type="company",
    )
    db.add_all([fixture_owner, other_owner])
    db.flush()
    company = m.Company(
        user_id=other_owner.id,
        name="Other Company",
        normalized_name="other company",
    )
    db.add(company)
    db.flush()
    job = m.Job(
        user_id=other_owner.id,
        company_id=company.id,
        title="Other job",
        company=company.name,
        description="A job that belongs to a different employer account.",
        url="https://example.com/other-job",
        fingerprint="foreign-owned-job",
        posting_type="COMPANY",
        lifecycle_status="PENDING_REVIEW",
        approval_status="PENDING_REVIEW",
    )
    db.add(job)
    db.commit()

    with pytest.raises(SystemExit, match="not owned by the disposable employer"):
        fixture.moderate_job(db, fixture_owner.email, job.id, "APPROVED")

    db.refresh(job)
    assert job.lifecycle_status == "PENDING_REVIEW"
    assert job.approval_status != "APPROVED"
