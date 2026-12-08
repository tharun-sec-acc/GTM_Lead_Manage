import logging
from datetime import datetime
from typing import Any
from uuid import uuid4

import httpx
from sqlalchemy.orm import Session

from app import google_workspace
from app.config import settings
from app.models import GoogleOAuthCredential

logger = logging.getLogger(__name__)


class BookingCalendarError(RuntimeError):
    pass


class GoogleCalendarProvider:
    @staticmethod
    def is_connected(session: Session) -> bool:
        cred = session.get(GoogleOAuthCredential, "organizer")
        return bool(cred and cred.refresh_token_encrypted)

    @staticmethod
    def get_busy_intervals(
        session: Session, start: datetime, end: datetime
    ) -> list[tuple[datetime, datetime]]:
        """Fetch busy intervals from Google Calendar FreeBusy API in UTC."""
        if not GoogleCalendarProvider.is_connected(session):
            raise RuntimeError("Google Calendar organizer account is not connected.")
        return google_workspace.freebusy(session, start, end)

    @staticmethod
    def create_calendar_event(
        session: Session,
        title: str,
        description: str,
        start_time: datetime,
        end_time: datetime,
        timezone_str: str,
        customer_name: str,
        customer_email: str,
        event_id: str | None = None,
    ) -> tuple[str, str, dict[str, Any]]:
        """
        Create primary Google Calendar event with Google Meet conferenceData and sendUpdates=all.
        Returns (event_id, google_meet_uri, raw_response).
        """
        token = google_workspace.google_access_token(session)

        # Format ISO string
        start_iso = (
            start_time.strftime("%Y-%m-%dT%H:%M:%S%z")
            if start_time.tzinfo
            else f"{start_time.isoformat()}Z"
        )
        end_iso = (
            end_time.strftime("%Y-%m-%dT%H:%M:%S%z")
            if end_time.tzinfo
            else f"{end_time.isoformat()}Z"
        )

        payload = {
            "summary": title,
            "description": description,
            "start": {
                "dateTime": start_iso,
                "timeZone": timezone_str,
            },
            "end": {
                "dateTime": end_iso,
                "timeZone": timezone_str,
            },
            "attendees": [
                {
                    "email": customer_email.strip(),
                    "displayName": customer_name.strip(),
                }
            ],
            "conferenceData": {
                "createRequest": {
                    "requestId": event_id or str(uuid4()),
                    "conferenceSolutionKey": {"type": "hangoutsMeet"},
                }
            },
        }

        events_url = "https://www.googleapis.com/calendar/v3/calendars/primary/events"
        if event_id:
            payload["id"] = event_id
        headers = {"Authorization": f"Bearer {token}"}
        try:
            with httpx.Client(timeout=20) as http:
                resp = http.post(
                    events_url, headers=headers, json=payload,
                    params={"conferenceDataVersion": 1, "sendUpdates": "all"},
                )
                if resp.status_code == 409 and event_id:
                    resp = http.get(f"{events_url}/{event_id}", headers=headers)
        except httpx.RequestError as exc:
            raise BookingCalendarError("Google Calendar did not respond. Retry this reservation.") from exc
        if resp.status_code in (200, 201):
            data = resp.json()
            meet_uri = data.get("hangoutLink")
            if not meet_uri:
                meet_uri = next((item.get("uri") for item in data.get("conferenceData", {}).get("entryPoints", [])
                                 if item.get("entryPointType") == "video"), None)
            if data.get("id") and meet_uri:
                return data["id"], meet_uri, data
            raise BookingCalendarError("Google Meet is still provisioning. Retry this reservation.")
        if settings.provider_simulation_active:
            code = f"{uuid4().hex[:3]}-{uuid4().hex[:4]}-{uuid4().hex[:3]}"
            return event_id or uuid4().hex, f"https://meet.google.com/{code}", {"mock": True}
        logger.warning("Google Calendar rejected event creation (HTTP %s).", resp.status_code)
        raise BookingCalendarError("Google Calendar could not create the event.")

    @staticmethod
    def update_calendar_event(
        session: Session,
        event_id: str,
        start_time: datetime,
        end_time: datetime,
        timezone_str: str,
        reason: str | None = None,
    ) -> dict[str, Any]:
        """Update Google Calendar event start/end times with sendUpdates=all."""
        token = google_workspace.google_access_token(session)

        start_iso = (
            start_time.strftime("%Y-%m-%dT%H:%M:%S%z")
            if start_time.tzinfo
            else f"{start_time.isoformat()}Z"
        )
        end_iso = (
            end_time.strftime("%Y-%m-%dT%H:%M:%S%z")
            if end_time.tzinfo
            else f"{end_time.isoformat()}Z"
        )

        payload: dict[str, Any] = {
            "start": {
                "dateTime": start_iso,
                "timeZone": timezone_str,
            },
            "end": {
                "dateTime": end_iso,
                "timeZone": timezone_str,
            },
        }

        url = f"https://www.googleapis.com/calendar/v3/calendars/primary/events/{event_id}?sendUpdates=all"
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

        with httpx.Client(timeout=20, follow_redirects=True) as http:
            resp = http.patch(url, headers=headers, json=payload)
            if resp.status_code in (200, 201):
                return resp.json()
            logger.warning(
                "Failed to update Google Calendar event %s: status %s",
                event_id,
                resp.status_code,
            )
            raise BookingCalendarError("Google Calendar could not reschedule the event.")

    @staticmethod
    def delete_calendar_event(session: Session, event_id: str) -> bool:
        """Delete Google Calendar event with sendUpdates=all."""
        token = google_workspace.google_access_token(session)
        url = f"https://www.googleapis.com/calendar/v3/calendars/primary/events/{event_id}?sendUpdates=all"
        headers = {"Authorization": f"Bearer {token}"}

        with httpx.Client(timeout=20, follow_redirects=True) as http:
            resp = http.delete(url, headers=headers)
            if resp.status_code in (200, 204, 410, 404):
                return True
            logger.warning(
                "Failed to delete Google Calendar event %s: status %s",
                event_id,
                resp.status_code,
            )
            raise BookingCalendarError("Google Calendar could not cancel the event.")
