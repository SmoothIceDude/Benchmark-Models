#!/usr/bin/env python3
"""Chief of staff: a small model reads each request and picks the model to answer it.

Usage:
  python3 chief.py "your question"          let the chief choose
  python3 chief.py --role complex "..."     choose the role yourself
  python3 chief.py --route-only "..."       show the choice without answering
  python3 chief.py                          chat (type /exit to leave)
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

URL = "http://localhost:11434/api/chat"

# Every decision is saved here for dashboard.py. It contains your prompts, so it
# is kept outside the project folder. Delete the file to clear the history.
LOG = Path.home() / ".local/share/chief/decisions.jsonl"

# To swap a model, change its name here.
CHIEF = "granite4.2:3b"
ROLES = {
    "fast": {"model": "gemma4:e2b", "think": False},
    "simple": {"model": "gemma4:12b", "think": False},
    "complex": {"model": "qwen3.6:35b-a3b", "think": True},
}
CONTEXT = 8192

CHIEF_PROMPT = """You are a chief of staff. Do not answer the request. Decide who should handle it:

fast: greetings, quick facts, definitions, unit conversions, one-line answers.
simple: everyday tasks with clear steps, such as writing an email, summarizing, rewriting, translating, or a short explanation.
complex: writing or debugging code, math, multi-step reasoning, planning, detailed analysis, or anything where a mistake would be costly.

If you are unsure between two, choose the more capable one (complex over simple, simple over fast).
First write the reason: a sentence of 5 to 12 words that names the topic of the request and says why it suits the role. Then give the role.

Examples of the right role:
"What is the capital of Peru?" -> fast
"Write a thank-you note to my landlord" -> simple
"Explain how rainbows form in a paragraph" -> simple
"Why does this Python function return None?" -> complex
"""
SCHEMA = {
    "type": "object",
    "properties": {
        "reason": {"type": "string", "minLength": 15},
        "role": {"type": "string", "enum": list(ROLES)},
    },
    "required": ["reason", "role"],
}


def log(entry):
    """Add one line to the log. Only this user can read the file."""
    LOG.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(LOG, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(fd, "a") as f:
        f.write(json.dumps(entry) + "\n")


def call(body):
    request = urllib.request.Request(
        URL, json.dumps(body).encode(), {"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(request) as response:
            for line in response:
                part = json.loads(line)
                if "error" in part:
                    sys.exit(f"Ollama error: {part['error']}")
                yield part
    except urllib.error.HTTPError as e:
        sys.exit(f"Ollama error: {e.read().decode()}")
    except urllib.error.URLError:
        sys.exit("Can't reach Ollama. Is it running? Try: ollama serve")


def choose(messages):
    """Return (role, reason). Falls back to complex if the chief's reply is unusable."""
    recent = "\n".join(f"{m['role']}: {m['content'][:1500]}" for m in messages[-3:])
    reply = next(call({
        "model": CHIEF,
        "messages": [
            {"role": "system", "content": CHIEF_PROMPT},
            {"role": "user", "content": f"Conversation:\n{recent}\n\nWho should handle the last user message?"},
        ],
        "format": SCHEMA,
        "think": False,
        "stream": False,
        "keep_alive": "30m",
        "options": {"temperature": 0, "num_ctx": 4096, "num_predict": 200},
    }))
    try:
        choice = json.loads(reply["message"]["content"])
        if choice["role"] in ROLES:
            return choice["role"], str(choice["reason"])
    except (ValueError, KeyError, TypeError):
        pass
    return "complex", "The chief's reply was unusable, so this went to the most capable model."


def answer(role, messages, entry_id):
    settings = ROLES[role]
    text, thinking = "", False
    for part in call({
        "model": settings["model"],
        "messages": messages,
        "think": settings["think"],
        "stream": True,
        "options": {"num_ctx": CONTEXT},
    }):
        message = part.get("message", {})
        if message.get("thinking") and not thinking:
            thinking = True
            print("[thinking...]", file=sys.stderr, flush=True)
        chunk = message.get("content", "")
        text += chunk
        print(chunk, end="", flush=True)
        if part.get("done"):
            rate = part.get("eval_count", 0) / max(part.get("eval_duration", 0) / 1e9, 1e-9)
            load = part.get("load_duration", 0) / 1e9
            total = part.get("total_duration", 0) / 1e9
            print(f"\n[{rate:.1f} tokens/s, {total:.1f}s total, {load:.1f}s loading]", file=sys.stderr)
            log({"id": entry_id, "tokens_per_s": round(rate, 1), "total_s": round(total, 2), "load_s": round(load, 2)})
            if part.get("done_reason") == "length":
                print("[cut off: ran out of context, raise CONTEXT in chief.py]", file=sys.stderr)
    return text


def handle(messages, role, route_only=False):
    start = time.time()
    if role:
        reason, picked_by, chief_s = "You chose this role.", "you", None
        print(f"[{role} -> {ROLES[role]['model']}]", file=sys.stderr)
    else:
        role, reason = choose(messages)
        picked_by, chief_s = "chief", round(time.time() - start, 2)
        print(f"[chief chose {role} -> {ROLES[role]['model']} in {chief_s:.1f}s: {reason}]", file=sys.stderr)
    entry_id = uuid.uuid4().hex
    log({
        "id": entry_id, "time": start, "request": messages[-1]["content"][:500],
        "role": role, "model": ROLES[role]["model"], "reason": reason,
        "picked_by": picked_by, "chief_s": chief_s, "route_only": route_only,
    })
    return "" if route_only else answer(role, messages, entry_id)


def main():
    parser = argparse.ArgumentParser(description="Send a request to the right local model.")
    parser.add_argument("request", nargs="*")
    parser.add_argument("--role", choices=list(ROLES), help="skip the chief and use this role")
    parser.add_argument("--route-only", action="store_true", help="show the choice without answering")
    args = parser.parse_args()

    if args.request:
        handle([{"role": "user", "content": " ".join(args.request)}], args.role, args.route_only)
        return

    messages = []
    while True:
        try:
            text = input("\nyou> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if text == "/exit":
            return
        if text:
            messages.append({"role": "user", "content": text})
            reply = handle(messages, args.role, args.route_only)
            if reply:
                messages.append({"role": "assistant", "content": reply})


if __name__ == "__main__":
    main()
