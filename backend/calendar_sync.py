"""Provider-backed calendar event creation for authorized interview sessions."""

from datetime import datetime

from backend.oauth import access_token, request_json


def create_event(db, connection, title: str, description: str, start: datetime, end: datetime):
    token = access_token(db, connection)
    start_value = start.isoformat().replace("+00:00", "Z")
    end_value = end.isoformat().replace("+00:00", "Z")
    if connection.provider == "google_calendar":
        return request_json(
            "POST",
            "https://www.googleapis.com/calendar/v3/calendars/primary/events",
            headers={"Authorization": "Bearer " + token["access_token"]},
            json={
                "summary": title,
                "description": description,
                "start": {"dateTime": start_value},
                "end": {"dateTime": end_value},
            },
        )
    if connection.provider == "outlook_calendar":
        return request_json(
            "POST",
            "https://graph.microsoft.com/v1.0/me/events",
            headers={"Authorization": "Bearer " + token["access_token"]},
            json={
                "subject": title,
                "body": {"contentType": "text", "content": description},
                "start": {"dateTime": start_value, "timeZone": "UTC"},
                "end": {"dateTime": end_value, "timeZone": "UTC"},
            },
        )
    raise ValueError("Calendar provider is not configured")
