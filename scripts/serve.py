#!/usr/bin/env python3
"""
serve.py — Cloud-ready HTTP server exposing VAPI tool webhooks.

Endpoints:
  POST /get-availability   — returns natural-language availability
  POST /book-event         — books a 30-min Consultation event
  GET  /health             — health check for cloud platforms

Uses PORT env var (required by Railway/Render/Cloud Run).
"""

import json, os, sys

# Add scripts directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from http.server import BaseHTTPRequestHandler, HTTPServer
from get_availability import get_busy_blocks, availability_from_busy, build_vapi_response as avail_response
from book_event import create_event, build_vapi_response as book_response


class VAPIHandler(BaseHTTPRequestHandler):
    def _read_json(self):
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length)
        return json.loads(raw) if raw else {}

    def _send_json(self, payload, status=200):
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            self._send_json({"status": "ok", "service": "vapi-receptionist"})
        else:
            self._send_json({"error": "not found"}, 404)

    def do_POST(self):
        try:
            body = self._read_json()
            tool_calls = body.get("message", {}).get("toolCalls", [])
            tool_call_id = tool_calls[0]["id"] if tool_calls else "unknown"
            args = tool_calls[0]["function"]["arguments"] if tool_calls else {}

            if self.path == "/get-availability":
                date = args.get("date", "")
                print(f"[get-availability] date={date}")
                busy = get_busy_blocks(date)
                availability = availability_from_busy(busy, date)
                self._send_json(avail_response(tool_call_id, availability))

            elif self.path == "/book-event":
                dt = args.get("date", args.get("datetime", ""))
                print(f"[book-event] datetime={dt}")
                create_event(dt)
                self._send_json(book_response(tool_call_id))

            else:
                self._send_json({"error": "unknown path"}, 404)

        except Exception as e:
            print(f"[ERROR] {e}", file=sys.stderr)
            self._send_json({"error": str(e)}, 500)

    def log_message(self, fmt, *args):
        # Print logs for cloud monitoring
        print(fmt % args)


def main():
    port = int(os.environ.get("PORT", 8080))
    print(f"VAPI tool server listening on :{port}")
    HTTPServer(("", port), VAPIHandler).serve_forever()


if __name__ == "__main__":
    main()
