import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend import models as m


@pytest.fixture
def migrated_interviews(tmp_path):
    spec = importlib.util.spec_from_file_location(
        "interview_retry_migration",
        Path(__file__).resolve().parents[1] / "database/migrations/versions/ck12345678901_interview_retry_attempts.py",
    )
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    engine = sa.create_engine(f"sqlite:///{(tmp_path / 'retry-migration.db').as_posix()}")
    with engine.connect() as connection:
        connection.exec_driver_sql("PRAGMA foreign_keys=ON")
        connection.exec_driver_sql("CREATE TABLE applications (id TEXT PRIMARY KEY)")
        connection.exec_driver_sql("CREATE TABLE interview_rounds (id TEXT PRIMARY KEY)")
        connection.exec_driver_sql("""CREATE TABLE interview_sessions (
            id TEXT PRIMARY KEY, application_id TEXT NOT NULL REFERENCES applications(id),
            round_id TEXT NOT NULL REFERENCES interview_rounds(id), attempt INTEGER NOT NULL DEFAULT 1,
            session_key TEXT NOT NULL UNIQUE, completion_key TEXT UNIQUE, evidence TEXT NOT NULL,
            UNIQUE(application_id, round_id))""")
        for table in ("candidate_responses", "interview_reviews", "interview_reports", "interview_events"):
            connection.exec_driver_sql(
                f"CREATE TABLE {table} (id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES interview_sessions(id) ON DELETE CASCADE, content TEXT NOT NULL)"
            )
        connection.exec_driver_sql("INSERT INTO applications VALUES ('application')")
        connection.exec_driver_sql("INSERT INTO interview_rounds VALUES ('round')")
        connection.exec_driver_sql(
            "INSERT INTO interview_sessions VALUES ('session', 'application', 'round', 1, 'key', 'completed', 'original evidence')"
        )
        for table in ("candidate_responses", "interview_reviews", "interview_reports", "interview_events"):
            connection.exec_driver_sql(f"INSERT INTO {table} VALUES ('record', 'session', 'preserve {table}')")
        connection.commit()
        context = MigrationContext.configure(connection)
        with Operations.context(context), context.begin_transaction(_per_migration=True):
            migration.upgrade()
        connection.commit()
        yield connection, context, migration
    engine.dispose()


def assert_preserved(connection):
    assert (
        connection.exec_driver_sql("SELECT evidence FROM interview_sessions WHERE id='session'").scalar_one()
        == "original evidence"
    )
    for table in ("candidate_responses", "interview_reviews", "interview_reports", "interview_events"):
        assert connection.exec_driver_sql(f"SELECT content FROM {table}").scalar_one() == f"preserve {table}"
    assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1
    assert not connection.exec_driver_sql("PRAGMA foreign_key_check").all()


def test_upgrade_preserves_children_enforces_attempt_uniqueness_and_blocks_lossy_downgrade(migrated_interviews):
    connection, context, migration = migrated_interviews
    assert_preserved(connection)
    connection.exec_driver_sql(
        "INSERT INTO interview_sessions VALUES ('retry', 'application', 'round', 2, 'retry-key', NULL, '{}')"
    )
    connection.commit()
    with pytest.raises(IntegrityError), connection.begin_nested():
        connection.exec_driver_sql(
            "INSERT INTO interview_sessions VALUES ('duplicate', 'application', 'round', 2, 'duplicate-key', NULL, '{}')"
        )
    connection.commit()
    with (
        pytest.raises(RuntimeError, match="retry history exists"),
        Operations.context(context),
        context.begin_transaction(_per_migration=True),
    ):
        migration.downgrade()
    assert connection.exec_driver_sql("SELECT COUNT(*) FROM interview_sessions").scalar_one() == 2
    assert_preserved(connection)


def test_downgrade_and_reupgrade_without_retries_preserve_all_data(migrated_interviews):
    connection, context, migration = migrated_interviews
    with Operations.context(context), context.begin_transaction(_per_migration=True):
        migration.downgrade()
    connection.commit()
    assert_preserved(connection)
    with pytest.raises(IntegrityError), connection.begin_nested():
        connection.exec_driver_sql(
            "INSERT INTO interview_sessions VALUES ('retry', 'application', 'round', 2, 'retry-key', NULL, '{}')"
        )
    connection.commit()
    with Operations.context(context), context.begin_transaction(_per_migration=True):
        migration.upgrade()
    connection.commit()
    connection.exec_driver_sql(
        "INSERT INTO interview_sessions VALUES ('retry', 'application', 'round', 2, 'retry-key', NULL, '{}')"
    )
    assert_preserved(connection)


def test_fresh_alembic_database_keeps_actual_review_answer_and_report_references(tmp_path):
    """Exercise the full migration chain, not metadata.create_all()."""
    root = Path(__file__).resolve().parents[1]
    url = f"sqlite:///{(tmp_path / 'fresh-interviews.db').as_posix()}"
    environment = {**os.environ, "DATABASE_URL": url, "APP_ENV": "testing"}

    def migrate(target):
        result = subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", target],
            cwd=root,
            env=environment,
            capture_output=True,
            text=True,
            timeout=120,
        )
        assert result.returncode == 0, result.stdout + result.stderr

    migrate("cj12345678901")
    engine = sa.create_engine(url)
    with Session(engine) as db:
        candidate = m.User(email="migration-candidate@example.com", name="Candidate", password_hash="fixture")
        reviewer = m.User(
            email="migration-reviewer@example.com", name="Reviewer", password_hash="fixture", account_type="company"
        )
        db.add_all([candidate, reviewer])
        db.flush()
        company = m.Company(user_id=reviewer.id, name="Migration employer", normalized_name="migration employer")
        db.add(company)
        db.flush()
        role = m.Role(user_id=candidate.id, name="Migration role")
        job = m.Job(
            user_id=reviewer.id,
            company_id=company.id,
            title="Migration role",
            company="Migration employer",
            description="Verify retries",
            url="https://example.com/retry",
            fingerprint="migration-retry-job",
        )
        db.add_all([role, job])
        db.flush()
        application = m.Application(user_id=candidate.id, job_id=job.id, role_id=role.id, status="INTERVIEW")
        round_row = m.InterviewRound(
            job_id=job.id, position=1, name="Interview", interview_type="AI", config={"question_count": 1}
        )
        db.add_all([application, round_row])
        db.flush()
        original = m.InterviewSession(
            application_id=application.id,
            round_id=round_row.id,
            session_key="migration-original",
            attempt=1,
            status="FAILED",
            completion_key="migration-completion",
            evidence={"original": True},
        )
        db.add(original)
        db.flush()
        question = m.InterviewQuestion(session_id=original.id, sequence=1, prompt_snapshot="Original question")
        db.add(question)
        db.flush()
        answer = m.CandidateResponse(
            session_id=original.id, interview_question_id=question.id, answer_text="Original answer"
        )
        review = m.InterviewReview(
            session_id=original.id,
            reviewer_user_id=reviewer.id,
            decision="RETRY",
            reason="Retry approved",
            feedback="Original feedback",
        )
        report = m.InterviewReport(session_id=original.id, responses={question.id: {"answer_text": "Original answer"}})
        db.add_all([answer, review, report])
        db.commit()
        identifiers = original.id, application.id, round_row.id, answer.id, review.id, report.id, question.id
    migrate("ck12345678901")
    original_id, application_id, round_id, answer_id, review_id, report_id, question_id = identifiers
    with Session(engine) as db:
        successor = m.InterviewSession(
            application_id=application_id, round_id=round_id, session_key="migration-retry", attempt=2
        )
        db.add(successor)
        db.commit()
        assert db.get(m.InterviewSession, original_id).evidence == {"original": True}
        assert db.get(m.CandidateResponse, answer_id).interview_question_id == question_id
        assert db.get(m.CandidateResponse, answer_id).answer_text == "Original answer"
        assert db.get(m.InterviewReview, review_id).session_id == original_id
        assert db.get(m.InterviewReview, review_id).feedback == "Original feedback"
        assert db.get(m.InterviewReport, report_id).responses[question_id]["answer_text"] == "Original answer"
        assert not db.scalar(sa.select(m.InterviewReview).where(m.InterviewReview.session_id == successor.id))
        with pytest.raises(IntegrityError), db.begin_nested():
            db.add(
                m.InterviewSession(
                    application_id=application_id, round_id=round_id, session_key="duplicate-retry", attempt=2
                )
            )
            db.flush()
    with engine.connect() as connection:
        assert not connection.exec_driver_sql("PRAGMA foreign_key_check").all()
    engine.dispose()
