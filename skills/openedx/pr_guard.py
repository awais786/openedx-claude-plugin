"""Claude Code hook, before each Bash command: a ticket's branch is pushed, or its pull request opened, only when
`check_task.py <task folder> pr` says ok. Standard library only.

In somebody else's project (check_task.foreign) the command must also be one of two exact forms, alone on its line: a push of the
approved commit to the approved fork, or `gh pr create` into the approved repository.

It reads the hook's JSON (cwd, session_id, tool_input.command) on standard input. Exit 2 blocks the command and shows the
reason to Claude; exit 0 leaves it to the normal permission prompts. Only a command that publishes (a push, a new pull request, or
`gh api` doing the same) and belongs to a ticket's worktree is checked; every other command and repository is left alone.

It stops a forgotten or skipped check, not someone who wants past it: a push inside a script or a saved Git alias, a tool other
than Bash, and a worktree whose task folder was deleted are not seen, and the results and approvals in the task folder are
still written by Claude.
"""

import glob
import json
import os
import re
import shlex
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_task  # noqa: E402

TASKS = os.path.join(".tutor-agent", "local", "tasks", "*", "")
GIT_OPTIONS_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env", "--attr-source"}
SHELLS = {"sh", "bash", "zsh", "dash", "eval"}
MAKES_COMMITS = {"commit", "merge", "rebase", "pull", "cherry-pick", "revert", "am", "reset", "commit-tree", "update-ref",
                 "checkout", "switch"}
READERS = {"echo", "printf", "grep", "rg"}  # their words are text, unless a shell reads the output
# <<'EOF' ... EOF: text that the shell does not expand, such as a commit message.
TEXT = re.compile(r"""<<-?[ \t]*(['"])([\w-]+)\1[^\n]*\n(?:.*?\n)??[ \t]*\2[ \t]*(?=\n|\)|$)""", re.S)
RUNS_ITS_INPUT = re.compile(r"(?<![.\w-])(?:sh|bash|zsh|dash|xargs|ssh)\b")
EVERYTHING = {"--all", "--branches", "--mirror"}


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


def _without_text(command):
    """The command without the bodies of its quoted here-documents, except those that a shell runs."""
    def body(found):
        start, end = command.rfind("\n", 0, found.start()) + 1, command.index("\n", found.start())
        return found.group() if RUNS_ITS_INPUT.search(command[start:end]) else command[found.start():end]
    return TEXT.sub(body, command)


def _live(command):
    """The places where the shell would put something else, as (position, character): `$` and backticks outside single quotes."""
    quote, i = "", 0
    while i < len(command):
        char = command[i]
        if char == "\\" and quote != "'":
            i += 1
        elif char in "$`" and quote != "'":
            yield i, char
        elif char in "'\"" and quote in ("", char):
            quote = "" if quote else char
        i += 1


def _substitutions(command):
    """What is inside each $(...) and `...`, also between double quotes."""
    out, end = [], -1
    for i, char in _live(command):
        if i <= end or (char == "$" and command[i + 1:i + 2] != "("):
            continue
        end = i + 1
        if char == "`":
            while end < len(command) and command[end] != "`":
                end += 2 if command[end] == "\\" else 1
            out.append(command[i + 1:end])
        else:
            depth, end = 1, i + 2
            while end < len(command) and depth:
                depth += {"(": 1, ")": -1}.get(command[end], 0)
                end += 1
            out.append(command[i + 2:end - (not depth)])
    return out


def commands(command):
    """Every simple command, also those inside `bash -c`, $(...) and backticks. Text that cannot be split properly, for a quote
    that is never closed, is split roughly, so that nothing in it is missed."""
    command = _without_text(command)
    out = parts(command)
    if out is None:
        out = [[w.strip("'\"") for w in piece.split()] for piece in re.split(r"[;&|()\n]+", command) if piece.strip()]
    inner = [w for words in out for i, name in enumerate(words) if os.path.basename(name) in SHELLS for w in words[i + 1:] if " " in w]
    return out + [words for text in inner + _substitutions(command) for words in commands(text)]


def _git_command(rest):
    """The words from Git's own command on: ["push", "origin"] of `-C x push origin`."""
    while rest and rest[0].startswith("-"):
        rest = rest[2:] if rest[0] in GIT_OPTIONS_WITH_VALUE else rest[1:]
    return rest


def _api_publishes(rest):
    """`gh api` that writes a branch, a file or a new pull request. Reading is not."""
    if "graphql" in rest:
        return any("mutation" in word or "=@" in word or word.startswith("--input") for word in rest)
    text = " ".join(rest)
    method = re.search(r"(?:^|\s)(?:-X|--method)[\s=]*(\w+)", text)
    writes = method.group(1).upper() != "GET" if method else re.search(r"(?:^|\s)(?:-f|-F|--field|--raw-field|--input)", text)
    return bool(writes) and any(re.search(r"repos/[^/]+/[^/]+/(pulls/?$|git/|contents/|merges|merge-upstream)", w) for w in rest)


def _publishes(words):
    for i, word in enumerate(words):
        rest, name = words[i + 1:], os.path.basename(word)
        if name == "git":
            if _git_command(rest)[:1] in (["push"], ["send-pack"]) or any(w.startswith("alias.") for w in rest):
                return True
        elif name == "gh":
            if "pr" in rest and rest[rest.index("pr") + 1:][:1] in (["create"], ["new"]):
                return True
            if "api" in rest and _api_publishes(rest[rest.index("api") + 1:]):
                return True
    return False


def makes_commits(command):
    """Does the same command also change what HEAD is? Then the check, which runs first, looks at the wrong commit."""
    return any(os.path.basename(word) == "git" and _git_command(words[i + 1:])[:1] and
               _git_command(words[i + 1:])[0] in MAKES_COMMITS
               for words in commands(command) for i, word in enumerate(words))


def _expands(command):
    """Would the shell put something else in its place?"""
    return any(True for _ in _live(command))


def _option(words, *names):
    """Every value given for an option, as `--repo x`, `--repo=x` or `-Rx`."""
    out = []
    for i, word in enumerate(words):
        for name in names:
            if word == name:
                out += words[i + 1:i + 2]
            elif word.startswith(name + "=") or (len(name) == 2 and word.startswith(name)):
                out.append(word[len(name):].lstrip("="))
    return out


def form_problems(command, task):
    """In somebody else's project: only the approved commit, to the approved fork, and a pull request into the approved repository."""
    given, branch = task.get("publish_approval") or {}, (task.get("worktree") or {}).get("branch")
    head, target, fork = given.get("head"), given.get("target"), str(given.get("fork"))
    path, login = (task.get("worktree") or {}).get("path"), fork.split("/")[0]
    found = re.match(r"https?://([\w.-]+)/", str(task.get("ticket")))
    host = found.group(1) if found else "github.com"
    split = parts(command) or []
    if len(split) == 1 and not _expands(command):
        words = split[0]
        if words[:1] == ["git"]:
            rest = words[3:] if words[1:2] == ["-C"] else words[1:]
            named = [w for w in rest[1:] if w not in ("-q", "--quiet", "-v", "--verbose", "--progress")]
            address = rf"(https://{re.escape(host)}/|(ssh://)?git@{re.escape(host)}[:/]){re.escape(fork)}(\.git)?"
            if rest[:1] == ["push"] and len(named) == 2 and re.fullmatch(address, named[0]) and \
                    named[1] == f"{head}:refs/heads/{branch}":
                return []
        elif words[:3] in (["gh", "pr", "create"], ["gh", "pr", "new"]):
            if _option(words[3:], "--repo", "-R") == [target] and _option(words[3:], "--head", "-H") == [f"{login}:{branch}"] \
                    and "--draft" in words and not any(w.startswith("--draft=") for w in words):
                return []
    return ["in somebody else's project only these two are published, each as a command of its own, with nothing before or after it:",
            f"  git -C {path} push https://{host}/{fork}.git {head}:refs/heads/{branch}",
            f"  gh pr create --draft --repo {target} --head {login}:{branch} --title '...' --body-file <file>"]


def publishes(command):
    found = commands(command)
    shell = any(os.path.basename(word) in SHELLS | {"xargs"} for words in found for word in words)
    return any(_publishes(words) for words in found if shell or words[0] not in READERS)


def _places(command, cwd):
    """Every folder the command may work in: cwd, and each word that is a folder, also after `=` or a `cd`."""
    words = [w for part in commands(command) for w in part]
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


def _git(path, *args):
    r = subprocess.run(["git", "-C", path, *args], capture_output=True, text=True, check=False)
    return r.stdout.strip() if r.returncode == 0 else ""


def _same_repository(places, words, worktree):
    """Is one of the ticket's commits, or every branch, pushed from another checkout of the same repository?"""
    root, base = worktree["path"], worktree.get("base")
    common = os.path.isdir(root) and _git(root, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if not common:
        return False
    near = [p for p in places if _git(p, "rev-parse", "--path-format=absolute", "--git-common-dir") == common]
    if not near:
        return False
    if words & EVERYTHING:
        return True
    mine = set(_git(root, "rev-list", f"{base}..HEAD" if base else "-1", *([] if base else ["HEAD"])).split())
    sources = {word.lstrip("+").split(":")[0] for word in words if not word.startswith("-")} - {""}
    return any(_git(place, "rev-parse", "--verify", "--quiet", source + "^{commit}") in mine for place in near for source in sources)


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
        named = isinstance(branch, str) and branch and any(
            branch == re.sub(r"^\+?(refs/heads/)?", "", piece) for word in words for piece in re.split(r"[:=]", word))
        # A folder in a shell variable set earlier cannot be read here: then the session's own unfinished ticket counts.
        hidden = "$" in command and isinstance(task.get("sessions"), list) and session in task["sessions"] \
            and task.get("state") not in ("PR_READY", "COMPLETED", "CANCELLED")
        if inside or named or hidden or (isinstance(root, str) and _same_repository(places, words, worktree)):
            out.append(folder)
    return out, [] if out else unreadable


def _problems(folder, command):
    try:
        found = check_task.check(folder, "pr")
        task, _ = check_task._load(folder, "task.json")
        if found:
            return found
        if check_task.foreign(task):
            return form_problems(command, task)
        if makes_commits(command):
            return ["the same command also changes the commit, after this check: run the two apart"]
        return []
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
        found = _problems(folder, command)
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
