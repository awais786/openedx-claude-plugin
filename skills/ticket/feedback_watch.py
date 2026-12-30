"""Wait until a reviewer writes something on the pull requests of this workspace's tickets. Standard library only.

    python3 feedback_watch.py watch <workspace> --session <id> [--every <seconds>] [--after news|restart]   # in the background
    python3 feedback_watch.py stop <workspace>
    python3 feedback_watch.py hook   # Claude Code's SessionStart hook

`watch` looks every five minutes, and ends when there is something to tell: Claude Code then wakes the session. While nothing happens it prints
nothing and uses no tokens. A comment is not said again once feedback.py showed it. Comments of a ticket that is at work wait until it is back at its
pull request. Only the developer turns watching on: with --after, which Claude uses to go on, it does not start when it was stopped. After news it is
quiet about what it just said; after a restart it says again what nobody looked at. One session watches a workspace: a lock file, which the system frees when the process ends, also after a crash.

.tutor-agent/local/feedback-watch.json has `on`, the developer's choice, which outlives the session; `session`, the one that watches; and `failing`,
the tickets that could not be looked at, so that each is told once. After a restart the hook sees `on` and tells Claude to start watching again.
"""

import argparse
import concurrent.futures
import json
import os
import shlex
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import evidence  # noqa: E402
import feedback  # noqa: E402

EVERY, LEAST = 300, 60
STEP = 5  # seconds until `stop` is seen
TRIES = 3  # looks in a row that fail before it is told
ENDED, TAKEN = 0, 3
WAIT = 120  # seconds for a watcher that was stopped to end: it may be asking GitHub


def _path(workspace, name="feedback-watch.json"):
    return os.path.join(os.path.realpath(workspace), ".tutor-agent", "local", name)


def load(workspace):
    try:
        with open(_path(workspace), encoding="utf-8") as f:
            saved = json.load(f)
        return saved if isinstance(saved, dict) else {}
    except (OSError, ValueError):
        return {}


def save(workspace, **change):
    evidence._write(_path(workspace), {**load(workspace), **change})


def lock(workspace):
    """The open lock file, to be kept until the end, or None when another process watches."""
    held = open(_path(workspace, ".feedback-watch.lock"), "w", encoding="utf-8")  # pylint: disable=consider-using-with
    try:
        if feedback.fcntl:
            feedback.fcntl.flock(held, feedback.fcntl.LOCK_EX | feedback.fcntl.LOCK_NB)
    except OSError:
        held.close()
        return None
    return held


def parents():
    """The processes above this one. When Claude Code is gone, the chain changes: then nobody would hear what is found."""
    out, pid = [], os.getppid()
    while pid > 1 and len(out) < 20:
        out.append(pid)
        try:
            done = subprocess.run(["ps", "-o", "ppid=", "-p", str(pid)], capture_output=True, text=True)
        except OSError:  # no `ps` here
            break
        pid = int(done.stdout.strip() or 0)
    return out


def command(workspace, session, after):
    return f"python3 {shlex.quote(os.path.abspath(__file__))} watch {shlex.quote(os.path.realpath(workspace))} --session {shlex.quote(session or '')} --after {after}"


def look(workspace, after=None):
    """([what is new, in words], {ticket: why it failed}). What is new is marked as announced."""
    def one(found):
        folder, task = found
        saved = feedback.load(folder)
        if saved.get("state") == "MERGED" and saved.get("told_state") == "MERGED":
            return None
        return feedback.sync(folder, task)

    new, failed, said = [], {}, ("told", "announced") if after == "news" else ("told",)
    found = [(folder, task) for folder, task in feedback.tickets(workspace) if task.get("state") == "PR_READY"]
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        asked = [(folder, task, pool.submit(one, (folder, task))) for folder, task in found]
    for folder, task, answer in asked:
        name = os.path.basename(folder)
        try:
            saved = answer.result()
            if not saved:
                continue
            if saved["state"] != "OPEN" and saved.get("told_state") != saved["state"]:
                new.append(f"{name}: the pull request is {saved['state']}. {task['pr']}")
            keys = [key for key in feedback.waiting(folder, saved) if not any(saved["items"][key].get(how) for how in said)]
            if keys:
                kinds = [("inline comment", "thread-"), ("general comment", "comment-"), ("review", "review-")]
                counts = [(sum(key.startswith(start) for key in keys), text) for text, start in kinds]
                who = sorted({saved["items"][key]["author"] + (" (bot)" if saved["items"][key]["bot"] else "") for key in keys})
                new.append(f"{name}: {', '.join(f'{n} {text}' + 's' * (n > 1) for n, text in counts if n)} from {', '.join(who)}. {task['pr']}")
            feedback.tell(folder, keys, "announced", saved["state"])
        except Exception as error:  # pylint: disable=broad-except
            failed[name] = f"{type(error).__name__}: {error}"  # the next look tries again
    return new, failed


def _lock_after_stop(workspace):
    """The lock, also when a watcher that was just stopped still has to end. None when another one watches."""
    held, waited = lock(workspace), 0
    while not held and not load(workspace).get("on") and waited < WAIT:
        time.sleep(1)
        held, waited = lock(workspace), waited + 1
    return held


def watch(workspace, session, every, after=None):
    if not os.path.isdir(os.path.join(os.path.realpath(workspace), ".tutor-agent", "local", "tasks")):
        print(f"{workspace} has no tickets: give the folder that holds .tutor-agent/")
        return 1
    if after and not load(workspace).get("on"):
        return ENDED  # stopped since
    held = _lock_after_stop(workspace)
    if not held:
        print(f"Already watched, by session {load(workspace).get('session') or 'unknown'}. Do not start it again here.")
        return TAKEN
    with held:
        save(workspace, on=True, session=session, failing=load(workspace).get("failing") or [] if after else [])
        above, failures = parents(), {}
        while True:
            new, failed = look(workspace, after)
            if not load(workspace).get("on"):
                return ENDED  # stopped while it looked: `watch` says it when it is turned on again
            failures = {name: failures.get(name, 0) + 1 for name in failed}
            known = [name for name in load(workspace)["failing"] if name in failed]
            lost = [name for name, times in failures.items() if times >= TRIES and name not in known]
            if known + lost != load(workspace)["failing"]:  # seldom, so that it does not write over a `stop`
                save(workspace, failing=known + lost)
            new += [f"Could not look, {failures[name]} times in a row: {name}: {failed[name]}" for name in lost]
            if new:
                print("News on the tickets' pull requests:", *(f"- {one}" for one in new), "",
                      "For comments, follow the openedx:pr-feedback skill: recover the ticket, check each comment, show it and ask. Change and post nothing",
                      "before the developer answers. In the middle of other work, say it in one line and finish that first.",
                      "Now start watching again, in the background:", f"    {command(workspace, session, 'news')}", sep="\n")
                return ENDED
            for _ in range(0, every, STEP):
                time.sleep(STEP)
                if not load(workspace).get("on"):
                    return ENDED
            if parents() != above:
                return ENDED


def hook(data):
    """What Claude is told when a session starts, or an empty text."""
    place = os.path.realpath(data.get("cwd") or os.getcwd())
    while not os.path.exists(_path(place)):
        if os.path.dirname(place) == place:
            return ""
        place = os.path.dirname(place)
    if not load(place).get("on"):
        return ""
    held = lock(place)
    if not held:
        return ""  # still running, after /clear or a compaction, or in another session
    held.close()
    return ("The developer turned on watching for review comments on this workspace's pull requests, and nothing watches now. At the start of your first "
            "answer, run this with the Bash tool's run_in_background, and say so in a few words. When it ends, do what it prints. "
            f"/openedx:pr-feedback stop turns it off.\n    {command(place, data.get('session_id'), 'restart')}")


def main(argv):
    if argv[1:] == ["hook"]:
        try:
            text = hook(json.load(sys.stdin))
            if text:
                print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}))
        except Exception:  # pylint: disable=broad-except
            pass  # a session always starts
        return 0
    ap = argparse.ArgumentParser(description="Wait for review comments on the tickets' pull requests")
    ap.add_argument("what", choices=("watch", "stop"))
    ap.add_argument("workspace")
    ap.add_argument("--session", default="")
    ap.add_argument("--every", type=int, default=EVERY)
    ap.add_argument("--after", choices=("news", "restart"))
    a = ap.parse_args(argv[1:])
    if a.what == "watch":
        return watch(a.workspace, a.session, max(a.every, LEAST), a.after)
    if os.path.exists(_path(a.workspace)):
        save(a.workspace, on=False)
    print("Watching is off.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
