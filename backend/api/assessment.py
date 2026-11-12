"""Assessment administration and HR review endpoints."""

from __future__ import annotations

import hashlib
import json

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import case, func, select

from backend import models as m
from backend import schemas as s
from backend.assessment_engine import VALID_QUESTION_STATUSES, normalize
from backend.db import get_db
from backend.rbac import user_has_permission, user_has_role
from backend.reporting import text_pdf
from backend.security import agency_membership, audit, current_user, public, require_any_permission

router = APIRouter(prefix="/api/assessments", tags=["Assessments"])
assessment_reader = require_any_permission(["assessment.read", "assessment.manage"])
assessment_manager = require_any_permission(["assessment.manage"])
generation_reader = require_any_permission(["assessment.manage"])


class GenerationJobInput(BaseModel):
    role_id: str
    subject_id: str
    difficulty_code: str = Field(pattern=r"^(EASY|MODERATE|ADVANCED|EXPERT)$")
    experience_level_code: str = Field(min_length=2, max_length=40)
    target_count: int = Field(default=1000, ge=1, le=1000)
    priority: int = Field(default=50, ge=1, le=100)
    provider: str = Field(default="not-configured", min_length=2, max_length=60)


def _question_projection(db, row):
    question_type = db.get(m.QuestionType, row.question_type_id)
    subject = db.get(m.UniversalSubject, row.subject_id)
    role = db.get(m.UniversalJobRole, row.role_id)
    return {
        "id": row.id,
        "role": {"id": role.id, "title": role.canonical_title} if role else None,
        "subject": {"id": subject.id, "name": subject.name, "code": subject.code} if subject else None,
        "question_type": {
            "id": question_type.id,
            "code": question_type.code,
            "response_mode": question_type.response_mode,
        }
        if question_type
        else None,
        "difficulty_code": row.difficulty_code,
        "experience_level_code": row.experience_level_code,
        "prompt": row.prompt,
        "reference_answer": row.reference_answer,
        "explanation": row.explanation,
        "evaluation_criteria": row.evaluation_criteria,
        "expected_keywords": row.expected_keywords,
        "common_incorrect_answers": row.common_incorrect_answers,
        "scoring_criteria": row.scoring_criteria,
        "practical_scenario": row.practical_scenario,
        "time_limit_seconds": row.time_limit_seconds,
        "marks": row.marks,
        "fingerprint": row.fingerprint,
        "semantic_fingerprint": row.semantic_fingerprint,
        "version": row.version,
        "status": row.status,
        "source": row.source,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
    }


def _question_fingerprint(data: s.AssessmentQuestionInput):
    normalized_prompt = normalize(data.prompt)
    exact_payload = "|".join(
        [
            data.role_id,
            data.subject_id,
            data.question_type_id,
            data.difficulty_code,
            data.experience_level_code,
            normalized_prompt,
        ]
    )
    return hashlib.sha256(exact_payload.encode()).hexdigest(), hashlib.sha256(normalized_prompt.encode()).hexdigest()


@router.get("/question-bank")
def list_question_bank(
    user=Depends(assessment_reader),
    db=Depends(get_db),
    q: str = Query(default="", max_length=300),
    role_id: str | None = None,
    subject_id: str | None = None,
    difficulty_code: str | None = None,
    status: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
):
    _ = user
    statement = select(m.QuestionBank).order_by(m.QuestionBank.created_at.desc()).limit(limit)
    if role_id:
        statement = statement.where(m.QuestionBank.role_id == role_id)
    if subject_id:
        statement = statement.where(m.QuestionBank.subject_id == subject_id)
    if difficulty_code:
        statement = statement.where(m.QuestionBank.difficulty_code == difficulty_code.upper())
    if status:
        statement = statement.where(m.QuestionBank.status == status.upper())
    if q.strip():
        statement = statement.where(m.QuestionBank.prompt.ilike(f"%{q.strip()}%"))
    return [_question_projection(db, row) for row in db.scalars(statement).all()]


@router.get("/question-types")
def list_question_types(user=Depends(assessment_reader), db=Depends(get_db)):
    _ = user
    return [
        public(row)
        for row in db.scalars(
            select(m.QuestionType).where(m.QuestionType.active.is_(True)).order_by(m.QuestionType.code)
        ).all()
    ]


@router.get("/experience-levels")
def list_experience_levels(user=Depends(assessment_reader), db=Depends(get_db)):
    _ = user
    return [
        public(row)
        for row in db.scalars(select(m.UniversalExperienceLevel).order_by(m.UniversalExperienceLevel.sort_order)).all()
    ]


@router.post("/question-bank", status_code=201)
def create_question(data: s.AssessmentQuestionInput, user=Depends(assessment_manager), db=Depends(get_db)):
    role = db.get(m.UniversalJobRole, data.role_id)
    subject = db.get(m.UniversalSubject, data.subject_id)
    question_type = db.get(m.QuestionType, data.question_type_id)
    level = db.scalar(
        select(m.UniversalExperienceLevel).where(m.UniversalExperienceLevel.code == data.experience_level_code.upper())
    )
    mapping = db.scalar(
        select(m.UniversalRoleSubjectMapping).where(
            m.UniversalRoleSubjectMapping.role_id == data.role_id,
            m.UniversalRoleSubjectMapping.subject_id == data.subject_id,
            m.UniversalRoleSubjectMapping.active.is_(True),
        )
    )
    if (
        not role
        or not role.active
        or not subject
        or not subject.active
        or not question_type
        or not question_type.active
        or not level
        or not mapping
    ):
        raise HTTPException(
            422,
            "Role, subject, question type, experience level, and role-subject mapping must be valid catalogue records",
        )
    fingerprint, semantic_fingerprint = _question_fingerprint(data)
    if db.scalar(select(m.QuestionBank.id).where(m.QuestionBank.fingerprint == fingerprint)):
        raise HTTPException(409, "An identical question already exists")
    if db.scalar(select(m.QuestionBank.id).where(m.QuestionBank.semantic_fingerprint == semantic_fingerprint)):
        raise HTTPException(409, "A semantically identical question already exists")
    values = data.model_dump()
    values.update(
        difficulty_code=data.difficulty_code.upper(), experience_level_code=data.experience_level_code.upper()
    )
    row = m.QuestionBank(
        **values,
        fingerprint=fingerprint,
        semantic_fingerprint=semantic_fingerprint,
        status="PENDING_VALIDATION",
        source="admin",
    )
    db.add(row)
    db.flush()
    db.add(
        m.QuestionFingerprint(question_id=row.id, fingerprint=fingerprint, semantic_fingerprint=semantic_fingerprint)
    )
    db.add(
        m.QuestionVersion(
            question_id=row.id, version=1, snapshot=data.model_dump(mode="json"), created_by_user_id=user.id
        )
    )
    db.add(
        m.QuestionValidationRecord(
            question_id=row.id,
            validator_type="human_admin",
            status="PENDING",
            validation_data={"created_by": user.id},
            validated_by_user_id=user.id,
        )
    )
    audit(db, user.id, "assessment.question.created", row.id, role_id=row.role_id, subject_id=row.subject_id)
    db.commit()
    return _question_projection(db, row)


@router.post("/question-bank/{question_id}/validate")
def validate_question(
    question_id: str,
    data: s.AssessmentQuestionValidationInput,
    user=Depends(assessment_manager),
    db=Depends(get_db),
):
    row = db.get(m.QuestionBank, question_id)
    if not row:
        raise HTTPException(404, "Question not found")
    row.status = data.status
    db.add(
        m.QuestionValidationRecord(
            question_id=row.id,
            validator_type="human_admin",
            status=data.status,
            score=data.score,
            notes=data.notes,
            validated_by_user_id=user.id,
        )
    )
    db.add(
        m.QuestionApprovalRecord(
            question_id=row.id,
            decision="APPROVED" if data.status == "APPROVED" else data.status,
            reason=data.notes,
            approved_by_user_id=user.id,
        )
    )
    target = db.scalar(
        select(m.QuestionInventoryTarget).where(
            m.QuestionInventoryTarget.role_id == row.role_id,
            m.QuestionInventoryTarget.subject_id == row.subject_id,
            m.QuestionInventoryTarget.difficulty_code == row.difficulty_code,
        )
    )
    if target:
        target.validated_count = (
            db.scalar(
                select(func.count(m.QuestionBank.id)).where(
                    m.QuestionBank.role_id == row.role_id,
                    m.QuestionBank.subject_id == row.subject_id,
                    m.QuestionBank.difficulty_code == row.difficulty_code,
                    m.QuestionBank.status.in_(VALID_QUESTION_STATUSES),
                )
            )
            or 0
        )
        target.status = "READY" if target.validated_count >= target.reserve_threshold else "DEPLETED"
        target.last_replenished_at = m.utcnow() if target.validated_count else target.last_replenished_at
    audit(db, user.id, "assessment.question.validated", row.id, status=row.status)
    db.commit()
    return _question_projection(db, row)


@router.get("/coverage")
def assessment_coverage(user=Depends(assessment_reader), db=Depends(get_db)):
    _ = user
    rows = db.execute(
        select(
            m.QuestionInventoryTarget.role_id,
            m.QuestionInventoryTarget.subject_id,
            m.QuestionInventoryTarget.difficulty_code,
            m.QuestionInventoryTarget.target_count,
            func.coalesce(
                func.sum(case((m.QuestionBank.status.in_(VALID_QUESTION_STATUSES), 1), else_=0)),
                0,
            ),
        )
        .outerjoin(
            m.QuestionBank,
            (m.QuestionBank.role_id == m.QuestionInventoryTarget.role_id)
            & (m.QuestionBank.subject_id == m.QuestionInventoryTarget.subject_id)
            & (m.QuestionBank.difficulty_code == m.QuestionInventoryTarget.difficulty_code),
        )
        .group_by(
            m.QuestionInventoryTarget.role_id,
            m.QuestionInventoryTarget.subject_id,
            m.QuestionInventoryTarget.difficulty_code,
            m.QuestionInventoryTarget.target_count,
        )
        .order_by(m.QuestionInventoryTarget.target_count)
    ).all()
    return {
        "buckets": [
            {
                "role_id": role_id,
                "subject_id": subject_id,
                "difficulty_code": difficulty,
                "target_count": target,
                "validated_count": validated,
                "gap": max(0, int(target) - int(validated)),
            }
            for role_id, subject_id, difficulty, target, validated in rows
        ]
    }


@router.post("/generation-jobs", status_code=202)
def queue_generation_job(data: GenerationJobInput, user=Depends(assessment_manager), db=Depends(get_db)):
    role = db.get(m.UniversalJobRole, data.role_id)
    subject = db.get(m.UniversalSubject, data.subject_id)
    level = db.scalar(
        select(m.UniversalExperienceLevel).where(m.UniversalExperienceLevel.code == data.experience_level_code.upper())
    )
    mapping = db.scalar(
        select(m.UniversalRoleSubjectMapping).where(
            m.UniversalRoleSubjectMapping.role_id == data.role_id,
            m.UniversalRoleSubjectMapping.subject_id == data.subject_id,
            m.UniversalRoleSubjectMapping.active.is_(True),
        )
    )
    if not role or not subject or not level or not mapping:
        raise HTTPException(
            422, "Role, subject, experience level, and role-subject mapping must be valid catalogue records"
        )
    generation_values = data.model_dump()
    generation_values["difficulty_code"] = data.difficulty_code.upper()
    row = m.QuestionGenerationJob(**generation_values)
    db.add(row)
    db.flush()
    task = m.Task(user_id=user.id, kind="assessment_generation", target_id=row.id, max_attempts=1)
    db.add(task)
    db.add(m.QuestionGenerationLog(generation_job_id=row.id, event="QUEUED", detail={"requested_by": user.id}))
    audit(db, user.id, "assessment.generation.queued", row.id, target_count=data.target_count)
    db.commit()
    return {"id": row.id, "task_id": task.id, "status": row.status, "provider": row.provider, "generated": False}


@router.get("/generation-jobs")
def list_generation_jobs(
    user=Depends(generation_reader),
    db=Depends(get_db),
    status: str | None = Query(default=None, max_length=30),
    limit: int = Query(default=100, ge=1, le=500),
):
    _ = user
    statement = select(m.QuestionGenerationJob).order_by(m.QuestionGenerationJob.created_at.desc()).limit(limit)
    if status:
        statement = statement.where(m.QuestionGenerationJob.status == status.upper())
    return [public(row) for row in db.scalars(statement).all()]


@router.get("/sessions/{session_id}/review")
def review_assessment(session_id: str, user=Depends(current_user), db=Depends(get_db)):
    session = db.get(m.InterviewSession, session_id)
    application = db.get(m.Application, session.application_id) if session else None
    job = db.get(m.Job, application.job_id) if application else None
    if not session or not application or not job:
        raise HTTPException(404, "Assessment session not found")
    allowed = user_has_role(db, user.id, "admin") or user_has_role(db, user.id, "super_admin")
    can_read = user_has_permission(db, user.id, "assessment.read") or user_has_permission(
        db, user.id, "assessment.manage"
    )
    if user.account_type == "company" and user.organization_id == job.organization_id and can_read:
        allowed = True
    if job.agency_id and user.account_type == "agency" and can_read:
        agency_membership(db, user, job.agency_id, {"OWNER", "MANAGER", "RECRUITER"})
        allowed = True
    if not allowed:
        raise HTTPException(403, "Hiring-side assessment review access required")
    assignments = db.scalars(
        select(m.InterviewQuestion)
        .where(m.InterviewQuestion.session_id == session.id)
        .order_by(m.InterviewQuestion.sequence)
    ).all()
    responses = {
        row.interview_question_id: row
        for row in db.scalars(select(m.CandidateResponse).where(m.CandidateResponse.session_id == session.id)).all()
    }
    scores = db.scalars(select(m.CandidateScore).where(m.CandidateScore.session_id == session.id)).all()
    proctoring = db.scalar(select(m.ProctoringSession).where(m.ProctoringSession.interview_session_id == session.id))
    incidents = []
    if proctoring:
        incidents = db.scalars(
            select(m.ProctoringIncident)
            .where(m.ProctoringIncident.proctoring_session_id == proctoring.id)
            .order_by(m.ProctoringIncident.observed_at)
        ).all()
    return {
        "session": public(session),
        "candidate_id": application.user_id,
        "questions": [
            {
                "id": assignment.id,
                "sequence": assignment.sequence,
                "prompt": assignment.prompt_snapshot,
                "section_key": assignment.section_key,
                "response": {
                    "answer_text": responses[assignment.id].answer_text,
                    "answer_payload": responses[assignment.id].answer_payload,
                    "evaluation": responses[assignment.id].evaluation,
                    "score": responses[assignment.id].score,
                }
                if assignment.id in responses
                else None,
            }
            for assignment in assignments
        ],
        "scores": [
            public(row) | ({"score": None, "percentage": None} if row.evaluator == "pending" else {}) for row in scores
        ],
        "proctoring": {
            "session": public(proctoring) if proctoring else None,
            "incidents": [public(row) for row in incidents],
        },
    }


@router.get("/sessions/{session_id}/report.pdf")
def download_assessment_report(session_id: str, user=Depends(current_user), db=Depends(get_db)):
    """Download the authorized evidence review as a minimal local PDF artifact."""
    payload = review_assessment(session_id, user, db)
    session = payload["session"]
    summary = json.dumps(payload, indent=2, default=str)
    content = f"Candidora assessment report\nSession: {session.get('id')}\nStatus: {session.get('status')}\n\n{summary}"
    return Response(
        content=text_pdf(content),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="assessment-{session_id}.pdf"'},
    )
