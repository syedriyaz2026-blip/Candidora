"""Provider-neutral SMS and push delivery adapters.

The application owns retries and durable delivery state. Providers only need
to expose an HTTPS JSON endpoint that returns a provider message identifier.
This keeps local development deterministic while allowing a real provider to
be configured without moving secrets into user-editable settings.
"""

from dataclasses import dataclass

import httpx

from backend.config import settings


class NotificationProviderUnavailable(ValueError):
    """Raised when a requested external notification channel is not configured."""


@dataclass(frozen=True)
class DeliveryReceipt:
    provider_id: str | None
    response_code: int
    metadata: dict


def _deliver(url: str, token: str, payload: dict, provider: str) -> DeliveryReceipt:
    if not url or not token:
        raise NotificationProviderUnavailable(f"{provider} notification delivery is not configured")
    try:
        with httpx.Client(timeout=20, follow_redirects=False, trust_env=False) as client:
            response = client.post(
                url,
                json=payload,
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            )
            response.raise_for_status()
    except httpx.HTTPError as exc:
        raise ValueError(f"{provider} notification provider request failed") from exc
    try:
        body = response.json()
    except ValueError:
        body = {}
    provider_id = body.get("id") or body.get("message_id") or body.get("messageId")
    return DeliveryReceipt(
        provider_id=str(provider_id) if provider_id else None,
        response_code=response.status_code,
        metadata={"provider": provider, "response": body},
    )


def deliver_sms(destination: str, body: str) -> DeliveryReceipt:
    config = settings()
    return _deliver(
        config.sms_api_url,
        config.sms_api_token,
        {"to": destination, "message": body},
        config.sms_provider or "sms",
    )


def deliver_push(endpoint: str, title: str, body: str, data: dict | None = None) -> DeliveryReceipt:
    config = settings()
    return _deliver(
        config.push_api_url,
        config.push_api_token,
        {"to": endpoint, "title": title, "body": body, "data": data or {}},
        config.push_provider or "push",
    )
