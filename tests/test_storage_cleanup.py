from backend import models as m
from backend import storage_cleanup


def test_cleanup_is_durable_and_retries_after_storage_failure(db, monkeypatch):
    row = storage_cleanup.enqueue(db, "private/missing.bin", "resume_deleted")
    db.commit()

    def fail(_key):
        raise OSError("temporary storage outage")

    monkeypatch.setattr("backend.storage.remove", fail)
    assert storage_cleanup.process(db, row.id) is False
    db.refresh(row)
    assert row.status == "RETRY"
    assert row.attempts == 1
    assert row.error == "OSError"


def test_cleanup_is_idempotent_for_duplicate_storage_keys(db):
    first = storage_cleanup.enqueue(db, "private/duplicate.bin", "resume_deleted")
    second = storage_cleanup.enqueue(db, "private/duplicate.bin", "account_deleted")
    assert first.id == second.id
    db.commit()
    assert db.query(m.StorageCleanup).filter_by(storage_key="private/duplicate.bin").count() == 1


def test_cleanup_retries_when_storage_delete_cannot_be_verified(db, monkeypatch):
    row = storage_cleanup.enqueue(db, "private/stuck.bin", "resume_deleted")
    db.commit()
    monkeypatch.setattr("backend.storage.remove", lambda _key: None)
    monkeypatch.setattr("backend.storage.exists", lambda _key: True)
    assert storage_cleanup.process(db, row.id) is False
    db.refresh(row)
    assert row.status == "RETRY"
    assert row.error == "OSError"
