#!/usr/bin/env python3
"""Create the Benchmark-Models board and its first tickets in Kanboard.

Usage: python3 kanboard_setup.py [address]     default: http://localhost:8080

It asks for the API token shown in Kanboard under Settings > API.
Running it again is safe: it stops if the board already exists.
"""
import base64
import getpass
import json
import os
import sys
import urllib.error
import urllib.request

ADDRESS = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8080").rstrip("/")
BOARD = "Benchmark-Models"
COLUMNS = ["Backlog", "Ready", "In progress", "Testing", "Validate", "Done"]

# (priority, column, title, description). Priority 1 is the most urgent.
TICKETS = [
    (1, "Ready", "Restart and switch Ollama to CUDA 12",
     "Done when a model answers on the graphics card without crashing. Steps are in the README."),
    (1, "Ready", "Update the BIOS and check for more crashes",
     "Choose Intel Default Settings. Done after a few days with no new crashes. If they continue, contact Intel about the warranty."),
    (2, "Testing", "Chief of staff picks the model",
     "Test chief.py with all three roles: fast, simple and complex. Done when each one answers."),
    (3, "Testing", "Dashboard shows picks and reasons",
     "Run dashboard.py. Done when real requests appear with a role, reason and speed."),
    (4, "Backlog", "Coding agent: write code from the terminal",
     "Try: ollama launch claude --model qwen3.6:35b-a3b"),
    (4, "Backlog", "Coding agent: run the tests",
     "Failed tests go back to the coder."),
    (4, "Backlog", "Coding agent: bug review by a second model",
     "Use a different model from the one that wrote the code."),
    (4, "Backlog", "Coding agent: cross-examine answers",
     "Another agent checks that the answer is relevant to the request."),
]


def call(token, method, **params):
    login = base64.b64encode(f"jsonrpc:{token}".encode()).decode()
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    request = urllib.request.Request(
        f"{ADDRESS}/jsonrpc.php", json.dumps(body).encode(),
        {"Content-Type": "application/json", "Authorization": f"Basic {login}"},
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            reply = json.load(response)
    except urllib.error.HTTPError as e:
        sys.exit("Kanboard rejected the token." if e.code == 401 else f"Kanboard error {e.code} on {method}.")
    except (urllib.error.URLError, TimeoutError):
        sys.exit(f"Can't reach Kanboard at {ADDRESS}. Is it running?")
    if "error" in reply:
        sys.exit(f"Kanboard error on {method}: {reply['error']}")
    return reply["result"]


def must(result, what):
    if result is False or result is None:
        sys.exit(f"Kanboard could not {what}.")
    return result


def main():
    token = os.environ.get("KANBOARD_TOKEN") or getpass.getpass("API token (hidden as you paste): ").strip()
    if call(token, "getProjectByName", name=BOARD):
        sys.exit(f"The board {BOARD} already exists, so nothing was changed.")
    admin = must(call(token, "getUserByName", username="admin"), "find the admin user")["id"]

    project = must(call(token, "createProject", name=BOARD), "create the board")
    must(call(token, "addProjectUser", project_id=project, user_id=admin, role="project-manager"), "add you to the board")
    must(call(token, "updateProject", project_id=project, name=BOARD,
              priority_start=1, priority_end=4, priority_default=3), "set the priorities")

    old = must(call(token, "getColumns", project_id=project), "read the columns")
    columns = {name: must(call(token, "addColumn", project_id=project, title=f"{name} "), f"add {name}") for name in COLUMNS}
    for column in old:
        must(call(token, "removeColumn", column_id=column["id"]), "remove a default column")
    for name, column_id in columns.items():
        must(call(token, "updateColumn", column_id=column_id, title=name), f"name {name}")

    for priority, column, title, description in TICKETS:
        ticket = must(call(token, "createTask", project_id=project, title=title, description=description,
                           column_id=columns[column], priority=priority), f"create the ticket {title}")
        print(f"#{ticket}  P{priority}  {column:<12} {title}")
    print(f"\nDone: {ADDRESS}/board/{project}")


if __name__ == "__main__":
    main()
