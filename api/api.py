#!/usr/bin/env python3
"""API for the local models, protected by tokens. Works with OpenAI-style clients.

Usage:
  python3 api/api.py token NAME     create a token (shown once)
  python3 api/api.py tokens         list tokens by name
  python3 api/api.py revoke NAME    stop a token working straight away
  python3 api/api.py serve          run the API on http://127.0.0.1:8790
"""
import hashlib
import hmac
import http.client
import json
import os
import queue
import re
import secrets
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PORT = int(os.environ.get("CHIEF_API_PORT", 8790))
OLLAMA = os.environ.get("CHIEF_API_OLLAMA", "127.0.0.1:11434")
FOLDER = Path(os.environ.get("CHIEF_API_DIR", Path.home() / ".config/chief-api"))
TOKENS = FOLDER / "tokens.json"  # holds a fingerprint of each token, never the token

# Only these models can be used. To offer another, add its Ollama name here.
MODELS = ["qwen3.6:35b-a3b", "gemma4:12b", "gemma4:e2b"]
# Only these settings are passed to Ollama. Anything else in a request is ignored.
SETTINGS = ["messages", "stream", "stream_options", "temperature", "top_p", "stop", "seed", "tools",
            "tool_choice", "response_format", "reasoning_effort", "presence_penalty", "frequency_penalty"]
MAX_TOKENS = 8192            # longest answer, including the model's thinking
MAX_BODY = 8 * 1024 * 1024   # largest request, in bytes
KEEP_ALIVE = float(os.environ.get("CHIEF_API_KEEP_ALIVE", 15))  # seconds between signs of life

working = threading.BoundedSemaphore(2)       # answers at once; the rest get "busy"
connections = threading.BoundedSemaphore(50)  # open connections at once


def load():
    try:
        return json.loads(TOKENS.read_text())
    except FileNotFoundError:
        return {}


def save(tokens):
    FOLDER.mkdir(mode=0o700, parents=True, exist_ok=True)
    new = TOKENS.with_suffix(".new")
    new.unlink(missing_ok=True)
    with os.fdopen(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as file:
        json.dump(tokens, file, indent=2)
    new.replace(TOKENS)


def fingerprint(token):
    return hashlib.sha256(token.encode()).hexdigest()


def owner(header):
    """The name of the token in an Authorization header, or None."""
    kind, _, token = (header or "").partition(" ")
    if kind.lower() != "bearer" or not token.strip():
        return None
    given, found = fingerprint(token.strip()), None
    for name, entry in load().items():
        if hmac.compare_digest(given, entry["sha256"]):
            found = name
    return found


class Problem(Exception):
    def __init__(self, status, message):
        self.status, self.message = status, message


def clean(body):
    """Turn a client's request into one that is safe to give to Ollama."""
    try:
        data = json.loads(body)
    except (ValueError, RecursionError):
        raise Problem(400, "The request is not valid JSON.")
    if not isinstance(data, dict):
        raise Problem(400, "The request must be a JSON object.")
    if data.get("model") not in MODELS:
        raise Problem(404, "Unknown model. Choose one of: " + ", ".join(MODELS))
    if not isinstance(data.get("messages"), list) or not data["messages"]:
        raise Problem(400, "messages must be a list with at least one message.")
    if not isinstance(data.get("stream") or False, bool):
        raise Problem(400, "stream must be true or false.")
    limit = data.get("max_completion_tokens") or data.get("max_tokens") or MAX_TOKENS
    if type(limit) is not int or limit < 1:
        raise Problem(400, "max_tokens must be a whole number above 0.")
    request = {key: data[key] for key in SETTINGS if data.get(key) is not None}
    return {**request, "model": data["model"], "max_tokens": min(limit, MAX_TOKENS)}


class Handler(BaseHTTPRequestHandler):
    server_version, sys_version = "api", ""
    timeout = 30  # seconds a client may stay silent
    name = model = "-"

    def do_GET(self):
        self.answer(self.models, "/v1/models")

    def do_POST(self):
        self.answer(self.chat, "/v1/chat/completions")

    def answer(self, action, path):
        self.status, started = 0, time.time()
        try:
            self.name = owner(self.headers.get("Authorization")) or "-"
            if self.name == "-":
                raise Problem(401, "Missing or wrong token. Send it as: Authorization: Bearer YOUR_TOKEN")
            if self.path.split("?")[0] != path:
                raise Problem(404, "Not found. This API has GET /v1/models and POST /v1/chat/completions.")
            action()
        except Problem as problem:
            self.reply({"error": {"message": problem.message, "type": "api_error", "code": problem.status}},
                       problem.status)
        except (ConnectionError, TimeoutError):
            self.status = self.status or 499  # the client left
        finally:
            # Prompts and answers are never logged.
            print(f"{self.command} {self.status} token={self.name} model={self.model} {time.time() - started:.1f}s",
                  flush=True)

    def models(self):
        self.reply({"object": "list", "data": [
            {"id": model, "object": "model", "created": 0, "owned_by": "local"} for model in MODELS]})

    def chat(self):
        length = self.headers.get("Content-Length", "")
        if not re.fullmatch(r"[0-9]{1,12}", length):
            raise Problem(411, "Send a Content-Length header.")
        if int(length) > MAX_BODY:
            raise Problem(413, f"The request is larger than {MAX_BODY // 1024 // 1024} MB.")
        request = clean(self.rfile.read(int(length)))
        self.model = request["model"]
        if not working.acquire(blocking=False):
            raise Problem(429, "The models are busy. Try again in a few seconds.")
        ollama = http.client.HTTPConnection(OLLAMA, timeout=900)
        line = None
        try:
            try:
                ollama.connect()
            except OSError:
                raise Problem(502, "The models are not running.")
            line = ollama.sock
            self.relay(ollama, request)
        finally:
            try:
                line and line.shutdown(2)  # also stops the model if the client left
            except OSError:
                pass
            ollama.close()
            working.release()

    def relay(self, ollama, request):
        """Pass the answer on. While a streamed one is slow to start, send signs of life
        so that nothing on the way gives up: a large model can take minutes to load."""
        parts = queue.Queue(maxsize=100)

        def fetch():
            try:
                ollama.request("POST", "/v1/chat/completions", json.dumps(request),
                               {"Content-Type": "application/json"})
                response = ollama.getresponse()
                parts.put(("status", response.status))
                if request.get("stream") and response.status == 200:
                    for line in response:
                        parts.put(("data", line), timeout=60)
                else:
                    parts.put(("data", response.read()))
                parts.put(("end", None), timeout=60)
            except queue.Full:
                pass
            except Exception as error:
                print(f"Ollama: {type(error).__name__}", flush=True)
                try:
                    parts.put(("failed", None), timeout=60)
                except queue.Full:
                    pass

        threading.Thread(target=fetch, daemon=True).start()
        stream = request.get("stream")
        status = 200
        while True:
            try:
                kind, value = parts.get(timeout=KEEP_ALIVE if stream else None)
            except queue.Empty:
                self.start("text/event-stream")
                self.wfile.write(b": waiting\n\n")
                continue
            if kind == "status":
                status = value
                if stream and status == 200:
                    self.start("text/event-stream")
            elif kind == "failed" or (kind == "data" and status >= 500):
                self.trouble(502, "The model could not answer. Try again.")
                return
            elif kind == "data" and status != 200:
                try:
                    message = json.loads(value)["error"]["message"]
                except (ValueError, KeyError, TypeError):
                    message = "The model did not accept this request."
                self.trouble(status, message)
                return
            elif kind == "data" and stream:
                self.wfile.write(value)
            elif kind == "data":
                self.send(value, "application/json")
            else:
                return

    def trouble(self, status, message):
        if not self.status:
            raise Problem(status, message)
        # The answer has already started, so the error has to go inside it.
        error = {"error": {"message": message, "type": "api_error", "code": status}}
        self.wfile.write(b"data: " + json.dumps(error).encode() + b"\n\n")

    def start(self, kind, status=200, length=None):
        if self.status:
            return
        self.status = status
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if length is not None:
            self.send_header("Content-Length", str(length))
        if status == 401:
            self.send_header("WWW-Authenticate", "Bearer")
        if status == 429:
            self.send_header("Retry-After", "5")
        self.end_headers()

    def send(self, body, kind, status=200):
        self.start(kind, status, len(body))
        self.wfile.write(body)

    def reply(self, data, status=200):
        try:
            self.send(json.dumps(data).encode(), "application/json", status)
        except (ConnectionError, TimeoutError):
            pass

    def log_message(self, *args):
        pass


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 50

    def process_request(self, request, address):
        if connections.acquire(blocking=False):
            super().process_request(request, address)
        else:
            self.shutdown_request(request)

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            connections.release()


def main():
    command, *rest = sys.argv[1:] or [""]
    tokens = load()
    if command == "serve" and not rest:
        print(f"API on http://127.0.0.1:{PORT}", flush=True)
        Server(("127.0.0.1", PORT), Handler).serve_forever()
    elif command == "token" and len(rest) == 1 and re.fullmatch(r"[A-Za-z0-9_.][A-Za-z0-9_.-]{0,39}", rest[0]):
        if rest[0] in tokens:
            sys.exit(f"There is already a token called {rest[0]}. Revoke it first, or use another name.")
        token = "chief_" + secrets.token_urlsafe(32)
        save({**tokens, rest[0]: {"sha256": fingerprint(token), "created": time.strftime("%Y-%m-%d")}})
        print(f"Token for {rest[0]} (save it now, it can't be shown again):\n\n{token}\n")
    elif command == "tokens" and not rest:
        for name, entry in tokens.items():
            print(f"{name}  created {entry['created']}")
        if not tokens:
            print("No tokens yet. Create one with: python3 api/api.py token NAME")
    elif command == "revoke" and len(rest) == 1:
        if not tokens.pop(rest[0], None):
            sys.exit(f"There is no token called {rest[0]}.")
        save(tokens)
        print(f"Revoked {rest[0]}. It no longer works.")
    else:
        sys.exit(__doc__.strip())


if __name__ == "__main__":
    main()
