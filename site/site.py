#!/usr/bin/env python3
"""Public chat page for the local model. Anyone who can reach it can use it.

It has no access to saved chats or Kanboard. Conversations stay in the visitor's
browser tab and are never saved or logged here.

Usage: python3 site/site.py      then open http://127.0.0.1:8791
"""
import http.client
import ipaddress
import json
import os
import queue
import re
import threading
import time
from collections import defaultdict, deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PORT = int(os.environ.get("SITE_PORT", 8791))
OLLAMA = os.environ.get("SITE_OLLAMA", "127.0.0.1:11434")
PAGE = Path(__file__).with_name("index.html")

MODEL = "qwen3.6:35b-a3b"
SYSTEM = """You are a capable, knowledgeable AI assistant on the website of Fein Industries, an AI and robot development site. Help with any topic: engineering, robotics, AI, programming, math, science, writing, computer problems and everyday questions.
Answer the question directly and fully from your own knowledge. For hard questions, work through the problem and give specifics such as steps, numbers, formulas or code. If a detail is missing, state a sensible assumption and answer anyway. Do not refuse or send people elsewhere just because a question is technical or complex. If you are unsure of one part, say which part and still answer the rest. Keep simple answers short.
If asked what Fein Industries is or does, say it is an AI and robot development site. You don't know anything more about the business, such as its products, prices, staff or contact details. If asked for those, say you don't have them and never make them up.
Write math in plain text, such as d = sqrt(x^2 + y^2). Never use LaTeX or tables, because the page can't show them.
You cannot browse the internet, open files or take actions."""

PER_MINUTE = int(os.environ.get("SITE_PER_MINUTE", 6))    # questions per visitor
PER_DAY = int(os.environ.get("SITE_PER_DAY", 60))         # questions per visitor
ALL_PER_DAY = int(os.environ.get("SITE_ALL_PER_DAY", 1000))  # questions from everyone
MAX_ANSWER = 2500       # tokens
MAX_THINKING = 8000     # tokens, thinking and answer together, when it thinks first
MAX_MESSAGE = 4000      # characters in one question
MAX_HISTORY = 24000     # characters of conversation given to the model
MAX_BODY = 256 * 1024   # bytes
MAX_SECONDS = 300       # longest time one answer may take
KEEP_ALIVE = 10         # seconds between signs of life while the model loads

working = threading.BoundedSemaphore(1)       # one answer at a time
waiting = threading.BoundedSemaphore(5)       # that one, and up to four in line
connections = threading.BoundedSemaphore(60)  # open connections at once


class Problem(Exception):
    def __init__(self, status, message):
        self.status, self.message = status, message


class Limits:
    """Counts questions in memory. Nothing about visitors is written down."""

    def __init__(self):
        self.lock, self.visitors, self.everyone = threading.Lock(), defaultdict(deque), deque()

    def check(self, visitor):
        now = time.monotonic()
        with self.lock:
            for key in [k for k, times in self.visitors.items() if times[-1] < now - 86400]:
                del self.visitors[key]
            while self.everyone and self.everyone[0] < now - 86400:
                self.everyone.popleft()
            times = self.visitors.get(visitor, deque())
            while times and times[0] < now - 86400:
                times.popleft()
            if len(times) >= PER_DAY or len(self.everyone) >= ALL_PER_DAY:
                raise Problem(429, "That's the limit for today. Please come back tomorrow.")
            if sum(t > now - 60 for t in times) >= PER_MINUTE:
                raise Problem(429, "You're sending messages quickly. Please wait a minute.")
            times.append(now)
            self.visitors[visitor] = times
            self.everyone.append(now)


limits = Limits()


def visitor(headers):
    """Cloudflare sets this header itself, so visitors can't fake it through the tunnel."""
    try:
        address = ipaddress.ip_address(headers.get("CF-Connecting-IP", "").strip())
    except ValueError:
        return "local"
    # One home usually has a whole /64 of IPv6 addresses.
    return str(ipaddress.ip_network((address, 64), strict=False)) if address.version == 6 else str(address)


def clean(body):
    """Return the conversation to give to the model, and whether to think first. Nothing else is used."""
    try:
        data = json.loads(body)
        messages, think = data["messages"], data.get("think") is True
        talk = [{"role": m["role"], "content": m["content"]} for m in messages]
        if not all(m["role"] in ("user", "assistant") and isinstance(m["content"], str) for m in talk):
            raise ValueError
        if talk[-1]["role"] != "user" or not talk[-1]["content"].strip():
            raise ValueError
    except (ValueError, KeyError, TypeError, IndexError, RecursionError):
        raise Problem(400, "Bad request.")
    if len(talk[-1]["content"]) > MAX_MESSAGE:
        raise Problem(413, f"Please keep messages under {MAX_MESSAGE} characters.")
    kept, size = [], 0
    for message in reversed(talk):  # the newest messages matter most
        size += len(message["content"])
        if size > MAX_HISTORY:
            break
        kept.insert(0, message)
    while kept[0]["role"] != "user":
        kept.pop(0)
    return [{"role": "system", "content": SYSTEM}, *kept], think


class Handler(BaseHTTPRequestHandler):
    server_version, sys_version = "site", ""
    timeout = 30  # seconds a visitor may stay silent
    started = False

    def do_GET(self):
        if self.path.split("?")[0] != "/":
            return self.reply({"error": "Not found."}, 404)
        self.send(PAGE.read_bytes(), "text/html; charset=utf-8")

    do_HEAD = do_GET

    def do_POST(self):
        begun, result = time.time(), "ok"
        try:
            if self.path != "/api/chat":
                raise Problem(404, "Not found.")
            # Asking for JSON also stops other websites from using this through a visitor's browser.
            if self.headers.get_content_type() != "application/json":
                raise Problem(415, "Bad request.")
            length = self.headers.get("Content-Length", "")
            if not re.fullmatch(r"[0-9]{1,9}", length):
                raise Problem(411, "Bad request.")
            if int(length) > MAX_BODY:
                raise Problem(413, "This chat is too long. Please start a new one.")
            messages, think = clean(self.rfile.read(int(length)))
            if not waiting.acquire(blocking=False):
                raise Problem(503, "It's busy right now. Please try again in a minute.")
            try:
                limits.check(visitor(self.headers))
                self.chat(messages, think)
            finally:
                waiting.release()
        except Problem as problem:
            result = problem.status
            try:
                if self.started:
                    self.event(error=problem.message)
                else:
                    self.reply({"error": problem.message}, problem.status)
            except OSError:
                pass
        except OSError:
            result = "left"
        finally:
            # Never log what was said or who said it.
            print(f"chat {result} {time.time() - begun:.1f}s", flush=True)

    def chat(self, messages, think):
        self.head("text/event-stream")
        self.started = True
        self.event(waiting=True)
        deadline = time.monotonic() + MAX_SECONDS
        while not working.acquire(timeout=KEEP_ALIVE):
            if time.monotonic() > deadline:
                raise Problem(503, "It's busy right now. Please try again in a minute.")
            self.event(waiting=True)
        ollama = http.client.HTTPConnection(OLLAMA, timeout=MAX_SECONDS)
        line = None
        try:
            try:
                ollama.connect()
            except OSError:
                raise Problem(502, "The model is offline right now. Please try again later.")
            line = ollama.sock
            self.relay(ollama, messages, think)
        finally:
            try:
                line and line.shutdown(2)  # also stops the model if the visitor left
            except OSError:
                pass
            ollama.close()
            working.release()

    def relay(self, ollama, messages, think):
        parts, gone = queue.Queue(), threading.Event()
        body = {"model": MODEL, "messages": messages, "think": think, "stream": True, "keep_alive": "10m",
                "options": {"num_ctx": 16384, "num_predict": MAX_THINKING if think else MAX_ANSWER}}

        def fetch():
            try:
                ollama.request("POST", "/api/chat", json.dumps(body), {"Content-Type": "application/json"})
                response = ollama.getresponse()
                for raw in response:
                    parts.put(json.loads(raw))
                    if gone.is_set():
                        return
                parts.put({"error": "ended"})
            except Exception as error:
                parts.put({"error": type(error).__name__})

        threading.Thread(target=fetch, daemon=True).start()
        deadline, told = time.monotonic() + MAX_SECONDS, 0
        try:
            while True:
                if time.monotonic() > deadline:
                    raise Problem(504, "That took too long. Please try again.")
                try:
                    part = parts.get(timeout=KEEP_ALIVE)
                except queue.Empty:
                    self.event(waiting=True)
                    continue
                if "error" in part:
                    print(f"Ollama: {str(part['error'])[:200]}", flush=True)
                    raise Problem(502, "The model could not answer. Please try again.")
                if part.get("message", {}).get("thinking") and time.monotonic() - told > 1:
                    told = time.monotonic()
                    self.event(thinking=True)
                if part.get("message", {}).get("content"):
                    self.event(text=part["message"]["content"])
                if part.get("done"):
                    self.event(done=True, cut_off=part.get("done_reason") == "length")
                    return
        finally:
            gone.set()

    def event(self, **data):
        self.wfile.write(b"data: " + json.dumps(data).encode() + b"\n\n")
        self.wfile.flush()

    def head(self, kind, status=200, length=None):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                         "connect-src 'self'; img-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
        if length is not None:
            self.send_header("Content-Length", str(length))
        self.end_headers()

    def send(self, body, kind, status=200):
        self.head(kind, status, len(body))
        if self.command != "HEAD":
            self.wfile.write(body)

    def reply(self, data, status=200):
        self.send(json.dumps(data).encode(), "application/json", status)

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

    def handle_error(self, request, address):
        pass  # visitors closing the page early is normal


if __name__ == "__main__":
    print(f"Public chat on http://127.0.0.1:{PORT}", flush=True)
    Server(("127.0.0.1", PORT), Handler).serve_forever()
