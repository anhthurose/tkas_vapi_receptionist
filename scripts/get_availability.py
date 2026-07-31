#!/usr/bin/env python3
"""
get_availability.py — Cloud-ready version
Reads service account from GOOGLE_SERVICE_ACCOUNT_JSON env var (JSON string)
or falls back to GOOGLE_CALENDAR_CREDENTIALS file path.
"""

import argparse, json, os, sys, tempfile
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


def get_busy_blocks(date_str: str) -> list[dict]:
    """Query Google Calendar free/busy for the given date (whole day, UTC)."""
    try:
        from googleapiclient.discovery import build
    except ImportError:
        print("google-api-python-client not installed.", file=sys.stderr)
        sys.exit(1)

    calendar_id = os.environ.get("CALENDAR_ID", "mikitutruong@gmail.com")
    scopes = ["https://www.googleapis.com/auth/calendar.readonly"]
    creds = _get_credentials(scopes)
    service = build("calendar", "v3", credentials=creds, cache_discovery=False)

    day = datetime.strptime(date_str, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    time_min = day.isoformat()
    time_max = (day + timedelta(days=1)).isoformat()

    body = {
        "timeMin": time_min,
        "timeMax": time_max,
        "items": [{"id": calendar_id}],
    }
    result = service.freebusy().query(body=body).execute()
    busy = result.get("calendars", {}).get(calendar_id, {}).get("busy", [])
    return busy


def availability_from_busy(busy: list[dict], date_str: str) -> str:
    """Call OpenAI to convert busy blocks into natural-language availability."""
    import openai

    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise EnvironmentError("OPENAI_API_KEY not set")

    client = openai.OpenAI(api_key=api_key)
    busy_json = json.dumps(busy)

    response = client.chat.completions.create(
        model="gpt-4o-mini",
        response_format={"type": "json_object"},
        messages=[
            {
                "role": "system",
                "content": "You are a helpful, intelligent booking assistant.",
            },
            {
                "role": "user",
                "content": (
                    "Your task is to take as input a bunch of busy information, and output an availability "
                    "in natural language under the string \"availabilityTimes\".\n\n"
                    "Return your answer in JSON using this format:\n\n"
                    "{\"availabilityTimes\":\"This is a string containing free info, like Free between 12:30pm-2:00pm.\"}\n\n"
                    "Your hours of operation are 9:00am-5:00pm. Do not return anything but the JSON string."
                ),
            },
            {
                "role": "user",
                "content": f"Busy:\n\n{busy_json}",
            },
        ],
        max_tokens=2048,
        temperature=1,
    )

    content = response.choices[0].message.content
    parsed = json.loads(content)
    return parsed.get("availabilityTimes", content)


def build_vapi_response(tool_call_id: str, availability: str) -> dict:
    return {
        "results": [
            {
                "toolCallId": tool_call_id,
                "result": availability,
            }
        ]
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Get calendar availability for a date")
    parser.add_argument("--date", required=True, help="Date in YYYY-MM-DD format")
    parser.add_argument("--tool-call-id", default="local-test")
    args = parser.parse_args()

    print(f"Querying free/busy for {args.date}...", file=sys.stderr)
    busy = get_busy_blocks(args.date)
    print(f"Busy blocks: {busy}", file=sys.stderr)

    availability = availability_from_busy(busy, args.date)
    print(f"Availability: {availability}", file=sys.stderr)

    response = build_vapi_response(args.tool_call_id, availability)
    print(json.dumps(response, indent=2))
