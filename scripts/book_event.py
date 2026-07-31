#!/usr/bin/env python3
"""
book_event.py — Cloud-ready version
Reads service account from GOOGLE_SERVICE_ACCOUNT_JSON env var (JSON string)
or falls back to GOOGLE_CALENDAR_CREDENTIALS file path.
"""

import argparse, json, os, sys
from datetime import datetime, timedelta, timezone


def _get_credentials(scopes):
    """Get Google credentials from env var (JSON string) or file path."""
    from google.oauth2 import service_account

    json_str = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON")
    if json_str:
        info = json.loads(json_str)
        return service_account.Credentials.from_service_account_info(info, scopes=scopes)

    creds_path = os.environ.get("GOOGLE_CALENDAR_CREDENTIALS")
    if creds_path:
        return service_account.Credentials.from_service_account_file(creds_path, scopes=scopes)

    raise EnvironmentError("Set GOOGLE_SERVICE_ACCOUNT_JSON or GOOGLE_CALENDAR_CREDENTIALS")


def create_event(start_dt_str: str) -> dict:
    """Create a 30-min Consultation event starting at start_dt_str."""
    try:
        from googleapiclient.discovery import build
    except ImportError:
        print("google-api-python-client not installed.", file=sys.stderr)
        sys.exit(1)

    calendar_id = os.environ.get("CALENDAR_ID", "mikitutruong@gmail.com")
    scopes = ["https://www.googleapis.com/auth/calendar.events"]
    creds = _get_credentials(scopes)
    service = build("calendar", "v3", credentials=creds, cache_discovery=False)

    try:
        start_dt = datetime.fromisoformat(start_dt_str)
    except ValueError:
        start_dt = datetime.strptime(start_dt_str, "%Y-%m-%dT%H:%M:%S")

    end_dt = start_dt + timedelta(minutes=30)

    event_body = {
        "summary": "Consultation",
        "start": {"dateTime": start_dt.isoformat(), "timeZone": "America/Chicago"},
        "end": {"dateTime": end_dt.isoformat(), "timeZone": "America/Chicago"},
        "visibility": "default",
        "transparency": "opaque",
    }

    created = service.events().insert(calendarId=calendar_id, body=event_body).execute()
    return created


def build_vapi_response(tool_call_id: str, message: str = "Booked successfully.") -> dict:
    return {
        "results": [
            {
                "toolCallId": tool_call_id,
                "result": message,
            }
        ]
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Book a 30-min consultation on Google Calendar")
    parser.add_argument("--datetime", required=True, help="Start datetime ISO-8601")
    parser.add_argument("--tool-call-id", default="local-test")
    args = parser.parse_args()

    print(f"Creating event at {args.datetime}...", file=sys.stderr)
    event = create_event(args.datetime)
    print(f"Event created: {event.get('htmlLink')}", file=sys.stderr)

    response = build_vapi_response(args.tool_call_id)
    print(json.dumps(response, indent=2))
