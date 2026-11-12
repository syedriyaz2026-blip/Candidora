"""Secure, role-aware assessment orchestration.

This module keeps assessment state in the database instead of in a round's
JSON configuration.  The legacy ``questions`` configuration remains a safe
fallback for old jobs, but new sessions use persisted question assignments,
candidate-scoped rotation history, consent records, and server-side scoring.
"""

from __future__ import annotations

import re
import secrets
from collections import defaultdict

from fastapi import HTTPException
from sqlalchemy import select

from backend import models as m
from backend.universal_taxonomy import normalize, resolve_job_role

DIFFICULTIES = {"EASY", "MODERATE", "ADVANCED", "EXPERT"}
VALID_QUESTION_STATUSES = {"VALIDATED", "APPROVED", "ACTIVE"}
QUESTION_COUNT_DEFAULT = 10
MAX_QUESTION_COUNT = 100
CONSENT_TYPES = {"INTERVIEW", "AI_DISCLOSURE", "CAMERA", "MICROPHONE", "SCREEN_SHARE", "PROCTORING"}


def _as_dict(value):
    return value if isinstance(value, dict) else {}


def _as_list(value):
    return value if isinstance(value, list) else []


def _prompt_identity(value):
    # Preserve non-English letters; catalogue normalization is ASCII-only.
    return re.sub(r"[\W_]+", " ", str(value or "").casefold()).strip()


def validate_round_config(config: dict | None, interview_type: str) -> dict:
    """Normalize and validate configurable interview controls.

    The function is intentionally provider-neutral.  AI generation and code
    execution are optional integrations, while consent, timing, rotation and
    evaluation rules are always enforced locally.
    """

    normalized = dict(_as_dict(config))
    difficulty = str(normalized.get("difficulty") or "MODERATE").upper()
    if difficulty not in DIFFICULTIES:
        raise HTTPException(422, "difficulty must be EASY, MODERATE, ADVANCED, or EXPERT")
    normalized["difficulty"] = difficulty
    count = normalized.get("question_count", QUESTION_COUNT_DEFAULT)
    try:
        count = int(count)
    except (TypeError, ValueError):
        raise HTTPException(422, "question_count must be an integer") from None
    if not 1 <= count <= MAX_QUESTION_COUNT:
        raise HTTPException(422, f"question_count must be between 1 and {MAX_QUESTION_COUNT}")
    normalized["question_count"] = count
    duration = normalized.get("duration_minutes", 30)
    try:
        duration = int(duration)
    except (TypeError, ValueError):
        raise HTTPException(422, "duration_minutes must be an integer") from None
    if not 5 <= duration <= 480:
        raise HTTPException(422, "duration_minutes must be between 5 and 480")
    normalized["duration_minutes"] = duration
    experience = str(normalized.get("experience_level") or "MID_LEVEL").upper().replace(" ", "_")
    if len(experience) > 40 or not re.fullmatch(r"[A-Z0-9_]+", experience):
        raise HTTPException(422, "experience_level must be a valid catalogue code")
    normalized["experience_level"] = experience
    subjects = normalized.get("subjects", [])
    if isinstance(subjects, str):
        subjects = [subjects]
    if not isinstance(subjects, list) or len(subjects) > 20:
        raise HTTPException(422, "subjects must contain at most 20 subject names or codes")
    normalized["subjects"] = list(dict.fromkeys(str(item).strip() for item in subjects if str(item).strip()))
    sections = normalized.get("sections", [])
    if not isinstance(sections, list) or len(sections) > 20:
        raise HTTPException(422, "sections must contain at most 20 sections")
    normalized["sections"] = [str(item).strip() for item in sections if str(item).strip()]
    passing = normalized.get("passing_score", 60)
    try:
        passing = float(passing)
    except (TypeError, ValueError):
        raise HTTPException(422, "passing_score must be numeric") from None
    if not 0 <= passing <= 100:
        raise HTTPException(422, "passing_score must be between 0 and 100")
    normalized["passing_score"] = passing
    normalized["human_review"] = bool(normalized.get("human_review", True))
    proctoring = _as_dict(normalized.get("proctoring"))
    for key in ("camera", "microphone", "screen_share", "identity_verification", "required"):
        if key in proctoring:
            proctoring[key] = bool(proctoring[key])
    if interview_type == "AI":
        proctoring.setdefault("required", bool(proctoring.get("camera") or proctoring.get("microphone")))
    normalized["proctoring"] = proctoring
    if interview_type in {"CODING_TASK", "BROWSER_ASSESSMENT"}:
        normalized.setdefault("human_review", True)
    return normalized


def attach_universal_role(db, job):
    """Resolve a job title to the universal catalogue without duplicating it."""

    if getattr(job, "universal_role_id", None):
        role = db.get(m.UniversalJobRole, job.universal_role_id)
        if role:
            return role
    role, _ = resolve_job_role(
        db,
        job.title,
        job.description or "",
        list(dict.fromkeys((job.skills or []) + (job.mandatory_skills or []) + (job.preferred_skills or []))),
    )
    job.universal_role_id = role.id
    db.flush()
    return role


def _subject_candidates(db, role, config):
    mappings = db.scalars(
        select(m.UniversalRoleSubjectMapping)
        .where(m.UniversalRoleSubjectMapping.role_id == role.id, m.UniversalRoleSubjectMapping.active.is_(True))
        .order_by(m.UniversalRoleSubjectMapping.mapping_type, m.UniversalRoleSubjectMapping.weight.desc())
    ).all()
    requested = {normalize(item) for item in config.get("subjects", [])}
    subjects = []
    for mapping in mappings:
        subject = db.get(m.UniversalSubject, mapping.subject_id)
        if subject and (not requested or normalize(subject.name) in requested or normalize(subject.code) in requested):
            subjects.append((subject, mapping))
    if requested and not subjects:
        for subject in db.scalars(select(m.UniversalSubject).where(m.UniversalSubject.active.is_(True))).all():
            if normalize(subject.name) in requested or normalize(subject.code) in requested:
                subjects.append((subject, None))
    if not subjects:
        for mapping in mappings:
            subject = db.get(m.UniversalSubject, mapping.subject_id)
            if subject:
                subjects.append((subject, mapping))
    return subjects


def _experience_code(db, requested):
    requested = str(requested or "MID_LEVEL").upper().replace(" ", "_")
    row = db.scalar(select(m.UniversalExperienceLevel).where(m.UniversalExperienceLevel.code == requested))
    if row:
        return row.code
    return "MID_LEVEL"


def _legacy_question(question, sequence, section_key="technical"):
    if isinstance(question, str):
        prompt = question
        payload = {}
    elif isinstance(question, dict):
        prompt = str(question.get("prompt") or question.get("question") or "")
        payload = {
            key: value for key, value in question.items() if key not in {"answer", "reference_answer", "solution"}
        }
    else:
        prompt, payload = "", {}
    return {
        "id": str(payload.get("id") or f"legacy-{sequence}"),
        "sequence": sequence,
        "prompt": prompt,
        "section_key": str(payload.get("section_key") or section_key),
        "response_mode": str(payload.get("response_mode") or "TEXT"),
        "time_limit_seconds": int(payload.get("time_limit_seconds") or 300),
    }


def _question_payload(db, assignment):
    question = db.get(m.QuestionBank, assignment.question_id) if assignment.question_id else None
    question_type = db.get(m.QuestionType, question.question_type_id) if question else None
    response = db.scalar(select(m.CandidateResponse).where(m.CandidateResponse.interview_question_id == assignment.id))
    return {
        "id": assignment.id,
        "question_id": assignment.question_id,
        "sequence": assignment.sequence,
        "prompt": assignment.prompt_snapshot,
        "section_key": assignment.section_key,
        "difficulty": assignment.difficulty_code,
        "response_mode": question_type.response_mode if question_type else "TEXT",
        "required": assignment.required,
        "time_limit_seconds": question.time_limit_seconds if question else 300,
        "marks": question.marks if question else 1,
        "status": assignment.status,
        "answered": bool(response),
        "answer_text": response.answer_text if response else "",
    }


def ensure_assessment_questions(db, session, application, round_row):
    """Assign a private, non-repeating question set once per session."""

    existing = db.scalars(
        select(m.InterviewQuestion)
        .where(m.InterviewQuestion.session_id == session.id)
        .order_by(m.InterviewQuestion.sequence)
    ).all()
    if existing:
        return existing
    config = validate_round_config(round_row.config, round_row.interview_type)
    job = db.get(m.Job, application.job_id)
    role = attach_universal_role(db, job) if job else None
    assigned = []
    # Use immutable snapshots as well as bank IDs: legacy questions and a
    # replacement bank row with the same prompt must not repeat on a retry.
    previous_questions = db.scalars(
        select(m.InterviewQuestion)
        .join(m.InterviewSession)
        .join(m.Application)
        .where(
            m.Application.user_id == application.user_id,
            m.InterviewSession.application_id == application.id,
            m.InterviewSession.round_id == round_row.id,
            m.InterviewSession.attempt < session.attempt,
        )
    ).all()
    used_prompts = {_prompt_identity(item.prompt_snapshot) for item in previous_questions}
    if role:
        subjects = _subject_candidates(db, role, config)
        experience_code = _experience_code(db, config.get("experience_level"))
        used_ids = set(
            db.scalars(
                select(m.QuestionUsageHistory.question_id).where(
                    m.QuestionUsageHistory.candidate_user_id == application.user_id,
                    m.QuestionUsageHistory.role_id == role.id,
                )
            ).all()
        )
        used_ids.update(item.question_id for item in previous_questions if item.question_id)
        candidates = []
        for subject, mapping in subjects:
            query = select(m.QuestionBank).where(
                m.QuestionBank.role_id == role.id,
                m.QuestionBank.subject_id == subject.id,
                m.QuestionBank.difficulty_code == config["difficulty"],
                m.QuestionBank.status.in_(VALID_QUESTION_STATUSES),
            )
            exact = db.scalars(query.where(m.QuestionBank.experience_level_code == experience_code)).all()
            fallback = db.scalars(query).all() if not exact else exact
            candidates.extend(
                (row, subject, mapping)
                for row in fallback
                if row.id not in used_ids and _prompt_identity(row.prompt) not in used_prompts
            )
        # System randomness prevents predictable sequences.  The database
        # rotation history remains the source of truth for repeat avoidance.
        secrets.SystemRandom().shuffle(candidates)
        for question, subject, mapping in candidates:
            if len(assigned) >= config["question_count"]:
                break
            if _prompt_identity(question.prompt) in used_prompts:
                continue
            sequence = len(assigned) + 1
            used_prompts.add(_prompt_identity(question.prompt))
            section_key = (
                config["sections"][(sequence - 1) % len(config["sections"])] if config["sections"] else "technical"
            )
            assignment = m.InterviewQuestion(
                session_id=session.id,
                question_id=question.id,
                sequence=sequence,
                prompt_snapshot=question.prompt,
                section_key=section_key,
                subject_id=subject.id,
                difficulty_code=question.difficulty_code,
                required=True,
            )
            db.add(assignment)
            db.flush()
            db.add(
                m.QuestionUsageHistory(
                    question_id=question.id,
                    role_id=role.id,
                    subject_id=subject.id,
                    session_id=session.id,
                    candidate_user_id=application.user_id,
                    organization_id=job.organization_id if job else None,
                    outcome="ASSIGNED",
                )
            )
            assigned.append(assignment)
    if not assigned:
        legacy_questions = _as_list(config.get("questions"))
        # A session can still be started when an administrator has not yet
        # loaded a validated bank.  The payload reports an empty question set
        # and the HR review path remains available; silently fabricating
        # assessment content would be unsafe and would falsify coverage.
        for question in legacy_questions:
            if len(assigned) >= config["question_count"]:
                break
            sequence = len(assigned) + 1
            payload = _legacy_question(question, sequence, config["sections"][0] if config["sections"] else "technical")
            prompt_key = _prompt_identity(payload["prompt"])
            if not prompt_key or prompt_key in used_prompts:
                continue
            used_prompts.add(prompt_key)
            assignment = m.InterviewQuestion(
                session_id=session.id,
                sequence=sequence,
                prompt_snapshot=payload["prompt"],
                section_key=payload["section_key"],
                difficulty_code=config["difficulty"],
                required=True,
            )
            db.add(assignment)
            db.flush()
            assigned.append(assignment)
    if (
        session.attempt > 1
        and len(assigned) != config["question_count"]
        and round_row.interview_type != "HUMAN_INTERVIEW"
    ):
        raise HTTPException(
            409,
            (
                f"Only {len(assigned)} unused questions are available; this retry requires {config['question_count']}. "
                "Contact the hiring team to replenish the question bank before starting."
            ),
        )
    session.evidence = {
        **_as_dict(session.evidence),
        "assessment": {
            "difficulty": config["difficulty"],
            "experience_level": config["experience_level"],
            "question_count": len(assigned),
            "question_source": "validated_question_bank"
            if any(item.question_id for item in assigned)
            else "legacy_config",
        },
    }
    db.flush()
    return assigned


def record_consent(db, session, application, consent_type, granted, metadata=None):
    consent_type = str(consent_type).upper()
    if consent_type not in CONSENT_TYPES:
        raise HTTPException(422, "Unsupported assessment consent type")
    row = db.scalar(
        select(m.CandidateConsentRecord)
        .where(m.CandidateConsentRecord.session_id == session.id, m.CandidateConsentRecord.consent_type == consent_type)
        .order_by(m.CandidateConsentRecord.created_at.desc())
    )
    if not row:
        row = m.CandidateConsentRecord(
            session_id=session.id,
            candidate_user_id=application.user_id,
            consent_type=consent_type,
            granted=bool(granted),
            policy_version="v1",
            metadata_json=_as_dict(metadata),
        )
        db.add(row)
    else:
        row.granted = bool(granted)
        row.withdrawn_at = None if granted else m.utcnow()
        row.metadata_json = _as_dict(metadata)
    db.flush()
    return row


def start_proctoring(db, session, application, config, consent):
    policy = _as_dict(config.get("proctoring"))
    required = bool(policy.get("required"))
    if required and not consent:
        raise HTTPException(422, "Explicit proctoring consent is required")
    record = db.scalar(select(m.ProctoringSession).where(m.ProctoringSession.interview_session_id == session.id))
    if not record:
        record = m.ProctoringSession(
            interview_session_id=session.id,
            status="ACTIVE" if required else "NOT_REQUIRED",
            consent=bool(consent),
            policy=policy,
            started_at=m.utcnow() if required else None,
        )
        db.add(record)
    else:
        record.consent = bool(consent)
        record.policy = policy
        record.status = "ACTIVE" if required else "NOT_REQUIRED"
        record.started_at = record.started_at or (m.utcnow() if required else None)
    if required:
        record_consent(db, session, application, "PROCTORING", True, policy)
    db.flush()
    return record


def record_proctoring_incident(db, session, incident, candidate_explanation="", metadata=None):
    record = db.scalar(select(m.ProctoringSession).where(m.ProctoringSession.interview_session_id == session.id))
    if not record or record.status not in {"ACTIVE", "REVIEW"}:
        raise HTTPException(409, "Proctoring is not active for this session")
    row = m.ProctoringIncident(
        proctoring_session_id=record.id,
        incident_type=incident["incident_type"],
        severity=incident.get("severity", "LOW"),
        evidence_reference=incident.get("evidence_reference"),
        description=incident.get("description", ""),
        candidate_explanation=candidate_explanation or incident.get("candidate_explanation", ""),
        metadata_json=_as_dict(metadata or incident.get("metadata")),
    )
    db.add(row)
    record.summary = {
        **_as_dict(record.summary),
        "incident_count": int(_as_dict(record.summary).get("incident_count", 0)) + 1,
    }
    db.flush()
    return row


def _evaluate_answer(question, answer_text, answer_payload):
    """Return a bounded local score; provider-based evaluation can supersede it."""

    payload = _as_dict(answer_payload)
    if payload.get("audio_data_url"):
        return 0.0, {"method": "pending_human_or_provider_evaluation"}
    expected = [normalize(item) for item in _as_list(question.expected_keywords) if normalize(item)] if question else []
    text = normalize(answer_text or payload.get("answer") or payload.get("code") or "")
    if not text:
        return 0.0, {"method": "empty", "matched_keywords": []}
    if expected:
        matched = [keyword for keyword in expected if keyword in text]
        return round(min(100.0, len(matched) / len(expected) * 100), 2), {
            "method": "keyword_overlap",
            "matched_keywords": matched,
        }
    if question and question.reference_answer:
        reference = normalize(question.reference_answer)
        if text == reference:
            return 100.0, {"method": "normalized_exact_match"}
        reference_terms = set(reference.split())
        answer_terms = set(text.split())
        overlap = len(reference_terms & answer_terms) / max(1, len(reference_terms))
        return round(min(100.0, overlap * 100), 2), {"method": "reference_overlap"}
    return 0.0, {"method": "pending_human_or_provider_evaluation"}


def record_response(db, session, application, question_id, answer_text, answer_payload):
    assignment = db.get(m.InterviewQuestion, question_id)
    if not assignment or assignment.session_id != session.id:
        raise HTTPException(404, "Assessment question not found")
    if assignment.status in {"RESPONDED", "LOCKED"}:
        existing = db.scalar(
            select(m.CandidateResponse).where(m.CandidateResponse.interview_question_id == assignment.id)
        )
        return existing, assignment
    question = db.get(m.QuestionBank, assignment.question_id) if assignment.question_id else None
    score, evaluation = _evaluate_answer(question, answer_text, answer_payload)
    auto_scored = (
        bool(question and (question.reference_answer or question.expected_keywords))
        and evaluation["method"] != "pending_human_or_provider_evaluation"
    )
    response = db.scalar(select(m.CandidateResponse).where(m.CandidateResponse.interview_question_id == assignment.id))
    if not response:
        response = m.CandidateResponse(
            interview_question_id=assignment.id,
            session_id=session.id,
            answer_text=answer_text or "",
            answer_payload=_as_dict(answer_payload),
            submitted_at=m.utcnow(),
            evaluation_status="AUTO_SCORED" if auto_scored else "PENDING",
            evaluation=evaluation,
            score=score if auto_scored else None,
        )
        db.add(response)
    assignment.status = "RESPONDED"
    assignment.responded_at = m.utcnow()
    db.flush()
    return response, assignment


def score_session(db, session, application, round_row):
    assignments = db.scalars(select(m.InterviewQuestion).where(m.InterviewQuestion.session_id == session.id)).all()
    responses = {
        row.interview_question_id: row
        for row in db.scalars(select(m.CandidateResponse).where(m.CandidateResponse.session_id == session.id)).all()
    }
    by_section = defaultdict(
        lambda: {"score": 0.0, "max": 0.0, "answered": 0, "pending": 0, "total": 0, "subject_id": None}
    )
    for assignment in assignments:
        question = db.get(m.QuestionBank, assignment.question_id) if assignment.question_id else None
        bucket = by_section[assignment.section_key or "technical"]
        bucket["subject_id"] = assignment.subject_id
        bucket["max"] += float(question.marks if question else 1)
        bucket["total"] += 1
        response = responses.get(assignment.id)
        if response:
            bucket["answered"] += 1
            if response.score is None or response.evaluation_status == "PENDING":
                bucket["pending"] += 1
            else:
                bucket["score"] += float(response.score) / 100 * float(question.marks if question else 1)
    total_score = sum(item["score"] for item in by_section.values())
    total_max = sum(item["max"] for item in by_section.values()) or 1
    percentage = round(total_score / total_max * 100, 2)
    config = validate_round_config(round_row.config, round_row.interview_type)
    pending_count = sum(item["pending"] for item in by_section.values())
    requires_review = not assignments or pending_count > 0
    result = {
        "score": None if requires_review else percentage,
        "passing_score": config["passing_score"],
        "qualified": None if requires_review else percentage >= config["passing_score"],
        "evaluation_status": "PENDING_REVIEW" if requires_review else "SCORED",
        "pending_responses": pending_count,
        "requires_review": requires_review,
        "answered": sum(item["answered"] for item in by_section.values()),
        "total_questions": len(assignments),
        "sections": {},
        "evaluation_mode": "local_rules",
    }
    for section_key, item in by_section.items():
        section_percentage = round(item["score"] / (item["max"] or 1) * 100, 2)
        result["sections"][section_key] = {
            "score": None if item["pending"] else section_percentage,
            "answered": item["answered"],
            "total": item["total"],
            "pending": item["pending"],
        }
        existing = db.scalar(
            select(m.CandidateScore).where(
                m.CandidateScore.session_id == session.id,
                m.CandidateScore.section_key == section_key,
                m.CandidateScore.subject_id == item["subject_id"],
            )
        )
        if not existing:
            existing = m.CandidateScore(
                session_id=session.id,
                section_key=section_key,
                subject_id=item["subject_id"],
                score=item["score"],
                max_score=item["max"],
                percentage=section_percentage,
                evaluator="pending" if item["pending"] else "local_rules",
                details={"answered": item["answered"], "total": item["total"], "pending": item["pending"]},
            )
            db.add(existing)
        else:
            existing.score = item["score"]
            existing.max_score = item["max"]
            existing.percentage = section_percentage
            existing.evaluator = "pending" if item["pending"] else "local_rules"
            existing.details = {"answered": item["answered"], "total": item["total"], "pending": item["pending"]}
    session.result = {**_as_dict(session.result), "assessment": result}
    db.flush()
    return result


def assessment_session_payload(db, session, application, round_row):
    assignments = ensure_assessment_questions(db, session, application, round_row)
    proctoring = db.scalar(select(m.ProctoringSession).where(m.ProctoringSession.interview_session_id == session.id))
    return {
        "session_id": session.id,
        "status": session.status,
        "round": {"id": round_row.id, "name": round_row.name, "interview_type": round_row.interview_type},
        "instructions": _as_dict(round_row.config).get(
            "instructions", "Read each question carefully and submit your own response."
        ),
        "questions": [_question_payload(db, item) for item in assignments],
        "proctoring": {
            "required": bool(proctoring and proctoring.policy.get("required")),
            "status": proctoring.status if proctoring else "NOT_STARTED",
            "policy": proctoring.policy if proctoring else _as_dict(round_row.config).get("proctoring", {}),
        },
    }


def close_proctoring(db, session):
    record = db.scalar(select(m.ProctoringSession).where(m.ProctoringSession.interview_session_id == session.id))
    if record and record.status == "ACTIVE":
        record.status = "COMPLETED"
        record.ended_at = m.utcnow()
        db.flush()
    return record
