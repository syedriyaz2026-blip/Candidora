from datetime import timedelta

from backend import models as m
from backend.retention import report


def test_retention_report_uses_per_user_policy_and_is_read_only(db, user):
    now = m.utcnow()
    db.query(m.User).filter_by(id=user["id"]).update({"updated_at": now - timedelta(days=400)})
    db.add(m.SystemSetting(user_id=user["id"], key="privacy", value={"retention_days": 30}))
    resume = m.Resume(name="Old resume", user_id=user["id"], filename="old.pdf", storage_key="old.pdf")
    db.add(resume)
    db.flush()
    db.query(m.Resume).filter_by(id=resume.id).update({"updated_at": now - timedelta(days=40)})
    db.commit()
    result = report(db, now=now)
    assert result["accounts"][0]["retention_days"] == 30
    assert result["resumes"][0]["resume_id"] == resume.id
    assert db.get(m.Resume, resume.id) is not None


def test_active_legal_hold_excludes_user_from_retention_report(db, user):
    now = m.utcnow()
    db.query(m.User).filter_by(id=user["id"]).update({"updated_at": now - timedelta(days=400)})
    db.add(m.LegalHold(subject_type="USER", subject_id=user["id"], reason="Open investigation"))
    db.commit()
    result = report(db, now=now)
    assert all(row["user_id"] != user["id"] for row in result["accounts"])
