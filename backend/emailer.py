import json
import re
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import make_msgid

from sqlalchemy import select, update

from backend import models as m
from backend.config import settings
from backend.security import decrypt

VARIABLES = {"candidate_name", "company", "job_title", "job_url", "skills", "experience", "recruiter_name", "role_name"}


def render(template, values):
    unknown = set(re.findall(r"{{\s*(\w+)\s*}}", template)) - VARIABLES
    if unknown:
        raise ValueError("Unknown template variables: " + ", ".join(sorted(unknown)))
    return re.sub(r"{{\s*(\w+)\s*}}", lambda match: str(values.get(match.group(1), "")), template)


def smtp_client(db, user_id):
    config = settings()
    if not config.smtp_host or not config.smtp_from:
        raise ValueError("An administrator must configure SMTP_HOST and SMTP_FROM")
    connection = db.scalar(select(m.Connection).where(m.Connection.user_id == user_id, m.Connection.provider == "smtp"))
    if not connection:
        raise ValueError("Save an SMTP connection first")
    credentials = json.loads(decrypt(connection.encrypted_secret))
    client = smtplib.SMTP(config.smtp_host, config.smtp_port, timeout=20)
    try:
        client.ehlo()
        if config.smtp_tls:
            client.starttls(context=ssl.create_default_context())
            client.ehlo()
        elif config.app_env == "production":
            raise ValueError("Production SMTP requires TLS")
        client.login(credentials["username"], credentials["password"])
        return client
    except Exception:
        client.close()
        raise


def deliver(db, message):
    if not message.authorized:
        raise ValueError("Message requires explicit send authorization")
    if message.status not in {"QUEUED", "SCHEDULED"}:
        return
    contact = db.get(m.Contact, message.contact_id) if message.contact_id else None
    if not contact or not contact.consent or contact.email != message.recipient:
        raise ValueError("Contact must have an authorized business email matching the draft")
    # Connect before marking SENDING: connect/auth failures are safe to retry.
    if message.provider == "smtp":
        client = smtp_client(db, message.user_id)
    else:
        from backend.oauth import OAuthMailClient

        connection = db.scalar(
            select(m.Connection).where(
                m.Connection.user_id == message.user_id, m.Connection.provider == message.provider
            )
        )
        if not connection:
            raise ValueError("Reconnect the email provider before sending")
        client = OAuthMailClient(db, connection)
    mail = EmailMessage()
    mail["Subject"], mail["From"], mail["To"] = (
        message.subject,
        getattr(client, "sender", settings().smtp_from),
        message.recipient,
    )
    mail["Message-ID"] = make_msgid()
    mail.set_content(message.body)
    # Compare-and-set protects against duplicate outbox records and stale ORM snapshots.
    claimed = db.execute(
        update(m.EmailMessage)
        .where(
            m.EmailMessage.id == message.id,
            m.EmailMessage.status.in_(["QUEUED", "SCHEDULED"]),
            m.EmailMessage.authorized.is_(True),
        )
        .values(status="SENDING", provider_id=str(mail["Message-ID"]))
    )
    db.commit()
    if not claimed.rowcount:
        client.close()
        return
    db.refresh(message)
    try:
        refused = client.send_message(mail)
        if refused:
            raise smtplib.SMTPException("Recipient was refused")
        message.status, message.sent_at = "SENT", m.utcnow()
        message.provider_id = getattr(client, "receipt", None) or message.provider_id
        contact.contacted = True
        db.add(
            m.EmailEvent(
                user_id=message.user_id,
                email_id=message.id,
                status="SENT",
                detail="Email provider accepted message; delivery and opening are not verified.",
            )
        )
    except Exception:
        # An interrupted SMTP exchange can be ambiguous. Never automatically resend it.
        message.status, message.error = (
            "ACTION_REQUIRED",
            "Provider result is uncertain. Check Sent mail before retrying.",
        )
        db.add(
            m.Notification(
                user_id=message.user_id,
                title="Check an email delivery",
                body=message.error,
                category="action",
                href="/emails",
            )
        )
    finally:
        client.close()
        db.commit()
