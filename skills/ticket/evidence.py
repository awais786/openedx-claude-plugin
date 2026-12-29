"""What a ticket's results rest on: runs that this script made and recorded, and the review's findings. Standard library only.

    python3 evidence.py run <task folder> <name> [--at <checkout>] -- <command>   # run it, keep its output, record what it ran on
    python3 evidence.py attach <task folder> <name> <file>   # keep a log that something else wrote, such as e2e-run.log
    python3 evidence.py review <task folder> < review.json    # keep a review's findings, and what became of them
    python3 evidence.py report <task folder>                  # the proof table for the pull request

`run` works on the ticket's worktree, or on another checkout of the same repository with --at. It prints the end of the output and
the run's id, and exits as the command did. The command is run as it is, without a shell, so no pipe can hide its exit code.

runs/<id>.json, next to runs/<id>.log
    executed   true: this script ran the command. false: attached, so nothing here shows that it ran
    command, cwd, exit, started_at, finished_at
    commit, tree   the checkout's HEAD, and the Git tree of its files as they were, with what was not committed
    base, changed  worktree.base, and {file: blob, or null when deleted} for each file that differs from it
    modified   the command changed tracked files, so the result is not for the files in `tree`
    sha256     of the log

review.json
    reviews    [{"head": "<commit reviewed>", "at": "<time>"}]
    findings   [{"id": "F-01", "source", "file": "<path:line, or a commit or PR section>", "severity": one of SEVERITIES, "finding",
                "head": "<commit it was found on>", "disposition": one of DISPOSITIONS, "reason", "evidence", "commit"}]
    `review` reads {"head": "<commit>", "findings": [...]}: one without an id is new, and one with an id says what became of it. What was
    found is never changed or removed. `head` says that a review of that commit was done: it goes with new findings or an empty list.

It shows that a command ran, on which files, and what it printed. It cannot show that a test asks the right question: that is for the
review and for people. The files are plain text that Claude could write by hand; it catches a mistake, not a forgery.
"""

import argparse
import datetime
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile

SEVERITIES = ("blocker", "major", "minor")
DISPOSITIONS = ("open", "fixed", "rejected", "left")
FOUND = ("source", "file", "severity", "finding")
DECIDED = ("disposition", "reason", "evidence", "commit")
TEST_FILE = re.compile(r"(^|/)(tests?|__tests__|__snapshots__|__mocks__)/|(^|/)(test_[^/]*\.py|[^/]*_test\.py|tests\.py|conftest\.py|[^/]*\.(test|spec)\.\w+)$")
COLOUR = re.compile(r"\x1b\[[0-9;]*m")
# The last lines of pytest, unittest, Jest, node --test and Karma.
SOME_RAN = re.compile(r"\b[1-9]\d* passed\b|^Ran [1-9]\d* tests?\b|^(?:ℹ|#) pass [1-9]|\bExecuted [1-9]\d* of\b", re.M)
SOME_FAILED = re.compile(r"^(?:=+ )?(?=\d+ \w+.* in [\d.]+)(?:\d+ \w+, )*[1-9]\d* (?:failed|errors?)\b|^(?:FAILED|ERROR) \S+\.py\b|^FAILED \(|"
                         r"^Tests:\s+[1-9]\d* failed|^(?:ℹ|#) fail [1-9]|^E2E (?:FAIL|UNEXPECTED)\b", re.M)
NOT_THERE = re.compile(r"\b(?:ImportError|ModuleNotFoundError|NameError)\b")
WORDS = {"PASSED": "passed", "ok": "passed", "✓": "passed", "√": "passed", "✔": "passed", "FAILED": "failed", "FAIL": "failed",
         "✕": "failed", "×": "failed", "✖": "failed", "ERROR": "error", "XPASS": "error", "unexpected success": "error"}


def says(text, words=2):
    """Is it more than a placeholder such as "x" or "ok"? Whether it is true, or a good reason, is for people."""
    return isinstance(text, str) and len(text.strip()) >= 8 and len(re.findall(r"\w+", text)) >= words


def _now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _git(path, *args, env=None):
    """Its output, or None when Git refuses."""
    r = subprocess.run(["git", "-C", path, *args], capture_output=True, text=True, check=False, env={**os.environ, **(env or {})})
    return r.stdout.strip() if r.returncode == 0 else None


def _read(folder, name):
    with open(os.path.join(folder, name), encoding="utf-8", errors="replace") as f:
        return f.read()


def _write(path, value):
    handle, temp = tempfile.mkstemp(dir=os.path.dirname(path), suffix=".tmp")
    with os.fdopen(handle, "w", encoding="utf-8") as f:
        json.dump(value, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(temp, path)


# Recording


class _Files:
    """The files of a checkout as a Git tree, also those that are not committed. The checkout's own index is not touched."""

    def __init__(self, path):
        self.top = _git(path, "rev-parse", "--show-toplevel")
        self.temp = tempfile.TemporaryDirectory()
        self.env = {"GIT_INDEX_FILE": os.path.join(self.temp.name, "index")}
        index = _git(self.top, "rev-parse", "--path-format=absolute", "--git-path", "index")
        if index and os.path.exists(index):
            shutil.copy2(index, self.env["GIT_INDEX_FILE"])  # with its time: Git looks closer at files edited in the same second

    def tree(self, *which):
        if _git(self.top, "add", *which, env=self.env) is None:
            raise ValueError(f"Git cannot read the files of {self.top}")
        return _git(self.top, "write-tree", env=self.env)


def _changed(path, old, new):
    """{file: its new blob, or None when it was deleted}"""
    fields = (_git(path, "diff-tree", "-r", "-z", "--no-renames", old, new) or "").split("\0")
    return {name: None if meta.split()[4] == "D" else meta.split()[3] for meta, name in zip(fields[::2], fields[1::2])}


def _worktree(folder):
    task = json.loads(_read(folder, "task.json"))
    worktree = task.get("worktree") or {}
    if not os.path.isdir(worktree.get("path") or "") or not worktree.get("base"):
        raise ValueError("task.json has no worktree with a path and a base: save it first")
    return worktree


def _new_id(folder, name):
    """A number nobody has, also when two runs start together."""
    if not re.fullmatch(r"[\w-]+", name):
        raise ValueError(f"{name!r}: use letters, digits, - and _ for the name")
    os.makedirs(os.path.join(folder, "runs"), exist_ok=True)
    number = 1
    while True:
        try:
            open(os.path.join(folder, "runs", f"{name}-{number}.log"), "x", encoding="utf-8").close()
            return f"{name}-{number}"
        except FileExistsError:
            number += 1


def record(folder, name, command=None, at=None, log=None):
    """Run the command, or attach the log, and return the saved record."""
    worktree = _worktree(folder)
    path = os.path.realpath(at or worktree["path"])
    where = ("rev-parse", "--path-format=absolute", "--git-common-dir")
    if not os.path.isdir(path) or not _git(path, *where) or _git(path, *where) != _git(worktree["path"], *where):
        raise ValueError(f"{path} is not a checkout of the ticket's repository")
    if command:
        cwd, words = os.path.realpath(os.getcwd()), " ".join(command)
        if not (cwd + os.sep).startswith(path + os.sep) and path not in words and (at or worktree["path"]) not in words:
            raise ValueError(f"the command does not name {path} and is not started in it, so it would test other files")
    elif not says(_read(os.path.dirname(os.path.abspath(log)), os.path.basename(log))):
        raise ValueError(f"{log} is empty")
    files = _Files(path)
    tree = files.tree("-A")
    run = {"executed": bool(command), "command": command, "cwd": os.getcwd(), "commit": _git(path, "rev-parse", "HEAD"), "tree": tree,
           "base": worktree["base"], "changed": _changed(path, worktree["base"], tree), "started_at": _now()}
    run = {"id": _new_id(folder, name), **run}
    saved = os.path.join(folder, "runs", run["id"] + ".log")
    if command:
        with open(saved, "w", encoding="utf-8") as f:
            f.write("$ " + " ".join(command) + "\n")
            f.flush()
            run["exit"] = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT, check=False).returncode
        run["modified"] = files.tree("-u") != tree
    else:
        shutil.copyfile(log, saved)
    with open(saved, "rb") as f:
        run["sha256"] = hashlib.sha256(f.read()).hexdigest()
    run["finished_at"] = _now()
    _write(os.path.join(folder, "runs", run["id"] + ".json"), run)
    return run


def load_review(folder):
    if not os.path.exists(os.path.join(folder, "review.json")):
        return {"reviews": [], "findings": []}
    return json.loads(_read(folder, "review.json"))


def save_review(folder, change):
    """Add findings, or say what became of them. The reasons it was not saved; an empty list means it was."""
    review = load_review(folder)
    known, wrong = {f["id"]: f for f in review["findings"]}, []
    if not isinstance(change, dict) or not isinstance(change.get("findings"), list) or not all(isinstance(f, dict) for f in change["findings"]):
        return ['give {"head": "<commit>", "findings": [...]}, with an empty list when the review found nothing']
    if change.get("head"):
        if change["findings"] and all(given.get("id") for given in change["findings"]):
            return ["this only says what became of findings: leave head out. After a new review, give head with what it found, or an empty list"]
        review["reviews"].append({"head": change["head"], "at": _now()})
    for given in change["findings"]:
        finding = known.get(given.get("id"))
        name = given.get("id") or str(given.get("finding"))[:60]
        if given.get("id") and not finding:
            wrong.append(f"{name}: there is no such finding; leave the id out of a new one")
            continue
        if finding:
            other = [key for key in FOUND if key in given and given[key] != finding[key]]
            if other:
                wrong.append(f"{name}: {', '.join(other)} of a finding cannot be changed; say why in reason")
        else:
            finding = {"id": f"F-{len(review['findings']) + 1:02}", **{key: given.get(key) for key in FOUND}, "head": change.get("head"),
                       "disposition": "open"}
            if not all(isinstance(finding[key], str) and finding[key].strip() for key in FOUND) or finding["severity"] not in SEVERITIES:
                wrong.append(f"{name}: needs {', '.join(FOUND)}, with a severity of {', '.join(SEVERITIES)}")
            if not change.get("head"):
                wrong.append(f"{name}: a new finding needs head, the commit that was reviewed")
            review["findings"].append(finding)
        finding.update({key: given[key] for key in DECIDED if key in given})
        if finding["disposition"] not in DISPOSITIONS:
            wrong.append(f"{name}: disposition {finding['disposition']!r} is not one of {', '.join(DISPOSITIONS)}")
    if not wrong:
        _write(os.path.join(folder, "review.json"), review)
    return wrong


# Reading a log


def _same_file(seen, name, known=()):
    """Is the path in a log or a command this file of the repository? It may be named from the root of the disk, from another folder
    (`../../mnt/app/tests/test_x.py`), or from a folder inside the repository, unless that is another of its files (`known`)."""
    short, full = ([part for part in path.split("/") if part not in ("", ".", "..")] for path in (seen, name))
    if short == full or not short or "/".join(short) in known:
        return bool(short) and short == full
    if len(short) < len(full):
        return full[-len(short):] == short
    return seen.startswith(("/", "../")) and short[-len(full):] == full


def _unittest_name(method, where):
    """`tests/test_x.py::C::test_y`, of the `test_y (tests.test_x.C.test_y)` that unittest prints; before Python 3.11 without the last part."""
    parts = where.split(".")
    parts = parts[:-1] if len(parts) > 2 and parts[-1] == method else parts
    return "/".join(parts[:-1]) + f".py::{parts[-1]}::{method}"


def _same_test(seen, test, known=()):
    (file, _, name), (other_file, _, other_name) = seen.partition("::"), test.partition("::")
    return name == other_name and _same_file(file, other_file, known)


def _pytest_failure(log, name, reason):
    """What a FAILED of pytest means. Its reason is cut off when the line is wider than the terminal: then the traceback has it."""
    kind = re.match(r"\s+- ([\w.]*(?:Error|Exception|Failure|Timeout)|assert\b)", reason)
    if not kind:
        title = re.escape(name.replace("::", "."))
        section = re.search(rf"^_+ {title}(?:\[.*?\])? _+$(.*?)(?=^_{{3,}}|^={{3,}}|\Z)", log, re.M | re.S)
        found = re.findall(r"^E\s+([\w.]*(?:Error|Exception)\w*)\b|^\S+:\d+: (\w+)$", section.group(1), re.M) if section else []
        if not found:
            return "failed" if section and re.search(r"^E\s", section.group(1), re.M) or re.match(r"\s+- .*[^.]$", reason) else "unclear"
        return "error" if NOT_THERE.search("".join(found[-1])) else "failed"
    return "error" if NOT_THERE.search(kind.group(1)) else "failed"


def _unittest_failures(log):
    """[(FAIL or ERROR, method, where, its traceback)] of the list that unittest prints at the end. A failed subTest is only there."""
    return re.findall(r"^(FAIL|ERROR): (\w+) \(([\w.]+)\)(.*?)(?=^={10,}|^(?:FAIL|ERROR): \w+ \(|^Ran \d+ test|\Z)", log, re.M | re.S)


def _jest_files(log):
    """[(PASS or FAIL, file, what Jest prints of it)]"""
    return re.findall(r"^(PASS|FAIL) (\S+\.\w+)(?: \([\d.]+ m?s\))?$(.*?)(?=^(?:PASS|FAIL) \S+\.\w+|\Z)", log, re.M | re.S)


def outcome(log, test, known=()):
    """What the log says of one test, named `<path>::<name>`: passed, failed, error (it could not run), unclear (it failed, and the log does
    not say why), skipped, or None when it is not there. `known`: the repository's files of the same name."""
    path, _, name = test.partition("::")
    base, last, seen, listed = os.path.basename(path), name.split("::")[-1], set(), set()
    log = COLOUR.sub("", log)
    pytest = rf"(\S*{re.escape(base)})::{re.escape(name)}" + r"(?:\[.*?\])?(?=\s|$)"
    for line in log.splitlines():
        end = re.search(rf"^(PASSED|FAILED|ERROR|SKIPPED|XFAIL|XPASS)\s+{pytest}(.*)", line)
        found = re.search(rf"^{pytest}.*?\s(PASSED|FAILED|ERROR|SKIPPED|XFAIL|XPASS)\b", line)
        unread = re.search(rf"^ERROR\s+(\S*{re.escape(base)})(?:\s|$)", line)
        if end and _same_file(end.group(2), path, known):
            listed.add(_pytest_failure(log, name, end.group(3)) if end.group(1) == "FAILED" else WORDS.get(end.group(1), "skipped"))
        elif found and _same_file(found.group(1), path, known):
            seen.add(_pytest_failure(log, name, "") if found.group(2) == "FAILED" else WORDS.get(found.group(2), "skipped"))
        elif unread and _same_file(unread.group(1), path, known):
            seen.add("error")  # the file could not be read, so none of its tests ran
    for word, method, where, trace in _unittest_failures(log):
        if _same_test(_unittest_name(method, where), test, known):
            raised = re.findall(r"^([A-Za-z_][\w.]*)(?::|$)", trace, re.M)
            could_not = not raised or NOT_THERE.search(raised[-1]) or re.search(r"\bin (?:async)?setUp\b", trace)
            listed.add("error" if word == "ERROR" and could_not else "failed")
    # What the test itself prints comes between its name and its result.
    for where, printed in re.findall(rf"^{re.escape(last)} \(([\w.]+)\)(?:\n[^\n]*?)? \.\.\. (.*?)(?=^\w+ \([\w.]+\)|^[=-]{{10,}}|\Z)", log, re.M | re.S):
        words = re.findall(r"^(ok|FAIL|ERROR|skipped|expected failure|unexpected success)\b", printed, re.M)
        if words and _same_test(_unittest_name(last, where), test, known):
            seen.add(WORDS.get(words[-1], "skipped"))
    stem = re.escape(os.path.splitext(base)[0])
    if re.search(rf"_FailedTest\b.*\b{stem}\b|^ERROR: .*\b{stem}\b.*_FailedTest", log, re.M):
        seen.add("error")
    files = _jest_files(log)
    mine = [text for _, file, text in files if _same_file(file, path, known)] if files else [log] if base in log else []
    marks = [mark for text in mine for mark in re.findall(rf"^\s*(✓|√|✔|✕|×|✖|○)\s+{re.escape(last)}(?=\s*(?:\(|$))", text, re.M)]
    if len(marks) == 1:  # two tests with one title cannot be told apart
        seen.add(WORDS.get(marks[0], "skipped"))
    if files and any(re.search(r"^\s*● Test suite failed to run", text, re.M) for text in mine):
        seen.add("error")
    # The list at the end says why a test failed, and the lines while it runs do not.
    return next((word for word in ("failed", "error", "unclear", "skipped", "passed") if word in (listed or seen)), None)


def failures(log):
    """The tests that failed, as `<path>::<name>`, from the list that pytest -rfE, unittest or Jest prints."""
    log = COLOUR.sub("", log)
    jest = [f"{file}::{title.replace(' › ', '::')}" for word, file, text in _jest_files(log) if word == "FAIL"
            for title in re.findall(r"^\s*● (.+?)\s*$", text, re.M) if title != "Console"]
    return re.findall(r"^(?:FAILED|ERROR) (\S+\.py\S*)", log, re.M) + \
        [_unittest_name(method, where) for _, method, where, _ in _unittest_failures(log)] + list(dict.fromkeys(jest))


# The repository's own commands

CHANGED_FILES = "<changed files>"
SHELLS = {"sh", "bash", "zsh", "dash"}
PRINTS = {"echo", "printf", "true", ":"}
# Options that change what is printed or where, not which tests run.
SAME_TESTS = re.compile(r"-(q+|v+|r[A-Za-z]+)|--(verbose|quiet|ci|create-db|reuse-db|show-diff-on-failure|cov\S*)?|"
                        r"--(tb|color|durations|ds|rootdir|junitxml)=\S+")


def _simple(script):
    """[(words, the `&&`, `;` or `|` after them)] of a shell script. Empty when it cannot be split."""
    lexer = shlex.shlex(re.sub(r"\d?>&\d", " ", script.replace("\\\n", " ")), posix=True, punctuation_chars=";&|()\n")
    lexer.whitespace, lexer.whitespace_split, lexer.commenters = " \t\r", True, ""
    out, words = [], []
    try:
        for word in lexer:
            if word and set(word) <= set(";&|()\n"):
                out.append((words, word))
                words = []
            else:
                words.append(word)
    except ValueError:
        return []
    return [one for one in [*out, (words, "")] if one[0] or one[1] != ""]


def _ran(command):
    """The same for a recorded command, with what a shell in it was given to run."""
    out = [(command, "")]
    for i, word in enumerate(command[:-2]):
        if os.path.basename(word) in SHELLS and re.fullmatch(r"-[a-z]*c", command[i + 1]):
            out += _simple(command[i + 2])
    return out


def not_run(saved, command, files):
    """Why this recorded command is not the saved one, run in full with its failure showing; None when it is."""
    ran, last = _ran(command), None
    for wanted, _ in _simple(saved.replace(CHANGED_FILES, " \0 ")):
        each = wanted[-1:] == ["\0"]
        wanted, last = wanted[:-1] if each else wanted, f"did not run `{saved}`"
        for i, (words, _) in enumerate(ran):
            at = next((n for n in range(len(words) - len(wanted) + 1) if words[n:n + len(wanted)] == wanted), None)
            if at is None or words[0] in PRINTS:
                continue
            more = re.sub(r"(^| )-p no:cacheprovider(?= |$)", "", " ".join(words[at + len(wanted):])).split()
            other = [word for word in more if not SAME_TESTS.fullmatch(word)]
            if each:
                left = [name for name in files if not any(_same_file(word, name, set(files)) for word in other)]
                last = f"ran `{' '.join(wanted)}` without {', '.join(left[:3])}, which changed" if left else None
            else:
                last = f"adds {', '.join(other[:3])} to `{saved}`: run it as the repository does" if other else None
            if last is None and i and any(after not in ("&&", "") for _, after in ran[i:]):
                last = f"hides whether `{saved}` failed: only `&&` may follow it"
            if last is None:
                break
        if last:
            return last
    return None if saved.strip() else "has no command to compare with"


# Checking


class _Proof:
    """The recorded runs of one ticket, held against the commit that will be published."""

    def __init__(self, folder, task):
        worktree = task["worktree"]
        self.folder, self.path, self.base = folder, worktree["path"], worktree["base"]
        self.commands = task.get("commands") or {}
        self.head, self.tree = _git(self.path, "rev-parse", "HEAD"), _git(self.path, "rev-parse", "HEAD^{tree}")
        self.commits = set((_git(self.path, "rev-list", f"{self.base}..HEAD") or "").split())

    def named(self, name):
        """The files of the commit with the same last name."""
        base = os.path.basename(name)
        every = (_git(self.path, "ls-tree", "-r", "-z", "--name-only", "HEAD") or "").split("\0")
        return {one for one in every if os.path.basename(one) == base}

    def blob(self, name):
        return _git(self.path, "rev-parse", "--verify", "--quiet", f"HEAD:{name}")

    def load(self, rid):
        """(record, log, problem) of a run whose files are whole."""
        if not isinstance(rid, str) or not re.fullmatch(r"[\w-]+", rid):
            return None, "", "names no run: make one with `evidence.py run`"
        try:
            run, log = json.loads(_read(self.folder, f"runs/{rid}.json")), _read(self.folder, f"runs/{rid}.log")
            with open(os.path.join(self.folder, "runs", rid + ".log"), "rb") as f:
                same = hashlib.sha256(f.read()).hexdigest() == run["sha256"]
        except (OSError, ValueError, KeyError, TypeError):
            return None, "", f"names run {rid}, whose record or log is missing or broken: run it again"
        if not log.strip():
            return None, "", f"names run {rid}, whose log is empty"
        log = log.partition("\n")[2] if run.get("executed") else log  # without the command itself
        return (run, log, None) if same else (None, "", f"names run {rid}, whose log was changed after the run: run it again")

    def files(self):
        """The files of the change that still exist, without those that a merge of the base branch brought in."""
        still = _git(self.path, "diff", "--name-only", "--diff-filter=d", "--no-renames", "-z", self.base, "HEAD") or ""
        log = _git(self.path, "log", "--first-parent", "--no-merges", "--no-renames", "--name-only", "--format=", "-z", f"{self.base}..HEAD") or ""
        return sorted({name.strip("\n") for name in log.split("\0")} & set(still.split("\0")) - {""})

    def not_the_repositorys(self, cid, run):
        """Why this run is not the repository's own suite or lint, as task.json has it from the start."""
        if cid == "migrations":
            words = " ".join(run["command"])
            return None if "makemigrations" in words and "--check" in words else f"rests on {run['id']}, which did not run `makemigrations --check`"
        if cid not in ("unit_tests", "lint"):
            return None
        saved = self.commands.get(cid) or {}
        text, source = saved.get("run") or "", saved.get("source")
        if not text.strip():
            return f"has nothing to be compared with: commands.{cid} is not saved in task.json (`run` and `source`)"
        if not self._line(source) and (re.search(r":\d+", str(source)) or not says(source, 3)):
            return f"has commands.{cid} from {source!r}, which does not say where in the repository it is: `<file>:<line>`, or why there is none"
        if cid == "unit_tests" and any("::" in word or word == "-k" or TEST_FILE.search(word) and re.search(r"\.\w+$", word) for word in text.split()):
            return f"has commands.unit_tests `{text}`, which is a part of the suite: save the command for all of it"
        wrong = not_run(text, run["command"], self.files())
        return wrong and f"rests on {run['id']}, which {wrong}"

    def on_head(self, rid, executed=True):
        """The same, for a run on exactly the commit that will be published."""
        run, log, wrong = self.load(rid)
        if wrong:
            return run, log, wrong
        if executed and not run.get("executed"):
            return None, "", f"rests on {rid}, a log that was attached: only a command that `evidence.py run` ran shows this"
        if run.get("commit") != self.head:
            return None, "", f"rests on {rid}, which ran on commit {str(run.get('commit'))[:12]}, and the worktree is at {self.head[:12]}: run it again"
        if run.get("tree") != self.tree or run.get("modified"):
            return None, "", f"rests on {rid}, which ran with files that are not in the commit: commit them, and run it again"
        return run, log, None

    def without_change(self, rid):
        """The same, for a run on the code from before the change. Only test files may differ from worktree.base."""
        run, log, wrong = self.load(rid)
        if wrong:
            return run, log, wrong
        if not run.get("executed") or run.get("base") != self.base or not isinstance(run.get("changed"), dict):
            return None, "", f"baseline {rid} was not run by `evidence.py run` against worktree.base"
        code = sorted(name for name in run["changed"] if not TEST_FILE.search(name))
        if code:
            return None, "", f"baseline {rid} already had the change in {', '.join(code[:3])}: run the tests on worktree.base, with only the tests added"
        return run, log, None

    def requirement(self, entry):
        """(status, problem) of one that says PASS."""
        test, note = entry.get("test"), entry.get("baseline_note")
        if not test:
            if not says(entry.get("no_test"), 3):
                return None, "names no test (`<path>::<name>`), and no_test does not say why there is none"
            run, log, wrong = self.on_head(entry.get("run"), executed=False)
            if wrong or not re.search(rf"\b{re.escape(entry['id'])}\b", log):
                return None, wrong or f"is not named in the log of {entry.get('run')}"
            if run.get("exit") or SOME_FAILED.search(COLOUR.sub("", log)):
                return None, f"rests on {run['id']}, which failed (exit code {run.get('exit')})"
            return "PASS, without a test" if run["executed"] else "PASS as reported, without a test", None
        if not isinstance(test, str) or "::" not in test:
            return None, f"has test {test!r}: write `<path in the repository>::<name>`"
        name = test.partition("::")[0]
        blob = self.blob(name)
        if not blob or not TEST_FILE.search(name):
            return None, f"names {name}, which is not a test file in the commit"
        _, log, wrong = self.on_head(entry.get("run"))
        if wrong:
            return None, wrong
        known = self.named(name)
        now = outcome(log, test, known)
        if now != "passed":
            return None, f"has test {test}, which {'is not in' if now is None else now + ' in'} the log of {entry.get('run')}" + \
                (": have the runner list each test (pytest -rA, unittest -v, jest --verbose)" if now is None else "")
        run, log, wrong = self.without_change(entry.get("baseline_run"))
        if wrong:
            return None, "has no usable baseline_run: " + wrong
        if run["changed"].get(name, _git(self.path, "rev-parse", "--verify", "--quiet", f"{self.base}:{name}")) != blob:
            return None, f"has test {test}, and {name} changed after baseline {run['id']}: run today's test on worktree.base"
        before = outcome(log, test, known)
        if before == "failed":
            return "Verified PASS", None
        if before == "unclear":
            return None, f"has test {test}, which failed in baseline {run['id']}, and the log does not say why: run it again with its traceback (pytest --tb=short)"
        if before not in ("passed", "error"):
            return None, f"has test {test}, which {'is not in' if before is None else before + ' in'} the log of baseline {run['id']}"
        if says(note, 3):
            return f"PASS, but the test {'also passes' if before == 'passed' else 'could not run'} without the change", None
        return None, f"has test {test}, which " + ("also passes without the change, so it proves nothing about it" if before == "passed" else
                                                   "stopped on an error without the change, not on the missing behaviour") + \
            ": correct the test, or say why in baseline_note"

    def check(self, entry, requirements=()):
        """The problem with a check that says PASS."""
        cid = entry["id"]
        if cid == "review":
            return None  # findings() looks at it
        run, log, wrong = self.on_head(entry.get("run"), executed=cid != "e2e")
        if wrong:
            return wrong
        tests, clean = cid in ("unit_tests", "studio_tests"), COLOUR.sub("", log)
        if tests and not SOME_RAN.search(clean):
            return f"rests on {run['id']}, whose log does not show that any test ran"
        if tests and entry.get("failed_before"):
            return self._failed_before(entry, run, log) or self.not_the_repositorys(cid, run)
        if run.get("exit") or (tests or cid == "e2e") and SOME_FAILED.search(clean):
            return f"says PASS, and {run['id']} failed (exit code {run.get('exit')}): read runs/{run['id']}.log"
        if cid == "e2e":
            left = entry.get("not_end_to_end") if isinstance(entry.get("not_end_to_end"), dict) else {}
            named = [rid for rid in requirements if re.search(rf"\b{re.escape(rid)}\b", clean)]
            missing = [rid for rid in requirements if rid not in named and not says(left.get(rid), 3)]
            if missing:
                return f"rests on {run['id']}, whose log does not name {', '.join(missing)}: check it, or say why not in not_end_to_end"
            if not named:
                return f"rests on {run['id']}, whose log names no requirement at all: that is NOT_APPLICABLE or NOT_RUN, not PASS"
        return self.not_the_repositorys(cid, run)

    def _failed_before(self, entry, run, log):
        names, failed = entry["failed_before"], failures(log)
        if not failed and run.get("exit"):
            return f"has failed_before, and the log of {run['id']} does not list what failed: use pytest -rfE, unittest or Jest"
        new = [one for one in failed if not any(_same_test(one, name, self.named(name.partition("::")[0])) for name in names)]
        if new:
            return f"says PASS, and {', '.join(new[:3])} failed in {run['id']}, which failed_before does not name"
        before, log, wrong = self.without_change(entry.get("baseline_run"))
        if wrong:
            return "has failed_before without a usable baseline_run: " + wrong
        earlier = failures(log)
        fine = [name for name in names if not any(_same_test(one, name, self.named(name.partition("::")[0])) for one in earlier)]
        return f"has failed_before, and {', '.join(fine[:3])} did not fail in baseline {before['id']}" if fine else None

    def _after(self, commit, found):
        """Is it one of this change's commits, and newer than the one the finding is about?"""
        commit, found = (_git(self.path, "rev-parse", "--verify", "--quiet", f"{one}^{{commit}}") for one in (commit, found))
        return commit in self.commits and found and commit != found and _git(self.path, "merge-base", "--is-ancestor", found, commit) is not None

    def findings(self, waived, passed=True):
        """The problems with the review's record. What it found counts also when the review itself did not pass."""
        review, out = load_review(self.folder), []
        if passed and self.head not in [one.get("head") for one in review["reviews"]]:
            out.append(f"check review: review.json has no review of {self.head[:12]}: save its findings with `evidence.py review`, or an empty list")
        for one in review["findings"]:
            text, state = f"finding {one['id']} ({one['severity']}, {one['file']})", one["disposition"]
            small, prose = one["severity"] == "minor", re.match(r"(PR|pull request)\b", one["file"], re.I)
            if state == "open":
                out.append(f"{text} is open: fix it, or say why not")
            elif state == "fixed" and not prose and not self._after(one.get("commit"), one.get("head")):
                out.append(f"{text} is fixed, and {one.get('commit')!r} is not a commit of this change made after {str(one.get('head'))[:12]}")
            elif (state != "fixed" or prose) and not says(one.get("reason"), 3):
                out.append(f"{text} is {state} without a reason")
            elif state == "rejected" and not small and not self._line(one.get("evidence"), True) and one["id"] not in waived:
                out.append(f"{text} is rejected without evidence: name the `path:line` in the commit that shows it does not hold, or in another "
                           "repository with its full path")
            elif state == "left" and not small and one["id"] not in waived:
                out.append(f"{text} is left: only a minor one may be, unless the developer waives {one['id']}")
        return out

    def _line(self, text, elsewhere=False):
        """Does it name a line that exists, in the commit or, by its full path, in a file elsewhere?"""
        for name, line in re.findall(r"([\w./@~-]+):(\d+)", str(text or "")):
            path = os.path.expanduser(name)
            code = _git(self.path, "show", f"HEAD:{name}")
            if elsewhere and os.path.isabs(path) and os.path.isfile(path):
                with open(path, encoding="utf-8", errors="replace") as f:
                    code = f.read()
            if 0 < int(line) <= len((code or "").splitlines()):
                return True
        return False


def _waived(task):
    return {w.get("check") for w in task.get("waivers") or [] if w.get("plan_version") == task.get("plan_version") and says(w.get("reason"), 3)}


def problems(folder, task, verification, docs_only=False):
    """What the results say and the records do not show. A result that is not PASS is left to check_task.py."""
    proof, waived, out, statuses = _Proof(folder, task), _waived(task), [], []
    for entry in verification.get("requirements") or []:
        if entry.get("result") == "PASS" and not docs_only:
            status, wrong = proof.requirement(entry)
            statuses.append(status)
            out += [f"requirement {entry.get('id')} {wrong}"] if wrong else []
    if not docs_only and not statuses:
        out.append("no requirement says PASS, so nothing shows that the change works. This cannot be waived")
    elif not docs_only and None not in statuses and "Verified PASS" not in statuses and "baseline" not in waived:
        out.append("no requirement has a test that failed without the change: write one, or the developer waives `baseline`")
    for entry in verification.get("checks") or []:
        if entry.get("result") == "PASS":
            wrong = proof.check(entry, task.get("requirements") or [])
            out += [f"check {entry.get('id')} {wrong}"] if wrong else []
    reviewed = any(entry.get("id") == "review" and entry.get("result") == "PASS" for entry in verification.get("checks") or [])
    return out + proof.findings(waived, reviewed)


# The proof table


def _cell(text):
    return " ".join(str(text or "").split()).replace("|", "\\|").replace(os.path.expanduser("~") + os.sep, "~/")


def report(folder, task, verification, docs_only=False):
    proof, waived = _Proof(folder, task), _waived(task)

    def command(rid):
        run, _, wrong = proof.load(rid)
        if wrong or not run.get("command"):
            return "" if wrong else f"attached log {rid}"
        words = " ".join(run["command"])
        for path, short in ((proof.path, "<worktree>"), (os.path.realpath(proof.path), "<worktree>"), (os.path.expanduser("~"), "~")):
            words = words.replace(path, short)
        return f"`{words}`, exit {run['exit']}"
    rows = ["| What | Status | Evidence |", "|---|---|---|"]
    for kind in ("requirements", "checks"):
        for entry in verification.get(kind) or []:
            result, why = entry.get("result"), entry.get("reason")
            if result != "PASS":
                status = "Verified FAIL" if result == "FAIL" and not proof.load(entry.get("run"))[2] else str(result)
                if entry.get("id") in waived and result != "FAIL":
                    status = f"WAIVED ({result})"
                    why = next(w["reason"] for w in task["waivers"] if w.get("check") == entry["id"] and says(w.get("reason"), 3))
                rows.append(f"| {_cell(entry.get('id'))} | {status} | {_cell(why or entry.get('evidence'))} |")
                continue
            if kind == "requirements":
                status, wrong = ("PASS as reported, documents only", None) if docs_only else proof.requirement(entry)
            else:
                wrong = proof.check(entry, task.get("requirements") or []) or \
                    (next(iter(proof.findings(waived)), None) if entry.get("id") == "review" else None)
                status = "PASS as reported" if entry.get("id") == "review" or not (proof.load(entry.get("run"))[0] or {}).get("executed") else "Verified PASS"
            parts = [entry.get("test") and f"`{entry['test']}`", entry.get("evidence"), entry.get("no_test"), entry.get("baseline_note"),
                     command(entry.get("run")), kind == "checks" and entry["id"] in proof.commands and f"from {proof.commands[entry['id']].get('source')}",
                     entry.get("failed_before") and "failed before the change too: " + ", ".join(entry["failed_before"]),
                     entry.get("not_end_to_end") and "not end to end: " + "; ".join(f"{rid}, {why}" for rid, why in entry["not_end_to_end"].items())]
            rows.append(f"| {_cell(entry.get('id'))} | {f'NOT PROVED: {_cell(wrong)}' if wrong else status} | {_cell('; '.join(filter(None, parts)))} |")
    for name, stage in (task.get("stages") or {}).items():
        if stage.get("status") == "skipped":
            rows.append(f"| stage {name} | SKIPPED | {_cell(stage.get('reason'))} |")
    if "baseline" in waived:
        rows.append("| baseline | WAIVED | no test was seen to fail without the change |")
    found = load_review(folder)["findings"]
    if found:
        rows += ["", "| Review finding | Where | Severity | Outcome | Why |", "|---|---|---|---|---|"]
    for one in sorted(found, key=lambda f: (f["disposition"] == "fixed", SEVERITIES.index(f["severity"]))):
        why = "; ".join(filter(None, (one.get("reason"), one.get("evidence"), str(one.get("commit") or "")[:12])))
        rows.append(f"| {one['id']} {_cell(one['finding'])} | {_cell(one['file'])} | {one['severity']} | {one['disposition']} | {_cell(why)} |")
    return "\n".join(rows)


def main(argv):
    command = None
    if "--" in argv:
        argv, command = argv[:argv.index("--")], argv[argv.index("--") + 1:]
    ap = argparse.ArgumentParser(description="Record what a ticket's results rest on")
    ap.add_argument("what", choices=("run", "attach", "review", "report"))
    ap.add_argument("folder")
    ap.add_argument("name", nargs="?")
    ap.add_argument("file", nargs="?")
    ap.add_argument("--at")
    a = ap.parse_args(argv[1:])
    try:
        if a.what == "review":
            wrong = save_review(a.folder, json.load(sys.stdin))
            print("\n".join(wrong) or "\n".join(f"{f['id']} {f['disposition']}: {f['finding'][:80]}" for f in load_review(a.folder)["findings"]) or "saved")
            return 1 if wrong else 0
        if a.what == "report":
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            import check_task  # pylint: disable=import-outside-toplevel
            task, results = json.loads(_read(a.folder, "task.json")), json.loads(_read(a.folder, "verification.json"))
            print(report(a.folder, task, results, bool((check_task._repo(task) or {}).get("docs_only"))))
            return 0
        if not a.name or bool(command) != (a.what == "run") or bool(a.file) != (a.what == "attach"):
            ap.error("give a name, and a command after -- for run, or a file for attach")
        run = record(os.path.abspath(a.folder), a.name, command, a.at, a.file)
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"not recorded: {error}")
        return 1
    if run["executed"]:
        print("\n".join(_read(a.folder, f"runs/{run['id']}.log").splitlines()[-60:]))
    state = "as committed" if run["tree"] == _git(a.at or _worktree(a.folder)["path"], "rev-parse", "HEAD^{tree}") else "with files that are not committed"
    print(f"run {run['id']}: {'exit ' + str(run['exit']) if run['executed'] else 'attached'}, on {run['commit'][:12]} {state}, log runs/{run['id']}.log")
    return run.get("exit", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
