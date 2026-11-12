from sqlalchemy import select

from backend import models as m
from backend.assessment_engine import validate_round_config
from backend.rbac import assign_role_to_user
from backend.security import password_hasher
from backend.universal_taxonomy import coverage_report, seed_universal_catalog


def test_assessment_configuration_is_normalized_and_validated():
    config = validate_round_config(
        {
            "difficulty": "advanced",
            "experience_level": "senior",
            "question_count": 12,
            "duration_minutes": 45,
            "subjects": "Python",
            "sections": ["technical", "communication"],
            "passing_score": 72,
            "proctoring": {"camera": True},
        },
        "AI",
    )
    assert config["difficulty"] == "ADVANCED"
    assert config["experience_level"] == "SENIOR"
    assert config["subjects"] == ["Python"]
    assert config["proctoring"]["camera"] is True
    assert config["human_review"] is True


def test_universal_catalog_is_idempotent_and_reports_real_question_coverage(db):
    first = seed_universal_catalog(db)
    db.commit()
    second = seed_universal_catalog(db)
    db.commit()
    coverage = coverage_report(db)

    # Eight catalogue labels intentionally resolve to the same canonical role
    # across neighbouring industry families; the canonical master is therefore
    # 698 unique normalized roles from the supplied 706 labels.
    assert first["roles"] == 698
    assert first["targets"] > 0
    assert second["roles"] == 0
    assert coverage["roles"] == 698
    assert coverage["inventory_targets"] > 0
    # The seed creates inventory targets, not fake validated questions.
    assert coverage["validated_questions"] == 0
    assert coverage["question_inventory_is_real"] is True


def test_assessment_mutations_are_scoped_and_generation_is_durable(client, db, user):
    seed_universal_catalog(db)
    db.commit()
    assert (
        client.post(
            "/api/universal/resolve-role",
            json={"title": "Unauthorized Custom Role", "description": "Should not mutate the shared catalogue."},
        ).status_code
        == 403
    )

    admin_password = "Assessment-admin-password-31415!"
    admin = m.User(
        email="assessment-admin@example.com",
        name="Assessment Admin",
        password_hash=password_hasher.hash(admin_password),
        is_admin=True,
    )
    db.add(admin)
    db.flush()
    assign_role_to_user(db, admin.id, "assessment_admin", is_primary=True)
    db.commit()
    login = client.post("/api/auth/login", json={"email": admin.email, "password": admin_password})
    assert login.status_code == 200
    client.headers["X-CSRF-Token"] = login.json()["csrf"]

    role = db.scalars(select(m.UniversalJobRole)).first()
    subject = db.scalars(select(m.UniversalSubject)).first()
    assert role and subject
    question_type = db.scalars(select(m.QuestionType)).first()
    question_input = {
        "role_id": role.id,
        "subject_id": subject.id,
        "question_type_id": question_type.id,
        "difficulty_code": "MODERATE",
        "experience_level_code": "mid_level",
        "prompt": "Explain how you would validate the requirements for this role.",
        "reference_answer": "Review requirements with stakeholders and verify acceptance criteria.",
    }
    created = client.post("/api/assessments/question-bank", json=question_input)
    assert created.status_code == 201, created.text
    assert created.json()["experience_level_code"] == "MID_LEVEL"
    assert created.json()["status"] == "PENDING_VALIDATION"
    assert client.post("/api/assessments/question-bank", json=question_input).status_code == 409
    question_id = created.json()["id"]
    approved = client.post(f"/api/assessments/question-bank/{question_id}/validate", json={"status": "APPROVED"})
    assert approved.status_code == 200, approved.text
    assert db.scalar(select(m.QuestionVersion).where(m.QuestionVersion.question_id == question_id)) is not None
    queued = client.post(
        "/api/assessments/generation-jobs",
        json={
            "role_id": role.id,
            "subject_id": subject.id,
            "difficulty_code": "MODERATE",
            "experience_level_code": "MID_LEVEL",
            "target_count": 10,
        },
    )
    assert queued.status_code == 202, queued.text
    task = db.get(m.Task, queued.json()["task_id"])
    assert task and task.kind == "assessment_generation"

    from workers.runner import execute_task

    execute_task(task.id)
    db.expire_all()
    generation = db.get(m.QuestionGenerationJob, queued.json()["id"])
    completed_task = db.get(m.Task, task.id)
    assert generation.status == "BLOCKED"
    assert completed_task.status == "COMPLETED"
