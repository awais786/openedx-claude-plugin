"""Move a ticket to its next stage in one call. Standard library only.

    python3 stage.py <task folder> --done define --start learn --session <Claude session id>

--done marks a stage done, with the time and what it cost since it started. --start marks a stage as the current one, with
the time, sets the ticket's `state` and adds the session; stages after it that were done or started go back to pending. Before
`worktree`, `build` and `pr` it runs check_task.py, and does not start the stage when that finds problems; these three, `check` and `e2e`
cannot be done without having started. With `--start pr` it also prints the proof table for the pull request. It prints the problems, or the ladder. Either option may be left out;
with only --session, that session is added, as when a ticket is resumed: from then on the hook limits what it can run.
"""

import argparse
import datetime
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_task  # noqa: E402
import evidence  # noqa: E402
import ladder  # noqa: E402
import save_task  # noqa: E402
import task_cost  # noqa: E402

STATE = {"define": "UNDERSTANDING", "learn": "PROJECT_ANALYSIS", "research": "RESEARCHING", "plan": "PLANNING",
         "worktree": "READY_TO_BUILD", "build": "IMPLEMENTING", "check": "VERIFYING", "e2e": "VERIFYING"}
GATE = {"worktree": "build", "build": "build", "pr": "pr"}
NEEDS_START = {*GATE, "check", "e2e"}


def _now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _plus(old, new):
    """The cost of a stage that ran again: both runs together."""
    out = dict(old) if isinstance(old, dict) else {}
    for kind, now in new.items():
        was = out.get(kind)
        if not isinstance(was, dict):
            out[kind] = now
            continue
        usd = None if was.get("usd") is None or now["usd"] is None else round(was["usd"] + now["usd"], 6)
        models = sorted(set(was.get("unpriced_models") or []) | set(now["unpriced_models"]))
        out[kind] = {"tokens": (was.get("tokens") or 0) + now["tokens"], "usd": usd, "unpriced_models": models}
    return out


def _cost(folder, session, since):
    """What the session and its agents used since the stage started, or None when that cannot be read."""
    path = task_cost.session_path(session, os.path.join(folder, *[os.pardir] * 4)) if session and since else None
    try:
        return task_cost.cost(path, since) if path and os.path.exists(path) else None
    except (OSError, ValueError):
        return None


def _asked(folder, session):
    """When the ticket was asked for. The first stage starts there: the ticket is read before its folder exists."""
    path = task_cost.session_path(session, os.path.join(folder, *[os.pardir] * 4)) if session else None
    try:
        return task_cost.asked_at(path) if path and os.path.exists(path) else None
    except OSError:
        return None


def finish(folder, task, name, session):
    stage = (task.get("stages") or {}).get(name) or {}
    if stage.get("status") == "done":
        return []  # already counted
    if name in NEEDS_START and not stage.get("started_at"):
        return [f"{name} was never started, so nothing was checked: run --start {name} first"]
    change = {"stages": {name: {"status": "done", "finished_at": _now()}}}
    # The stage may have started in another session, before a wait for people.
    spent = {}
    for one in {session, stage.get("session")} - {None}:
        spent = _plus(spent, _cost(folder, one, stage.get("started_at")) or {})
    if spent:
        change["cost"] = {name: _plus((task.get("cost") or {}).get(name), spent)}
    if name == "pr":
        change["state"] = "PR_READY"
    return save_task.save(folder, change)


def start(folder, task, name, session):
    if task.get("state") in check_task.STOPPED:
        return [f"state is {task['state']}: settle that and save the new state first"]
    found = check_task.check(folder, GATE[name]) if name in GATE else []
    if found:
        return found
    first = name == "define" and not task.get("stages")
    change = {"stages": {name: {"status": "pending", "started_at": first and _asked(folder, session) or _now(), "finished_at": None}}}
    # Going back: what was done or started after this stage has to start again, with its checks.
    for later in ladder.STAGES[ladder.STAGES.index(name) + 1:]:
        was = (task.get("stages") or {}).get(later) or {}
        if was.get("status") == "done" or (was.get("started_at") and was.get("status") != "skipped"):
            change["stages"][later] = {"status": "pending", "started_at": None, "finished_at": None}
    research = (task.get("stages") or {}).get("research") or {}
    if name == "research":
        change["stages"][name]["head"] = None
    elif name == "build" and research.get("status") == "skipped" and not research.get("head"):
        # The checker looks at what changes after this: without research, only documents and tests may.
        change["stages"]["research"] = {"head": (check_task._repo(task) or {}).get("head")}
    if name in STATE:
        change["state"] = STATE[name]
    if session:
        change["sessions"] = [session]
        change["stages"][name]["session"] = session
    return save_task.save(folder, change, add=True)


def main(argv):
    ap = argparse.ArgumentParser(description="Move a ticket to its next stage")
    ap.add_argument("folder")
    ap.add_argument("--done", choices=ladder.STAGES)
    ap.add_argument("--start", choices=ladder.STAGES)
    ap.add_argument("--session")
    a = ap.parse_args(argv[1:])
    for step, name in ((finish, a.done), (start, a.start)):
        if name:
            task, error = check_task._load(a.folder, "task.json")
            wrong = [error] if error else check_task._types(task) or step(a.folder, task, name, a.session)
            if wrong:
                print(f"{name} not {'done' if step is finish else 'started'}:", *wrong, sep="\n")
                return 1
    if a.session and not a.start:
        wrong = save_task.save(a.folder, {"sessions": [a.session]}, add=True)
        if wrong:
            print("session not saved:", *wrong, sep="\n")
            return 1
    ladder.main([a.folder])
    if a.start == "pr":
        evidence.main(["evidence.py", "report", a.folder])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
