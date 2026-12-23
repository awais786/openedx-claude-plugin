"""Show how far a ticket is, as one line: #10  ✔ define → ▶ learn → ○ research ... Standard library only.

    python3 ladder.py <task-folder>   # one ticket, without colours
    python3 ladder.py                 # as Claude Code's status line: reads its JSON (session_id, cwd) on standard input

As a status line it shows the ticket this session runs (its id is in `sessions` in task.json), otherwise the newest
unfinished ticket of the workspace the session is in, otherwise nothing. It only reads files.
"""

import glob
import json
import os
import re
import sys

STAGES = ("define", "learn", "research", "plan", "worktree", "build", "check", "e2e", "pr", "remember")
FINISHED = {"PR_READY", "COMPLETED", "FAILED", "CANCELLED"}
WAITING = {"AWAITING_APPROVAL": "waiting for approval", "BLOCKED": "blocked"}
GREEN, YELLOW, DIM = "32", "1;33", "2"


def ladder(task, color=True):
    stages = task.get("stages")
    stages = stages if isinstance(stages, dict) else {}
    waiting = WAITING.get(task.get("state"))
    parts, current = [], False
    for name in STAGES:
        stage = stages.get(name)
        status = stage.get("status") if isinstance(stage, dict) else None
        if status == "done":
            mark, style = "✔", GREEN
        elif status == "skipped":
            mark, style = "–", DIM
        elif not current:
            mark, style, current = "⏸" if waiting else "▶", YELLOW, True
        else:
            mark, style = "○", DIM
        parts.append(f"\033[{style}m{mark} {name}\033[0m" if color else f"{mark} {name}")
    number = re.search(r"/issues/(\d+)", str(task.get("ticket")))
    line = (f"#{number.group(1)}  " if number else "") + " → ".join(parts)
    return f"{line}  {waiting}" if waiting else line


def _tasks(pattern):
    """(modified, task) of each task.json that can be read, newest first. One being written is skipped."""
    out = []
    for path in glob.glob(pattern):
        try:
            with open(path, encoding="utf-8") as f:
                task = json.load(f)
            if isinstance(task, dict):
                out.append((os.path.getmtime(path), task))
        except (OSError, ValueError):
            continue
    return [task for _, task in sorted(out, key=lambda item: item[0], reverse=True)]


def find(folder, session):
    """The task to show for a session working in `folder`, or None."""
    tasks = os.path.join(".tutor-agent", "local", "tasks", "*", "task.json")
    here, workspace = os.path.abspath(folder), []
    while not workspace:
        workspace = _tasks(os.path.join(glob.escape(here), tasks))
        if os.path.dirname(here) == here:
            break
        here = os.path.dirname(here)
    # The session may have been started in a folder next to the workspace.
    beside = _tasks(os.path.join(glob.escape(os.path.dirname(os.path.abspath(folder))), "*", tasks))
    for task in workspace + beside:
        sessions = task.get("sessions")
        if session and isinstance(sessions, list) and session in sessions:
            return task
    return next((task for task in workspace if task.get("state") not in FINISHED), None)


def main(args):
    if args:
        try:
            with open(os.path.join(args[0], "task.json"), encoding="utf-8") as f:
                print(ladder(json.load(f), color=False))
        except FileNotFoundError:
            print("no task.json yet")
        return
    try:
        data = json.load(sys.stdin)
        folder = data.get("cwd")
    except (AttributeError, ValueError):
        return
    task = find(folder, data.get("session_id")) if isinstance(folder, str) else None
    if task:
        print(ladder(task))


if __name__ == "__main__":
    main(sys.argv[1:])
