"""Claude Code hook, before each Bash command: a ticket's branch is pushed, or its pull request opened, only when
`check_task.py <task folder> pr` says ok. Standard library only.

It reads the hook's JSON (cwd, session_id, tool_input.command) on standard input. Exit 2 blocks the command and shows the
reason to Claude; exit 0 leaves it to the normal permission prompts. Only a `git push` or `gh pr create` that belongs to
a ticket's worktree is checked; every other command and repository is left alone.

It stops a forgotten or skipped check, not someone who wants past it: a push inside a script is not seen, and the results
in the task folder are still written by Claude.
"""

import glob
import json
import os
import re
import shlex
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_task  # noqa: E402

TASKS = os.path.join(".tutor-agent", "local", "tasks", "*", "")
GIT_OPTIONS_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace"}


def parts(command):
    """The command's simple commands, each a list of words. None when the shell text cannot be split."""
    lexer = shlex.shlex(command.replace("\\\n", " "), posix=True, punctuation_chars=";&|()\n")
    lexer.whitespace, lexer.whitespace_split, lexer.commenters = " \t\r", True, ""
    out = [[]]
    try:
        for word in lexer:
            if word and set(word) <= set(";&|()\n"):
                out.append([])
            else:
                out[-1].append(word)
    except ValueError:
        return None
    return [p for p in out if p]


def _publishes(words):
    for i, word in enumerate(words):
        rest = words[i + 1:]
        if os.path.basename(word) == "git":
            while rest and rest[0].startswith("-"):
                rest = rest[2:] if rest[0] in GIT_OPTIONS_WITH_VALUE else rest[1:]
            if rest[:1] == ["push"]:
                return True
        elif os.path.basename(word) == "gh" and "pr" in rest and "create" in rest[rest.index("pr") + 1:][:1]:
            return True
    return False


def publishes(command):
    split = parts(command)
    if split is None:
        return bool(re.search(r"\bgit\b[^\n;&|]*\spush\b|\bgh\b[^\n;&|]*\spr\s+create\b", command))
    return any(_publishes(words) for words in split)


def _places(command, cwd):
    """Every folder the command may work in: cwd, and each word that is a folder, also after `=` or a `cd`."""
    words = [w for part in parts(command) or [command.split()] for w in part]
    words += [w.split("=", 1)[1] for w in words if "=" in w]
    places, here = {os.path.realpath(cwd)}, cwd
    for word in words:
        for start in (cwd, here):
            path = os.path.join(start, os.path.expanduser(word))
            if os.path.isdir(path):
                places.add(os.path.realpath(path))
                here = path
    return places, set(words)


def _tasks(places):
    seen = set()
    for place in places:
        while True:
            seen.update(glob.glob(os.path.join(glob.escape(place), TASKS)))
            if os.path.dirname(place) == place:
                break
            place = os.path.dirname(place)
    return sorted(os.path.dirname(path) for path in seen)


def _worktree_names(places, folder):
    """The names of the workspace's .worktrees/ folders that the command works in."""
    workspace = folder
    for _ in range(4):  # .tutor-agent/local/tasks/<ticket>
        workspace = os.path.dirname(workspace)
    root = os.path.join(os.path.realpath(workspace), ".worktrees") + os.sep
    return {place[len(root):].split(os.sep)[0] for place in places if place.startswith(root)}


def tickets(command, cwd, session):
    """The task folders whose worktree this command publishes, and those that may be but cannot be read."""
    places, words = _places(command, cwd)
    out, unreadable = [], []
    for folder in _tasks(places):
        task, _ = check_task._load(folder, "task.json")
        worktree = (task or {}).get("worktree")
        if not isinstance(worktree, dict) or not worktree.get("path"):
            # A file that cannot be read may be any worktree's. One that has no worktree yet is only its own name's.
            names = _worktree_names(places, folder)
            if os.path.basename(folder) in names or (names and task is None):
                unreadable.append(folder)
            continue
        root, branch = worktree.get("path"), worktree.get("branch")
        inside = isinstance(root, str) and root and any(
            place == os.path.realpath(root) or place.startswith(os.path.realpath(root) + os.sep) for place in places)
        named = isinstance(branch, str) and branch and any(branch in re.split(r"[:=]", word) for word in words)
        # A folder in a shell variable set earlier cannot be read here: then the session's own unfinished ticket counts.
        hidden = "$" in command and isinstance(task.get("sessions"), list) and session in task["sessions"] \
            and task.get("state") not in ("PR_READY", "COMPLETED", "CANCELLED")
        if inside or named or hidden:
            out.append(folder)
    return out, [] if out else unreadable


def _problems(folder):
    try:
        return check_task.check(folder, "pr")
    except Exception as error:  # pylint: disable=broad-except
        return [f"the check itself failed: {type(error).__name__}: {error}"]


def main():
    try:
        data = json.load(sys.stdin)
        command, cwd = data["tool_input"]["command"], data["cwd"]
        if not publishes(command):
            return 0
        folders, unreadable = tickets(command, cwd, data.get("session_id"))
    except (AttributeError, KeyError, TypeError, ValueError, OSError):
        return 0  # not a command this can judge
    for folder in folders:
        found = _problems(folder)
        if found:
            print(f"Not published: the checks of {folder} are not complete.", *found,
                  "Finish them, or ask the developer. Do not publish another way.", sep="\n", file=sys.stderr)
            return 2
    if unreadable:
        print("Not published: this is a ticket's worktree, but its task.json is missing, broken or has no worktree in it:",
              *unreadable, "Show it to the developer. Do not publish another way.", sep="\n", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
