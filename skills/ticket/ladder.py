"""Show how far a ticket is, as one line: #10  ✔ define → ▶ learn → ○ research ... Standard library only.

    python3 ladder.py <task-folder>   # one ticket, without colours
    python3 ladder.py <task-folder> --final   # one stage per line, with its time, cost and reason, for the end of a run
    python3 ladder.py                 # as Claude Code's status line: reads its JSON (session_id, cwd) on standard input

As a status line it shows the ticket this session runs (its id is in `sessions` in task.json), otherwise the newest
unfinished ticket of the workspace the session is in, otherwise nothing. It only reads files.
"""

import datetime
import glob
import json
import os
import re
import sys

STAGES = ("define", "learn", "research", "plan", "worktree", "build", "check", "e2e", "pr", "remember")
FINISHED = {"PR_READY", "COMPLETED", "FAILED", "CANCELLED"}
WAITING = {"AWAITING_APPROVAL": "waiting for approval", "BLOCKED": "blocked"}
GREEN, YELLOW, DIM = "32", "1;33", "2"


def _dict(value):
    return value if isinstance(value, dict) else {}


def _marks(task):
    """(mark, stage name, colour) of every stage."""
    out, current = [], False
    for name in STAGES:
        status = _dict(_dict(task.get("stages")).get(name)).get("status")
        if status == "done":
            out.append(("✔", name, GREEN))
        elif status == "skipped":
            out.append(("–", name, DIM))
        elif not current:
            out.append(("⏸" if WAITING.get(task.get("state")) else "▶", name, YELLOW))
            current = True
        else:
            out.append(("○", name, DIM))
    return out


def _number(task):
    found = re.search(r"/issues/(\d+)", str(task.get("ticket")))
    return f"#{found.group(1)}" if found else ""


def ladder(task, color=True):
    parts = [f"\033[{style}m{mark} {name}\033[0m" if color else f"{mark} {name}" for mark, name, style in _marks(task)]
    return "  ".join(filter(None, (_number(task), " → ".join(parts), WAITING.get(task.get("state")))))


def _minutes(stage):
    try:
        begin, end = (datetime.datetime.fromisoformat(stage[key].replace("Z", "+00:00"))
                      for key in ("started_at", "finished_at"))
        return f"{max(0, round((end - begin).total_seconds() / 60))} min"
    except (AttributeError, KeyError, TypeError, ValueError):
        return ""


def _usd(cost):
    """The stage's dollars, the main session and its agents together; None when any part is unknown."""
    parts = [part.get("usd") if isinstance(part, dict) else None for part in cost.values()] if isinstance(cost, dict) else []
    known = all(isinstance(usd, (int, float)) for usd in parts)
    return sum(parts) if parts and known else None


def final(task):
    """The whole ladder, one stage per line. The times are from start to finish, waiting for people included."""
    out, total, unknown = [], 0, False
    for mark, name, _ in _marks(task):
        stage, usd = _dict(_dict(task.get("stages")).get(name)), _usd(_dict(task.get("cost")).get(name))
        total += usd or 0
        note = "" if usd is None else f"${usd:.2f}"
        if stage.get("status") == "skipped":
            note = f"skipped: {stage.get('reason') or 'no reason given'}"
        elif stage.get("status") == "done" and usd is None:
            note, unknown = "cost unknown", True
        out.append(f"{mark} {name:<10}{_minutes(stage):>8}  {note}".rstrip())
    waiting = WAITING.get(task.get("state"))
    head = " ".join(filter(None, ("Ticket", _number(task), f"({waiting})" if waiting else "")))
    foot = f"Total: {'at least ' if unknown else ''}${total:.2f}, an estimate at API prices" if total else "Total: unknown"
    pr = [f"Pull request: {task['pr']}"] if isinstance(task.get("pr"), str) else []
    return "\n".join([head, *out, foot, *pr])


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
                task = json.load(f)
            if not isinstance(task, dict):
                raise ValueError("not a JSON object")
            print(final(task) if "--final" in args else ladder(task, color=False))
        except FileNotFoundError:
            print("no task.json yet")
        except ValueError as error:
            print(f"task.json cannot be read: {error}")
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
