from pathlib import Path

from backend import models as m
from scripts.reconcile_storage import local_keys, report


def test_reconciliation_reports_missing_and_orphaned_objects(db, user):
    resume = m.Resume(name="Resume", user_id=user["id"], filename="resume.pdf", storage_key="resume.pdf")
    db.add(resume)
    db.add(m.StorageCleanup(storage_key="pending.pdf", reason="resume_deleted"))
    db.commit()
    result = report(db, {"resume.pdf", "orphan.pdf"})
    assert result["missing"] == ["pending.pdf"]
    assert result["orphaned"] == ["orphan.pdf"]


def test_local_key_listing_ignores_directories(tmp_path: Path):
    (tmp_path / "one.bin").write_bytes(b"1")
    (tmp_path / "nested").mkdir()
    assert local_keys(tmp_path) == {"one.bin"}
