"""Claude Code hook, before each Bash command and each edit of a file: a ticket's branch is pushed, or its pull request opened, only when
`check_task.py <task folder> pr` says ok, and a session that runs a ticket never merges, never pushes over other work and never
changes the running site. Standard library only.

In somebody else's project (check_task.foreign) the command must also be one of two exact forms, alone on its line: a push of the
approved commit to the approved fork, or `gh pr create` into the approved repository. In the team's own, a push that answers review comments
needs the developer's yes for that commit (feedback.py).

A ticket's worktree is pushed only to the ticket's own branch, and only the commit that was checked. In a session that worked on a ticket which is not COMPLETED
(save_task.py asks GitHub before it saves that), whatever its checks say, also when it was cancelled, these are blocked everywhere: merging or approving a pull request, making it ready, or opening one that
is not a draft; a push that forces, deletes, sends every branch, or goes to a main branch; the Tutor, Docker and `migrate` commands that
change the running site; and the ones that empty a database. The end-to-end servers, named `e2e-...`, may be stopped. For a ticket of somebody
else's project, a comment needs the approval of its exact text, in task.json. A review thread is resolved
only when its fix is verified and on the pull request, or when it needed none and was answered. A person can still run any of these in a terminal of their own.

Such a session edits the files of a repository only in a worktree: the checkouts are what the running site uses. Notes (.tutor-agent/),
CLAUDE.md and files outside every repository are left alone. Only the edit tools are seen, not a Bash command that writes a file.

It reads the hook's JSON (cwd, session_id, tool_input.command or file_path) on standard input. Exit 2 blocks the command and shows the
reason to Claude; exit 0 leaves it to the normal permission prompts. Other commands, and sessions without a ticket, are left alone,
except that no session edits what only the scripts write in a task folder (RECORD).
When this check itself fails, the command is blocked too, and hooks.json has `onFailure` for when it cannot start or takes too long.

It stops a forgotten or skipped check, not someone who wants past it: a command inside a script or a saved Git alias, a tool other
than Bash and the edit tools, and a worktree whose task folder was deleted are not seen. The approvals in the task folder are still written by Claude, and so
could the records of evidence.py be.
"""

import glob
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_task  # noqa: E402
import feedback  # noqa: E402

TASKS = os.path.join(".tutor-agent", "local", "tasks", "*", "")
# macOS and Windows open TASK.JSON as task.json.
RECORD = re.compile(r"/\.tutor-agent/local/tasks/[^/]+/(?:(?:task|review|feedback)\.json$|runs/)", re.I)
GIT_OPTIONS_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env", "--attr-source"}
SHELLS = {"sh", "bash", "zsh", "dash", "eval"}
MAKES_COMMITS = {"commit", "merge", "rebase", "pull", "cherry-pick", "revert", "am", "reset", "commit-tree", "update-ref",
                 "checkout", "switch"}
READERS = {"echo", "printf", "grep", "rg"}  # their words are text, unless a shell reads the output
# <<'EOF' ... EOF: text, such as a commit message. Without the quotes, the shell still runs the $(...) and `...` in it.
TEXT = re.compile(r"""(?<!<)<<-?[ \t]*(['"]?)([\w-]+)\1[^\n]*\n(?:.*?\n)??[ \t]*\2[ \t]*(?=\n|\)|$)""", re.S)
RUNS_ITS_INPUT = re.compile(r"(?<![.\w-])(?:sh|bash|zsh|dash|xargs|ssh)\b")
EVERYTHING = {"--all", "--branches", "--mirror"}
MAIN_BRANCHES = {"main", "master", "develop", "trunk"}
PUSH_OPTIONS_WITH_VALUE = {"-o", "--push-option", "--receive-pack", "--exec", "--repo"}
# Tutor's commands that change the running site or its settings, and the ones after which the words are somebody else's.
SITE = {"launch", "stop", "restart", "reboot", "upgrade", "do", "init", "delete", "scale", "apply"}  # the last four: k8s
HARMLESS = {"copyfrom", "exec", "hosts", "logs", "run", "start", "status", "wait"}
TUTOR = {"config": {"save", "edit"}, "images": {"build"}, "plugins": {"enable", "disable", "install", "upgrade"},
         "mounts": {"add", "remove"}}
COMPOSE = {"down", "stop", "rm", "kill", "restart", "up", "pause"}
DOCKER = {"stop", "rm", "kill", "restart", "pause"}
ASSIGNED = re.compile(r"([A-Za-z_]\w*)=(.*)", re.S)
REDIRECT = re.compile(r"\d*(>>?|<)")
API_OPTIONS = {"-X", "-f", "-F", "-H", "-q", "-t", "-p", "--method", "--field", "--raw-field", "--input", "--header", "--jq", "--template",
               "--preview", "--hostname", "--cache"}  # of `gh api`, those with a value
EMPTIES = {"flush", "sqlflush", "reset_db"}
MAY_MATTER = re.compile(r"\b(git|gh|tutor|docker|docker-compose|migrate|flush|sqlflush|reset_db)\b")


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
    """The command without the bodies of its here-documents, except those that a shell runs, and what the shell runs in them."""
    def body(found):
        start, end = command.rfind("\n", 0, found.start()) + 1, command.index("\n", found.start())
        if RUNS_ITS_INPUT.search(command[start:end]):
            return found.group()
        # Quotes mean nothing in a here-document: "it's" does not start one.
        runs = [] if found.group(1) else _substitutions(re.sub("['\"]", "", command[end:found.end()]))
        return "\n".join([command[found.start():end], *runs])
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


def _api(rest):
    """(does this `gh api` call change something, its fields as `name=value`, with `--input` for a body in a file). With a field and no method, it
    is a POST. Options are read one by one: the text of a comment may have `-X GET` in it."""
    method, fields, i = "", [], 0
    while i < len(rest):
        short = re.fullmatch(r"-i*([XfFHqtp])=?(.*)", rest[i], re.S)
        name, given, value = ("-" + short.group(1), short.group(2), short.group(2)) if short else rest[i].partition("=")
        if name in API_OPTIONS and not given:
            i += 1
            value = rest[i] if i < len(rest) else ""
        if name in ("-X", "--method"):
            method = value.upper()
        elif name in ("-f", "-F", "--field", "--raw-field"):
            fields.append(value)
        elif name == "--input":
            fields.append(name)
        i += 1
    return method not in ("GET", "HEAD") if method else bool(fields), fields


def _api_publishes(rest):
    """`gh api` that writes a branch, a file or a new pull request. Reading is not."""
    if "graphql" in rest:
        return any("mutation" in word or "=@" in word or word.startswith("--input") for word in rest)
    return _api(rest)[0] and any(re.search(r"repos/[^/]+/[^/]+/(pulls/?$|git/|contents/|merges|merge-upstream)", w) for w in rest)


def _pr_command(rest, group="pr"):
    """What `gh pr` is asked to do, also with options first: "merge" of `pr -R o/r merge 5`. Empty for another command."""
    rest = rest[rest.index(group) + 1:] if group in rest else []
    while rest and rest[0].startswith("-"):
        rest = rest[2:] if rest[0] in ("-R", "--repo") else rest[1:]
    return rest[0] if rest else ""


def _publishes(words):
    for i, word in enumerate(words):
        rest, name = words[i + 1:], os.path.basename(word)
        if name == "git":
            if _git_command(rest)[:1] in (["push"], ["send-pack"]) or any(w.startswith("alias.") for w in rest):
                return True
        elif name == "gh":
            if _pr_command(rest) in ("create", "new"):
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
    out, by_name, unreadable = [], [], []
    for folder in _tasks(places):
        task, _ = check_task._load(folder, "task.json")
        worktree = (task or {}).get("worktree")
        if not isinstance(worktree, dict) or not worktree.get("path"):
            # A file that cannot be read may be any worktree's. One that has no worktree yet, or a folder without the file, such as
            # one from an older version, is only its own name's.
            names = _worktree_names(places, folder)
            if os.path.basename(folder) in names or (names and task is None and os.path.lexists(os.path.join(folder, "task.json"))):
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
        if inside or hidden or (isinstance(root, str) and _same_repository(places, words, worktree)):
            out.append(folder)
        elif named:
            by_name.append(folder)
    # One issue may have the same branch name in two repositories. A plain push from one ticket's worktree is not the other's; with a
    # variable, a backtick or `gh`, which names its repository itself, that is not certain.
    if not out or re.search(r"[$`]|\bgh\b", command):
        out += by_name
    return out, [] if out else unreadable


def _runs(command):
    """The simple commands that run, without redirections and without those that only print their words."""
    found = [words for words in map(_plain, commands(command)) if words]
    shell = any(os.path.basename(word) in SHELLS | {"xargs"} for words in found for word in words)
    return [words for words in found if shell or words[0] not in READERS]


def _values(command):
    """The shell variables that the command itself sets, each to one plain value."""
    values, unclear = {"HOME": os.path.expanduser("~")}, set()
    for words in commands(command):
        for word in words:
            found = ASSIGNED.fullmatch(word)
            if found:
                name, value = found.group(1), _expand(found.group(2), values)
                if "$" in value or "`" in value or values.get(name, value) != value:
                    unclear.add(name)
                values[name] = value
    return {name: value for name, value in values.items() if name not in unclear}


def _expand(word, values):
    """The word with the known variables filled in. The others keep their `$`."""
    return re.sub(r"\$(?:\{(\w+)\}|(\w+))", lambda m: values.get(m.group(1) or m.group(2), m.group()), word)


def _throwaway(root):
    """Is this Tutor root in a folder for temporary files, and so not the running site's?"""
    if not root or "$" in root or "`" in root:
        return False
    root = os.path.realpath(os.path.expanduser(root))
    return any(root.startswith(os.path.realpath(place) + os.sep) for place in (tempfile.gettempdir(), "/tmp"))


def _plain(words):
    """The words without redirections, such as `>/dev/null`."""
    out, skip = [], False
    for word in words:
        found = REDIRECT.match(word)
        if not skip and not found:
            out.append(word)
        skip = bool(found) and found.end() == len(word)
    return out


def _after(words, *names):
    """What follows a program's name, for each time it is one of the words."""
    return [words[i + 1:] for i, word in enumerate(words) if os.path.basename(word) in names]


def _first(words, known):
    """The first of the words that is a known one, and what follows it."""
    return next(((word, words[i + 1:]) for i, word in enumerate(words) if word in known), ("", []))


def site_problems(command):
    """Would it merge, or change the running site?"""
    out, values, exported = [], _values(command), ""
    for words in _runs(command):
        words = [_expand(word, values) for word in words]
        given = next((w.split("=", 1)[1] for w in words if w.startswith("TUTOR_ROOT=")), "")
        exported = given if given and words[0] == "export" else exported
        for rest in _after(words, "gh"):
            if _pr_command(rest) == "merge" or "api" in rest and _api_merges(rest):
                out.append("it merges: a person does that")
            elif "graphql" in rest and any(field == "--input" or field.startswith("query=@") for field in _api(rest)[1]):
                out.append("its query is in a file, so what it does cannot be told: write it in the command")
            elif _finishes(rest):
                out.append("it approves a pull request, or opens one that is not a draft or makes it ready: a person does that")
            elif "api" in rest and _api_writes_a_branch(rest[rest.index("api") + 1:]):
                out.append("it writes a branch through the API: use `git push`")
        for rest in _after(words, "tutor"):
            root = (_option(rest, "--root", "-r") or [given or exported])[0]
            group, rest = _first(rest, {"dev", "local", "k8s", *TUTOR})
            name, rest = _first(rest, TUTOR[group] if group in TUTOR else SITE | HARMLESS | {"dc"})
            if name == "dc":
                name = _first(rest, COMPOSE | {"exec", "run", "logs", "ps", "config"})[0]
            if group in TUTOR and name not in ("install", "upgrade") and _throwaway(root):
                continue  # A changed MFE is built with a Tutor root of its own.
            if name and name not in HARMLESS | {"ps", "config"}:
                out.append(f"`tutor {group} {name}` changes the running site or its settings")
        for rest in _after(words, "docker", "docker-compose"):
            group, after = _first(rest, {"compose", "volume", "system", "exec", "run", "build", *DOCKER})
            if group == "compose" or "docker-compose" in map(os.path.basename, words):
                name = _first(after if group == "compose" else rest, COMPOSE | {"exec", "run", "logs", "ps", "config", "build"})[0]
                if name in COMPOSE:
                    out.append(f"`docker compose {name}` changes the running site")
            elif group in DOCKER:
                named = [w for w in after if not w.startswith("-") and not w.isdigit()]
                if not named or not all(w.startswith("e2e-") for w in named):
                    out.append(f"`docker {group}` on a container that is not an end-to-end one, named e2e-...")
            elif group in ("volume", "system") and {"rm", "prune"} & set(after):
                out.append(f"`docker {group}` deletes data")
        for rest in _after(words, "manage.py", "django-admin"):
            if "migrate" in rest and not {"--plan", "--check", "--help"} & set(rest):
                out.append("it migrates a database")
            if EMPTIES & set(rest):
                out.append("it deletes a database's data")
    return out


PR_CREATE_FLAGS = {"--draft", "--fill", "--fill-first", "--fill-verbose", "--web", "--editor", "--dry-run", "--no-maintainer-edit", "--help"}


def _is_draft(rest):
    """Has this `gh pr create` the option --draft or -d, on, and not as the value of another option?"""
    draft, i = False, 0
    while i < len(rest):
        word = rest[i]
        name, given, value = word.partition("=")
        if name == "--draft":
            draft = not given or value.lower() in ("true", "t", "1")
        elif word.startswith("--"):
            i += not given and name not in PR_CREATE_FLAGS
        elif word.startswith("-"):
            for n, char in enumerate(word[1:], 2):
                if char == "d":
                    draft = word[n:n + 1] != "=" or value.lower() in ("true", "t", "1")
                if char in "aBbFHlmpRrTt=":
                    i += n == len(word) and char != "="  # its value is the next word
                    break
        i += 1
    return draft


def _finishes(rest):
    """Would this `gh` command approve a pull request, make it ready, or open one that is not a draft?"""
    name, text = _pr_command(rest), " ".join(rest)
    if name == "ready":
        return "--undo" not in rest
    if name == "review":
        return any(re.fullmatch(r"--approve(=true)?|-a[a-z]*", word) for word in rest)
    if name in ("create", "new"):
        return not _is_draft(rest)
    if "api" not in rest:
        return False
    if "graphql" in rest:
        return bool(re.search(r"mutation.*(markPullRequestReadyForReview|PullRequestReview\b.*APPROVE)", text, re.S))
    if re.search(r"repos/[^/\s]+/[^/\s]+/pulls/\d+/reviews", text):
        writes, fields = _api(rest)
        return writes and any(field == "--input" or re.match(r"event=(APPROVE\b|@)", field) for field in fields)
    drafts = [field for field in _api(rest)[1] if field.startswith("draft=")]
    return _api_publishes(rest[rest.index("api") + 1:]) and bool(re.search(r"repos/[^/\s]+/[^/\s]+/pulls/?(\s|$)", text)) and drafts[-1:] != ["draft=true"]


def _comments(rest):
    """Would this `gh` command write a comment or a review?"""
    text = " ".join(rest)
    if "api" in rest:
        if "graphql" in rest:
            return bool(re.search(r"mutation.*(Comment|PullRequestReview)", text, re.S))
        return _api(rest)[0] and bool(re.search(r"repos/\S+/(comments|reviews|replies)\b", text))
    name = _pr_command(rest) or _pr_command(rest, "issue")
    return name in ("comment", "review") or name in ("close", "reopen") and any(re.match(r"--comment(=|$)|-d*c", word) for word in rest)


def comment_problems(command, cwd, tasks):
    """For a ticket of somebody else's project: is the text of this comment one that the developer approved?"""
    if not any(check_task.foreign(task) for task in tasks) or not any(_comments(rest) for words in _runs(command) for rest in _after(words, "gh")):
        return []
    approved = {one.get("sha256") for task in tasks for one in task.get("comment_approvals") or []}
    split = parts(command) or []
    if len(split) == 1 and not _expands(command) and "api" not in split[0] and not _option(split[0], "--body", "-b"):
        files = _option(split[0], "--body-file", "-F")
        path = os.path.join(cwd, os.path.expanduser(files[0])) if len(files) == 1 else ""
        if os.path.isfile(path):
            with open(path, "rb") as f:
                if hashlib.sha256(f.read()).hexdigest() in approved:
                    return []
    return ["in somebody else's project a comment is posted only after the developer approved its exact text: show it, save the sha256 of the file in "
            "`comment_approvals` of task.json, then run `gh ... comment <url> --body-file <file>` as a command of its own"]


def thread_problems(command, tasks):
    """A review thread is resolved only when what it asks for is done, and shown to be."""
    if not any("graphql" in rest and re.search(r"\bresolveReviewThread\b", " ".join(rest)) for words in _runs(command) for rest in _after(words, "gh")):
        return []
    return feedback.resolve_problems(tasks, command)


def _api_merges(rest):
    text = " ".join(rest)
    return bool(re.search(r"repos/[^/\s]+/[^/\s]+/(pulls/\d+/merge|merges)\b", text) or
                re.search(r"mutation.*(merge|AutoMerge)", text, re.S))


def _api_writes_a_branch(rest):
    text = " ".join(rest)
    if "graphql" in rest:
        return bool(re.search(r"mutation.*(createCommitOnBranch|(create|update|delete)Refs?\b)", text, re.S))
    return _api_publishes(rest) and not re.search(r"repos/[^/\s]+/[^/\s]+/pulls/?(\s|$)", text)


def _pushes(command, cwd):
    """Each `git push` in the command, as (its folder, or None when that cannot be told, the words after `push`)."""
    out, here, values = [], cwd, _values(command)
    for words in _runs(command):
        words = [_expand(word, values) for word in words]
        if words[0] == "cd":
            here = here and _folder(here, words[1] if len(words) > 1 else "~")
        for rest in _after(words, "git"):
            called = _git_command(rest)
            if called[:1] in (["push"], ["send-pack"]):
                place = here
                for path in _option(rest[:len(rest) - len(called)], "-C"):
                    place = place and _folder(place, path)
                out.append((place, called[1:]))
    return out


def _folder(start, path):
    path = os.path.join(start, os.path.expanduser(path))  # an unknown variable is no folder
    return path if os.path.isdir(path) else None


def _named(words):
    """The words of a push that are not options: the remote, then the refs."""
    named, i = [], 0
    while i < len(words):
        if not words[i].startswith("-"):
            named.append(words[i])
        i += 2 if words[i] in PUSH_OPTIONS_WITH_VALUE else 1
    return named


def _targets(place, words, switches):
    """The branches a push writes to. None among them stands for one that cannot be told."""
    # With --repo, Git still takes the first word as the remote.
    refs = [ref.lstrip("+").split(":")[-1] for ref in _named(words)[1:]]
    current = not switches and place and _git(place, "symbolic-ref", "--short", "--quiet", "HEAD") or None
    if not refs:
        upstream = not switches and place and _git(place, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{push}")
        return [upstream.split("/", 1)[-1] if upstream else current]
    return [current if ref in ("HEAD", "@") else None if "$" in ref or "`" in ref else re.sub(r"^refs/heads/", "", ref) for ref in refs]


def _commits(command, cwd, worktree):
    """The commits that this command pushes from the worktree's repository; an empty text for one that cannot be told."""
    out, ours = [], _git(worktree, "rev-parse", "--path-format=absolute", "--git-common-dir")
    for place, words in _pushes(command, cwd):
        if place and _git(place, "rev-parse", "--path-format=absolute", "--git-common-dir") != ours:
            continue  # another repository, perhaps with a ticket of its own
        refs = [ref.lstrip("+").split(":")[0] for ref in _named(words)[1:]] or ["HEAD"]
        out += [_git(place, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}") if place and ref else "" for ref in refs]
    return out


def push_problems(command, cwd, branch=None):
    """Would a push overwrite, delete or go to a main branch? With `branch`, only that one may be written."""
    out = []
    # After a `git switch` in the same command, the branch of today is not the one that is pushed.
    switches = any(_git_command(rest)[:1] in (["switch"], ["checkout"]) for words in _runs(command) for rest in _after(words, "git"))
    for place, words in _pushes(command, cwd):
        short = "".join(w[1:] for w in words if re.fullmatch(r"-[A-Za-z]+", w))
        if "f" in short or any(w.startswith(("--force", "+")) for w in words):
            out.append("it forces the push, which can overwrite other work")
        if "d" in short or any(w in ("--delete", "--prune") or re.match(r"\+?:.", w) for w in words):
            out.append("it deletes a branch")
        if EVERYTHING & set(words):
            out.append("it pushes every branch")
            continue
        main = _git(place, "symbolic-ref", "--short", "--quiet", "refs/remotes/origin/HEAD").split("/", 1)[-1] if place else ""
        for target in _targets(place, words, switches):
            if target is None:
                out.append("the branch it writes to cannot be told: write the folder and the branch out, without variables")
            elif not target or "*" in target:
                out.append("it pushes every branch that matches")
            elif branch and target != branch:
                out.append(f"it writes to {target}, and this ticket's branch is {branch}")
            elif not branch and target in MAIN_BRANCHES | {main} - {""}:
                out.append(f"it writes to {target}: a change goes there through a pull request")
    return out


def running(cwd, session):
    """{folder: task} for each ticket of the workspace that this session worked on and that is not completed. A cancelled one counts:
    Claude saves that state itself, so it must not lift the limits. A new session has none."""
    here = os.path.realpath(cwd)
    # The session may have been started in a folder next to the workspace, as in ladder.find().
    beside = glob.glob(os.path.join(glob.escape(os.path.dirname(here)), "*", TASKS))
    out = {}
    for folder in _tasks({here}) + [os.path.dirname(path) for path in beside]:
        task, _ = check_task._load(folder, "task.json")
        sessions = (task or {}).get("sessions")
        if session and isinstance(sessions, list) and session in sessions and task.get("state") != "COMPLETED":
            out[folder] = task
    return out


def _problems(folder, command, cwd):
    try:
        found = check_task.check(folder, "pr")
        task, _ = check_task._load(folder, "task.json")
        if found:
            return found
        if check_task.foreign(task):
            return form_problems(command, task)
        if makes_commits(command):
            return ["the same command also changes the commit, after this check: run the two apart"]
        worktree = task["worktree"]["path"]
        commits, checked = _commits(command, cwd, worktree), _git(worktree, "rev-parse", "HEAD")
        out = push_problems(command, cwd, task["worktree"].get("branch")) + feedback.push_problems(folder, commits or [""])  # `gh api` can write it too
        out += [f"it sends {commit[:12] or 'a commit that cannot be told'}, not the commit that was checked, {checked[:12]}: push HEAD of the worktree, "
                "with its folder and the branch written out" for commit in commits if commit != checked]
        if any("api" in rest and _api_writes_a_branch(rest[rest.index("api") + 1:]) for words in _runs(command) for rest in _after(words, "gh")):
            out.append("it writes the branch through GitHub, so nothing says that it is the commit that was checked: use `git push`")
        return out
    except Exception as error:  # pylint: disable=broad-except
        return [f"the check itself failed: {type(error).__name__}: {error}"]


def main():
    try:
        return judge(json.load(sys.stdin))
    except Exception as error:  # pylint: disable=broad-except
        print(f"Not run: the plugin's own check failed ({type(error).__name__}: {error}), so nothing says whether this is allowed. Tell the developer.",
              file=sys.stderr)
        return 2


def _inside(path, folder):
    return path == folder or path.startswith(folder + os.sep)


def edits_a_record(path, cwd):
    """Is this a file of a ticket that only the scripts write? Not verification.json: Claude writes that, and check_task.py compares it with the runs."""
    path = os.path.abspath(os.path.join(cwd, os.path.expanduser(path)))
    return any(RECORD.search(one.replace(os.sep, "/")) for one in (path, os.path.realpath(path)))


def edits_a_checkout(path, cwd, tasks):
    """Is this a repository's file outside the worktrees, in the workspace of one of these tickets or in the ticket's own repository?"""
    if not tasks:
        return False
    path = os.path.realpath(os.path.join(cwd, os.path.expanduser(path)))
    if os.path.basename(path) == "CLAUDE.md" or ".tutor-agent" in path.split(os.sep):
        return False
    place = os.path.dirname(path)
    while not os.path.isdir(place):
        place = os.path.dirname(place)
    common = _git(place, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if not common:
        return False
    known = []
    for folder, task in tasks.items():
        workspace = os.path.realpath(os.path.join(folder, *[os.pardir] * 4))  # .tutor-agent/local/tasks/<ticket>
        known.append((workspace, os.path.realpath((task.get("worktree") or {}).get("path") or os.path.join(workspace, ".worktrees"))))
    if any(_inside(path, worktree) or _inside(path, os.path.join(workspace, ".worktrees")) for workspace, worktree in known):
        return False
    return any(_inside(path, workspace) or os.path.isdir(worktree) and
               _git(worktree, "rev-parse", "--path-format=absolute", "--git-common-dir") == common for workspace, worktree in known)


def judge(data):
    given, cwd, session = data["tool_input"], data["cwd"], data.get("session_id")
    if "command" not in given:
        path = given["file_path"] if "file_path" in given else given["notebook_path"]
        if edits_a_record(path, cwd):
            print(f"Not edited: {path} is what the ticket's checks and approvals rest on, and only the plugin's scripts write it: save_task.py and stage.py for",
                  "task.json, `evidence.py review` for review.json, feedback.py for feedback.json, and `evidence.py run` or `attach` for runs/.",
                  "Do not write it another way. If the file is damaged, show it to the developer.", sep="\n", file=sys.stderr)
            return 2
        if edits_a_checkout(path, cwd, running(cwd, session)):
            print(f"Not edited: {path} is outside the ticket's worktree, in a checkout that the running site may use. Edit the same file in the worktree.",
                  "Before there is a worktree, no code is written. Do not write it another way; if this file has to change, ask the developer.",
                  sep="\n", file=sys.stderr)
            return 2
        return 0
    command = given["command"]
    tasks = running(cwd, session) if MAY_MATTER.search(command) else {}
    if tasks:
        found = site_problems(command) + push_problems(command, cwd) + comment_problems(command, cwd, tasks.values()) + thread_problems(command, tasks)
        if found:
            print("Not run: this session works on a ticket, and there Claude does not do this:", *dict.fromkeys(found),
                  "Do not run it another way. If it is needed, say why, and the developer runs it in a terminal.",
                  sep="\n", file=sys.stderr)
            return 2
    if not publishes(command):
        return 0
    folders, unreadable = tickets(command, cwd, session)
    stopped = {folder: found for folder, found in ((folder, _problems(folder, command, cwd)) for folder in folders) if found}
    for folder, found in stopped.items():
        print(f"Not published: the checks of {folder} are not complete.", *found,
              "Finish them, or ask the developer. Do not publish another way.", sep="\n", file=sys.stderr)
    if stopped:
        return 2
    if unreadable:
        print("Not published: this is a ticket's worktree, but its task.json is missing, broken or has no worktree in it:",
              *unreadable, "Show it to the developer. Do not publish another way.", sep="\n", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
