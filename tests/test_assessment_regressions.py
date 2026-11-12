from datetime import timedelta
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

from pypdf import PdfReader
from pypdf.generic import IndirectObject
from sqlalchemy import select

from backend import models as m
from backend.assessment_engine import _evaluate_answer, score_session
from backend.rbac import assign_role_to_user
from backend.reporting import text_pdf


def _interview(db, user, config=None):
    company = m.Company(user_id=user["id"], name="Assessment tests", normalized_name="assessment-tests")
    role = m.Role(user_id=user["id"], name="Software engineer")
    db.add_all([company, role])
    db.flush()
    job = m.Job(
        user_id=user["id"],
        company_id=company.id,
        title="Software engineer",
        company=company.name,
        description="Build and test reliable software.",
        url="https://example.test/job",
        fingerprint="assessment-test",
    )
    db.add(job)
    db.flush()
    application = m.Application(user_id=user["id"], job_id=job.id, role_id=role.id)
    round_row = m.InterviewRound(
        job_id=job.id,
        position=1,
        name="Technical interview",
        interview_type="AI",
        config=config
        or {
            "questions": [{"prompt": "Explain the design tradeoffs", "answer": "private-answer"}],
            "human_review": False,
        },
    )
    db.add_all([application, round_row])
    db.flush()
    session = m.InterviewSession(
        application_id=application.id, round_id=round_row.id, session_key="test-assessment-session"
    )
    db.add(session)
    db.commit()
    return application, round_row, session


def test_questions_require_start_and_pending_answers_require_review(client, db, user):
    application, _, session = _interview(db, user)
    base = f"/api/applications/{application.id}/interviews/{session.id}"
    listed = client.get(f"/api/applications/{application.id}/interviews")
    assert listed.status_code == 200
    assert "private-answer" not in listed.text
    assert "questions" not in listed.json()[0]["round"]["config"]
    assert client.get(base + "/assessment").status_code == 409
    assert not db.scalars(select(m.InterviewQuestion)).all()
    started = client.post(base + "/start", json={"consent": True, "ai_disclosure_consent": True})
    assert started.status_code == 200, started.text
    assert "private-answer" not in started.text
    question = started.json()["questions"][0]
    refreshed = client.get(base + "/assessment")
    assert refreshed.json()["questions"][0]["id"] == question["id"]
    response_url = base + f"/questions/{question['id']}/response"
    assert (
        client.post(
            response_url, json={"question_id": question["id"], "answer_text": "My design explanation"}
        ).status_code
        == 200
    )
    repeated = client.post(response_url, json={"question_id": question["id"], "answer_text": "Replace my answer"})
    assert repeated.status_code == 200
    assert client.get(base + "/assessment").json()["questions"][0]["answer_text"] == "My design explanation"
    completed = client.post(
        base + "/complete", json={"idempotency_key": "regression-complete", "evidence": {"completed": True}}
    )
    assert completed.status_code == 200, completed.text
    result = completed.json()
    assert result["status"] == "AWAITING_REVIEW"
    assert result["result"]["score"] is None
    assert result["result"]["qualified"] is None
    assert result["result"]["pending_responses"] == 1
    assert result["report"]["responses"][question["id"]]["answer_text"] == "My design explanation"
    report_url = f"/api/assessments/sessions/{session.id}/report.pdf"
    assert client.get(report_url).status_code == 403
    assign_role_to_user(db, user["id"], "admin", is_primary=True)
    db.commit()
    review = client.get(f"/api/assessments/sessions/{session.id}/review")
    assert review.status_code == 200
    assert review.json()["scores"][0]["score"] is None
    report = client.get(report_url)
    assert report.status_code == 200
    extracted = "\n".join(page.extract_text() for page in PdfReader(BytesIO(report.content)).pages)
    assert "My design explanation" in extracted


def test_expired_interview_cannot_restart_or_read_questions(client, db, user):
    application, _, session = _interview(db, user)
    session.status = "IN_PROGRESS"
    session.started_at = m.utcnow() - timedelta(hours=1)
    session.expires_at = m.utcnow() - timedelta(minutes=1)
    db.commit()
    base = f"/api/applications/{application.id}/interviews/{session.id}"
    assert client.get(base + "/assessment").status_code == 409
    db.refresh(session)
    assert session.status == "EXPIRED"
    # A recoverable technical issue must not provide a timer bypass either.
    session.status = "AUTHORIZED"
    db.commit()
    restarted = client.post(base + "/start", json={"consent": True, "ai_disclosure_consent": True})
    assert restarted.status_code == 409
    db.refresh(session)
    assert session.status == "EXPIRED"


def test_empty_assessment_and_recorded_audio_do_not_receive_failing_scores(client, db, user):
    application, round_row, session = _interview(db, user, {"human_review": False, "passing_score": 0})
    result = score_session(db, session, application, round_row)
    assert result["score"] is None
    assert result["qualified"] is None
    assert result["requires_review"] is True
    question = SimpleNamespace(expected_keywords=["python"], reference_answer="Python")
    _, evaluation = _evaluate_answer(
        question, "Voice response submitted", {"audio_data_url": "data:audio/webm;base64,AQ=="}
    )
    assert evaluation["method"] == "pending_human_or_provider_evaluation"
    score, evaluation = _evaluate_answer(question, "Python", {})
    assert score == 100
    assert evaluation["method"] == "keyword_overlap"


def test_report_preserves_long_content_and_code_across_pages():
    lines = [f"Question {index:03d}: Discuss reliable APIs and explain the tradeoffs." for index in range(120)]
    source = (
        "Candidora assessment report\n"
        + "\n".join(lines)
        + "\nFinal answer: if (a < b && b > c) return <Widget/>; C:\\report\nEND OF REPORT"
    )
    payload = text_pdf(source)
    assert payload.startswith(b"%PDF-1.4")
    reader = PdfReader(BytesIO(payload), strict=True)
    assert len(reader.pages) == 3
    assert all(isinstance(page.raw_get("/Contents"), IndirectObject) for page in reader.pages)
    extracted = "\n".join(page.extract_text() for page in reader.pages)
    assert all(line in extracted for line in lines)
    assert "if (a < b && b > c) return <Widget/>; C:\\report" in extracted
    assert "END OF REPORT" in extracted
    assert "Page 3 of 3" in extracted
    # Retain a generated fixture for visual rendering during verification.
    destination = Path(".runtime/tests/assessment-report-preview.pdf")
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(payload)


def test_html_report_extracts_text_without_scripts_or_losing_paragraphs():
    payload = text_pdf(
        "<h1>Summary</h1><p>First &amp; second</p><script>hidden()</script><p>Final paragraph</p>", html=True
    )
    extracted = PdfReader(BytesIO(payload)).pages[0].extract_text()
    assert "Summary" in extracted and "First & second" in extracted and "Final paragraph" in extracted
    assert "hidden()" not in extracted and "<p>" not in extracted


def test_scored_answers_and_unanswered_questions_keep_weighted_result(client, db, user):
    application, round_row, session = _interview(db, user)
    answered = m.InterviewQuestion(session_id=session.id, sequence=1, prompt_snapshot="First question")
    unanswered = m.InterviewQuestion(session_id=session.id, sequence=2, prompt_snapshot="Second question")
    db.add_all([answered, unanswered])
    db.flush()
    db.add(
        m.CandidateResponse(
            interview_question_id=answered.id,
            session_id=session.id,
            score=100,
            evaluation_status="AUTO_SCORED",
            answer_text="Correct response",
        )
    )
    db.flush()
    result = score_session(db, session, application, round_row)
    assert result["score"] == 50
    assert result["answered"] == 1 and result["total_questions"] == 2
    assert result["qualified"] is False
    assert result["requires_review"] is False
