import smtplib

from sqlalchemy import select

from backend import emailer
from backend import models as m
from scheduler.service import recover_leases


def message(db, user):
    contact = m.Contact(
        user_id=user["id"],
        name="Example Recruiter",
        company="Example",
        email="hr@example.com",
        source="Authorized test business contact",
        consent=True,
    )
    db.add(contact)
    db.flush()
    row = m.EmailMessage(
        user_id=user["id"],
        contact_id=contact.id,
        recipient=contact.email,
        subject="Test",
        body="Test message",
        authorized=True,
        status="QUEUED",
    )
    db.add(row)
    db.commit()
    return row


def test_smtp_success_records_acceptance_once(db, user, monkeypatch):
    class Client:
        calls = 0

        def send_message(self, mail):
            self.calls += 1
            assert mail["To"] == "hr@example.com"
            return {}

        def close(self):
            pass

    client = Client()
    monkeypatch.setattr(emailer, "smtp_client", lambda *_: client)
    row = message(db, user)
    emailer.deliver(db, row)
    assert row.status == "SENT" and row.sent_at and row.provider_id
    assert db.scalar(select(m.EmailEvent)).status == "SENT"
    emailer.deliver(db, row)
    assert client.calls == 1


def test_uncertain_send_requires_human_review(db, user, monkeypatch):
    class Client:
        def send_message(self, mail):
            raise smtplib.SMTPServerDisconnected("Disconnected after DATA")

        def close(self):
            pass

    monkeypatch.setattr(emailer, "smtp_client", lambda *_: Client())
    row = message(db, user)
    emailer.deliver(db, row)
    assert row.status == "ACTION_REQUIRED" and row.sent_at is None
    emailer.deliver(db, row)
    assert row.status == "ACTION_REQUIRED"


def test_interrupted_send_is_never_automatically_retried(db, user):
    from datetime import timedelta

    row = message(db, user)
    row.status = "SENDING"
    task = m.Task(
        user_id=user["id"],
        kind="email",
        target_id=row.id,
        status="RUNNING",
        attempts=1,
        lease_until=m.utcnow() - timedelta(minutes=2),
    )
    db.add(task)
    db.commit()
    recover_leases(db)
    assert task.status == "DEAD" and row.status == "ACTION_REQUIRED"


def test_contacts_without_authorization_cannot_receive_email(db, user, monkeypatch):
    import pytest

    row = message(db, user)
    db.get(m.Contact, row.contact_id).consent = False
    db.commit()
    with pytest.raises(ValueError, match="authorized"):
        emailer.deliver(db, row)


def test_stale_queued_snapshot_cannot_send_cancelled_message(db, user, monkeypatch):
    from sqlalchemy import update

    class Client:
        calls = 0

        def send_message(self, mail):
            self.calls += 1
            return {}

        def close(self):
            pass

    client = Client()
    monkeypatch.setattr(emailer, "smtp_client", lambda *_: client)
    row = message(db, user)
    db.execute(
        update(m.EmailMessage)
        .where(m.EmailMessage.id == row.id)
        .values(status="CANCELLED")
        .execution_options(synchronize_session=False)
    )
    db.commit()
    assert row.status == "QUEUED"  # Deliberately stale ORM state, like a competing delivery task.
    emailer.deliver(db, row)
    assert client.calls == 0


def test_cancellation_rechecks_claimed_message_state(db, user):
    import pytest
    from fastapi import HTTPException
    from sqlalchemy import update

    from backend.api.outreach import cancel_email

    row = message(db, user)
    db.execute(
        update(m.EmailMessage)
        .where(m.EmailMessage.id == row.id)
        .values(status="SENDING")
        .execution_options(synchronize_session=False)
    )
    db.commit()
    assert row.status == "QUEUED"
    with pytest.raises(HTTPException) as error:
        cancel_email(row.id, user=db.get(m.User, user["id"]), db=db)
    assert error.value.status_code == 409
    assert row.status == "SENDING"


def test_discovery_drafts_are_opt_in_idempotent_and_never_authorized(client, db, role, job_payload, user):
    from backend.outreach_drafts import draft_for_match

    job_id = client.post("/api/jobs/import", json=job_payload).json()["id"]
    contact = m.Contact(
        user_id=user["id"],
        name="Hiring team",
        company=job_payload["company"],
        email="careers@example.com",
        source=job_payload["url"],
        consent=False,
    )
    template = m.EmailTemplate(
        user_id=user["id"],
        name="Introduction",
        subject="Interest in {{job_title}}",
        body="Hello {{recruiter_name}}, I am {{candidate_name}}. {{job_url}}",
    )
    db.add_all([contact, template])
    db.commit()
    stored_role, job = db.get(m.Role, role["id"]), db.get(m.Job, job_id)
    assert draft_for_match(db, stored_role, job) == 0
    stored_role.config = {
        **stored_role.config,
        "email_enabled": True,
        "email_template_id": template.id,
        "email_provider": "gmail",
        "daily_email_draft_limit": 0,
    }
    assert draft_for_match(db, stored_role, job) == 0
    stored_role.config = {**stored_role.config, "daily_email_draft_limit": 2}
    assert draft_for_match(db, stored_role, job) == 1
    db.commit()
    assert draft_for_match(db, stored_role, job) == 0
    draft = db.scalar(select(m.EmailMessage))
    assert draft.status == "DRAFT" and draft.authorized is False and draft.sent_at is None
    assert draft.provider == "gmail" and job.title in draft.subject and user["name"] in draft.body
    assert db.scalar(select(m.Task).where(m.Task.kind == "email")) is None


def test_role_cannot_enable_drafts_without_template(client, user):
    response = client.post("/api/roles", json={"name": "Draft role", "config": {"email_enabled": True}})
    assert response.status_code == 422
