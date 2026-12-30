"""Save changes to a ticket's task.json so that a crash cannot leave half a file. Standard library only.

    python3 save_task.py <task folder> <<'JSON'
    {"state": "IMPLEMENTING", "stages": {"build": {"status": "pending", "started_at": "2026-12-24T10:00:00Z"}}}
    JSON

The JSON on standard input holds only what changes: objects are merged, null removes a key, and anything else, lists
included, replaces the old value. With --add, lists are added to instead, without repeating a value (commits, sessions,
approvals, waivers). Exit 1, with the reason and the file untouched, when the result would not be a valid task file.
"""

import contextlib
import json
import os
import sys
import tempfile

try:
    import fcntl
except ImportError:  # Windows
    fcntl = None

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_task  # noqa: E402


def merge(old, new, add=False):
    if isinstance(new, dict):
        out = dict(old) if isinstance(old, dict) else {}
        for key, value in new.items():
            if value is None:
                out.pop(key, None)
            else:
                out[key] = merge(out.get(key), value, add)
        return out
    if add and isinstance(new, list) and isinstance(old, list):
        return old + [value for value in new if value not in old]
    return new


@contextlib.contextmanager
def _alone(folder):
    """One writer at a time, or the later one drops what the other just saved. It locks the folder itself, so no lock file is left."""
    if not fcntl:
        yield
        return
    handle = os.open(folder, os.O_RDONLY)
    try:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield
    finally:
        os.close(handle)


def save(folder, change, add=False):
    """The reasons it was not saved; an empty list means it was."""
    if not isinstance(change, dict):
        return ["standard input: not a JSON object"]
    os.makedirs(folder, exist_ok=True)
    with _alone(folder):
        return _save(folder, change, add)


def _save(folder, change, add):
    path = os.path.join(folder, "task.json")
    task = {}
    if os.path.exists(path):
        task, err = check_task._load(folder, "task.json")
        if err:
            return [f"{err}. Nothing was saved: show the file to the developer, do not write over it"]
    before, task = task, merge(task, change, add)
    wrong = check_task._types(task)
    if wrong:
        return wrong
    # The highest risk stays on record, whatever is saved: a lower one then needs an approval.
    seen = [risk for risk in (before.get("highest_risk"), before.get("risk"), task.get("risk")) if risk in check_task.RISK_ORDER]
    if seen:
        task["highest_risk"] = max(seen, key=check_task.RISK_ORDER.index)
    handle, temp = tempfile.mkstemp(dir=folder, prefix=".task-", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as f:
            json.dump(task, f, indent=2, ensure_ascii=False)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp, path)
    except BaseException:
        os.unlink(temp)
        raise
    return []


def main(argv):
    args = [a for a in argv[1:] if a != "--add"]
    if len(args) != 1:
        print("usage: save_task.py <task folder> [--add] < changes.json")
        return 1
    try:
        change = json.load(sys.stdin)
    except ValueError as error:
        print(f"standard input: not valid JSON ({error})")
        return 1
    wrong = save(args[0], change, "--add" in argv)
    print("\n".join(wrong) or "saved")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
