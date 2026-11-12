from pathlib import Path

from backend import models as m
from backend import storage
from backend.storage_manifest import reconcile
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


def test_reconcile_backfills_only_referenced_readable_objects(db, user):
    storage.put("legacy-resume.pdf", b"legacy resume")
    db.add(m.Resume(name="Resume", user_id=user["id"], filename="resume.pdf", storage_key="legacy-resume.pdf"))
    db.commit()

    preview = reconcile(db)
    assert preview["dry_run"] is True
    assert preview["unmanifested"] == ["legacy-resume.pdf"]
    assert (
        db.scalar(m.StorageManifest.__table__.select().where(m.StorageManifest.storage_key == "legacy-resume.pdf"))
        is None
    )

    applied = reconcile(db, apply=True)
    assert applied["registered"] == [{"key": "legacy-resume.pdf", "source_type": "RESUME"}]
    manifest = db.scalar(
        m.StorageManifest.__table__.select().where(m.StorageManifest.storage_key == "legacy-resume.pdf")
    )
    assert manifest is not None


def test_reconcile_reports_unknown_objects_without_claiming_them(db):
    storage.put("operator-review.bin", b"not linked to a record")
    result = reconcile(db, apply=True)
    assert "operator-review.bin" in result["orphaned"]
    assert result["registered"] == []
    assert (
        db.scalar(m.StorageManifest.__table__.select().where(m.StorageManifest.storage_key == "operator-review.bin"))
        is None
    )
