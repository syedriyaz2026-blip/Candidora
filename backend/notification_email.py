import smtplib
import ssl
from email.message import EmailMessage

from backend.config import settings


def deliver(recipient: str, subject: str, body: str) -> None:
    config = settings()
    if not config.smtp_host or not config.smtp_from:
        raise ValueError("SMTP notification delivery is not configured")
    message = EmailMessage()
    message["Subject"], message["From"], message["To"] = subject, config.smtp_from, recipient
    message.set_content(body)
    client = smtplib.SMTP(config.smtp_host, config.smtp_port, timeout=20)
    try:
        client.ehlo()
        if config.smtp_tls:
            client.starttls(context=ssl.create_default_context())
            client.ehlo()
        client.send_message(message)
    finally:
        client.quit()
