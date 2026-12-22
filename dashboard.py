#!/usr/bin/env python3
"""Dashboard for chief.py: which models are picked, and why.

Usage: python3 dashboard.py [port]     then open http://localhost:8765

It only accepts connections from this computer, because it shows your prompts.
"""
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from chief import CHIEF, LOG, ROLES

PAGE = Path(__file__).with_name("dashboard.html")
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8765


def decisions():
    """Join each decision with its result, which is logged later under the same id."""
    entries = {}
    if LOG.exists():
        for line in LOG.read_text().splitlines():
            try:
                item = json.loads(line)
                entries.setdefault(item["id"], {}).update(item)
            except (ValueError, KeyError, TypeError):
                continue  # skip a damaged or half-written line
    return [e for e in entries.values() if "role" in e]


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        # Checking Host stops other websites from reading this page through the browser.
        if self.headers.get("Host") not in (f"localhost:{PORT}", f"127.0.0.1:{PORT}"):
            self.send_error(403)
        elif self.path == "/":
            self.reply(PAGE.read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/data":
            roles = {name: r["model"] for name, r in ROLES.items()}
            data = {"chief": CHIEF, "roles": roles, "decisions": decisions()}
            self.reply(json.dumps(data).encode(), "application/json")
        else:
            self.send_error(404)

    def reply(self, body, kind):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"Dashboard: http://localhost:{PORT}  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()
