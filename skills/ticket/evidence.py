"""What a ticket's results rest on: runs that this script made and recorded, and the review's findings. Standard library only.

    python3 evidence.py run <task folder> <name> [--at <checkout>] -- <command>   # run it, keep its output, record what it ran on
    python3 evidence.py attach <task folder> <name> <file>   # keep a log that something else wrote, such as e2e-run.log
    python3 evidence.py review <task folder> < review.json    # keep a review's findings, and what became of them
    python3 evidence.py findings <task folder>                # each finding, where it is and what is missing; exit 1 until all are settled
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
                "head": "<commit it was found on>", "disposition": one of DISPOSITIONS, "reason", "evidence", "commit",
                "test": "<path>::<name>" that shows the fix, or "no_test": why there is none, "duplicate_of": "F-01"}]
    A finding goes from open to accepted, rejected, duplicate or left; and from accepted to fixed or left. VERIFIED is never saved: it is worked out,
    from the last run on the final commit that lists the finding's test. So a later commit takes it away until the tests ran again.
    `review` reads {"head": "<commit>", "findings": [...]}: one without an id is new, and one with an id says what became of it. What was
    found is never changed or removed. `head` says that a review of that commit was done: it goes with new findings or an empty list.

It shows that a command ran, on which files, and what it printed. It cannot show that a test asks the right question: that is for the
review and for people. The files are plain text that Claude could write by hand; it catches a mistake, not a forgery. These records are
workflow evidence, not trusted CI attestations. A PR is not CI-verified until the hosting service reports required checks successful for
the exact head commit. Never describe a locally recorded PASS as a trusted or independently verified result.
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
UNSETTLED = ("open", "accepted")
DISPOSITIONS = (*UNSETTLED, "fixed", "rejected", "duplicate", "left")
FOUND = ("source", "file", "severity", "finding")
DECIDED = ("disposition", "reason", "evidence", "commit", "test", "no_test", "duplicate_of")
SHOWN = {"left": "DEFERRED"}  # the others by their own name; a fixed one that is proved is VERIFIED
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


def save_review(folder, change, reviewed=True):
    """Add findings, or say what became of them. The reasons it was not saved; an empty list means it was. Without `reviewed` they come from
    comments on that commit, which is no review of it."""
    review = load_review(folder)
    known, wrong = {f["id"]: f for f in review["findings"]}, []
    if not isinstance(change, dict) or not isinstance(change.get("findings"), list) or not all(isinstance(f, dict) for f in change["findings"]):
        return ['give {"head": "<commit>", "findings": [...]}, with an empty list when the review found nothing']
    if change.get("head"):
        if change["findings"] and all(given.get("id") for given in change["findings"]):
            return ["this only says what became of findings: leave head out. After a new review, give head with what it found, or an empty list"]
        if reviewed:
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
        if given.get("disposition") == "fixed":
            finding.setdefault("test", None)  # asked for from now on; a fix that an older version saved has no such key
        if finding["disposition"] not in DISPOSITIONS:
            wrong.append(f"{name}: disposition {finding['disposition']!r} is not one of {', '.join(DISPOSITIONS)}")
    every = {f["id"]: f for f in review["findings"]}
    for one in every.values():
        if one["disposition"] == "duplicate" and every.get(one.get("duplicate_of"), one)["disposition"] == "duplicate":
            wrong.append(f"{one['id']}: duplicate_of names the finding that stays, which is not a duplicate itself")
    if not wrong:
        _write(os.path.join(folder, "review.json"), review)
    return wrong


# Reading a log


def _parts(path):
    return [part for part in path.split("/") if part not in ("", ".", "..")]


def _ends(path, end):
    return not end or path[-len(end):] == end


def _file_of(seen, known, folder=""):
    """Which of the repository's files a path in a log or a command names, or None when that is not certain. It may be named from the root of the
    disk, from another folder (`../../mnt/app/tests/test_x.py`), or from a folder inside the repository, best the one the command ran in."""
    short = _parts(seen)
    if not short:
        return None
    files = {name: _parts(name) for name in known if name.endswith(short[-1])}
    if seen.startswith(("/", "../")):
        fits = [name for name, parts in files.items() if _ends(short, parts)]
        if fits:
            return max(fits, key=len)
    longer = [name for name, parts in files.items() if len(parts) > len(short) and _ends(parts, short)]
    here = [name for name in longer if _ends(_parts(folder), files[name][:-len(short)])]
    if "/".join(short) in files:
        return None if here else "/".join(short)
    return max(here, key=len) if here else longer[0] if len(longer) == 1 else None


def _same_file(seen, name, known=(), folder=""):
    return _file_of(seen, {*known, name}, folder) == name


def _unittest_name(method, where):
    """`tests/test_x.py::C::test_y`, of the `test_y (tests.test_x.C.test_y)` that unittest prints; before Python 3.11 without the last part."""
    parts = where.split(".")
    parts = parts[:-1] if len(parts) > 2 and parts[-1] == method else parts
    return "/".join(parts[:-1]) + f".py::{parts[-1]}::{method}"


def _same_test(seen, test, known=(), folder=""):
    (file, _, name), (other_file, _, other_name) = seen.partition("::"), test.partition("::")
    return name == other_name and _same_file(file, other_file, known, folder)


def _pytest_failure(log, name, reason, same):
    """What a FAILED of pytest means. Its reason is cut off when the line is wider than the terminal: then the traceback has it, under a title
    that does not name the file. `same` tells whether a path is the test's file."""
    kind = re.match(r"\s+- ([\w.]*(?:Error|Exception|Failure|Timeout)|assert\b)", reason)
    if kind:
        return "error" if NOT_THERE.search(kind.group(1)) else "failed"
    title, out = re.escape(name.replace("::", ".")), set()
    for section in re.findall(rf"^_+ {title}(?:\[.*?\])? _+$(.*?)(?=^_+ (?!_)\S.* _+$|^={{3,}}|\Z)", log, re.M | re.S):
        if any(map(same, re.findall(r"^(\S+?):\d+:", section, re.M))):
            raised = re.findall(r"^E\s+([\w.]*(?:Error|Exception)\w*)\b|^\S+:\d+: (\w+)$", section, re.M)
            out.add("error" if raised and NOT_THERE.search("".join(raised[-1])) else "failed" if raised or re.search(r"^E\s", section, re.M) else "unclear")
    if not out and re.match(r"\s+- .*[^.]$", reason):
        return "failed"
    return out.pop() if len(out) == 1 else "unclear"


def _unittest_failures(log):
    """[(FAIL or ERROR, method, where, its traceback)] of the list that unittest prints at the end. A failed subTest is only there."""
    return re.findall(r"^(FAIL|ERROR): (\w+) \(([\w.]+)\)(.*?)(?=^={10,}|^(?:FAIL|ERROR): \w+ \(|^Ran \d+ test|\Z)", log, re.M | re.S)


def _jest_files(log):
    """[(PASS or FAIL, file, what Jest prints of it)]"""
    return re.findall(r"^(PASS|FAIL) (\S+\.\w+)(?: \([\d.]+ m?s\))?$(.*?)(?=^(?:PASS|FAIL) \S+\.\w+|\Z)", log, re.M | re.S)


def outcome(log, test, known=(), folder=""):
    """What the log says of one test, named `<path>::<name>`: passed, failed, error (it could not run), unclear (it failed, and the log does
    not say why), skipped, or None when it is not there. `known`: the repository's files of the same name; `folder`: where the command ran."""
    path, _, name = test.partition("::")
    base, last, seen, listed = os.path.basename(path), name.split("::")[-1], set(), set()
    log = COLOUR.sub("", log)

    def same(file):
        return _same_file(file, path, known, folder)
    pytest = rf"(\S*{re.escape(base)})::{re.escape(name)}" + r"(?:\[.*?\])?(?=\s|$)"
    for line in log.splitlines():
        end = re.search(rf"^(PASSED|FAILED|ERROR|SKIPPED|XFAIL|XPASS)\s+{pytest}(.*)", line)
        found = re.search(rf"^{pytest}.*?\s(PASSED|FAILED|ERROR|SKIPPED|XFAIL|XPASS)\b", line)
        unread = re.search(rf"^ERROR\s+(\S*{re.escape(base)})(?:\s|$)", line)
        if end and same(end.group(2)):
            listed.add(_pytest_failure(log, name, end.group(3), same) if end.group(1) == "FAILED" else WORDS.get(end.group(1), "skipped"))
        elif found and same(found.group(1)):
            seen.add(_pytest_failure(log, name, "", same) if found.group(2) == "FAILED" else WORDS.get(found.group(2), "skipped"))
        elif unread and same(unread.group(1)):
            seen.add("error")  # the file could not be read, so none of its tests ran
    for word, method, where, trace in _unittest_failures(log):
        if _same_test(_unittest_name(method, where), test, known, folder):
            raised = re.findall(r"^([A-Za-z_][\w.]*)(?::|$)", trace, re.M)
            could_not = not raised or NOT_THERE.search(raised[-1]) or re.search(r"\bin (?:setUp|asyncSetUp)\b", trace)
            listed.add("error" if word == "ERROR" and could_not else "failed")
    # What the test itself prints comes between its name and its result.
    for where, printed in re.findall(rf"^{re.escape(last)} \(([\w.]+)\)(?:\n[^\n]*?)? \.\.\. (.*?)(?=^\w+ \([\w.]+\)|^[=-]{{10,}}|\Z)", log, re.M | re.S):
        words = re.findall(r"^(ok|FAIL|ERROR|skipped|expected failure|unexpected success)(?: [\"'].*)?\s*$", printed, re.M)
        if words and _same_test(_unittest_name(last, where), test, known, folder):
            seen.add(WORDS.get(words[-1], "skipped"))
    stem = re.escape(os.path.splitext(base)[0])
    if re.search(rf"_FailedTest\b.*\b{stem}\b|^ERROR: .*\b{stem}\b.*_FailedTest", log, re.M):
        seen.add("error")
    files = _jest_files(log)
    mine = [text for _, file, text in files if same(file)] if files else [log] if base in log else []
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

CHANGED_FILES = re.compile(r"<changed((?: \.\w+)*) files>$")  # `<changed .js .jsx files>`: only those kinds
SHELLS = {"sh", "bash", "zsh", "dash"}
CONTAINERS = {"tutor", "docker", "docker-compose", "podman"}
PRINTS = {"echo", "printf", "cat", "true", ":"}
ASSIGNS = re.compile(r"[A-Za-z_]\w*=", re.S)
# What may start a program: `uvx --with x`, `coverage run -m`, `python -Wd -m`.
STARTS = re.compile(r"(?:(?:\S*/)?(?:uvx|npx|uv run|poetry run|pipenv run|xvfb-run|coverage run)(?: -\S+(?: [^-\s]\S*)?)* )*(?:(?:\S*/)?python[\d.]*(?: -(?!c\b)\S+)* -m )?")
# What may come before it in a shell, joined with `&&`.
PREPARES = re.compile(r"(?:cd|export|source|\.|set) |(?:python\S* -m |uv )?pip install |npm (?:ci|install)\b")
TAKES_OWN_OPTIONS = {"make", "npm", "yarn"}  # their `-v` and `-n` are not the test program's
# Options that change what is printed or where, not which tests run or whether they pass.
SAME_TESTS = re.compile(r"-(q+|v+|r[A-Za-z]+)|--(verbose|quiet|ci|create-db|reuse-db|show-diff-on-failure|cov|cov-append)?|"
                        r"--(tb|color|durations|ds|rootdir|junitxml|cov-report)=\S+")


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
    return [one for one in [*out, (words, "")] if one[0] or one[1]]


def _bare(words):
    """Without `env` and the variables set for the program."""
    words = words[1:] if words[:1] == ["env"] else words
    while words and ASSIGNS.match(words[0]):
        words = words[1:]
    return words


def _starts(words):
    """Do these words only start the program after them: a container, `python -m`, `uvx`, variables?"""
    words = _bare(words)
    if words and os.path.basename(words[0]) in CONTAINERS:
        return bool({"run", "exec"} & set(words)) and not PRINTS & set(words)
    return bool(STARTS.fullmatch("".join(word + " " for word in words)))


def _without_folder(words, folder=""):
    """(`make lint`, the folder) of `make -C /w/app lint`."""
    for i, word in enumerate(words[:-2]):
        if os.path.basename(word) in ("git", "make", "npm", "yarn") and words[i + 1] in ("-C", "--prefix", "--cwd"):
            return words[:i + 1] + words[i + 3:], os.path.join(folder, words[i + 2])
    return words, folder


def _program(command, cwd=""):
    """(the words of the one command that a recorded run is about, without the shell around it, and the folder it ran in, as far as that is
    known). The words are None when its failure could be hidden."""
    bare = _bare(command)
    if bare and os.path.basename(bare[0]) in CONTAINERS:
        given = [bare[i + 1] if word in ("-w", "--workdir") else word.partition("=")[2] for i, word in enumerate(bare[:-1])
                 if word in ("-w", "--workdir") or word.startswith("--workdir=")]
        cwd = given[0] if given else ""
    if len(command) < 3 or os.path.basename(command[-3]) not in SHELLS or not re.fullmatch(r"-[a-z]*c", command[-2]):
        return _without_folder(command, cwd)
    ran = _simple(command[-1])
    if not ran or not _starts(command[:-3]) or [after for _, after in ran] != ["&&"] * (len(ran) - 1) + [""] or \
            not all(PREPARES.match(" ".join(words)) for words, _ in ran[:-1]):
        return None, cwd
    for words, _ in ran[:-1]:
        cwd = os.path.join(cwd, words[1]) if words[0] == "cd" and len(words) > 1 else cwd
    return _without_folder(ran[-1][0], cwd)


def _kinds(saved):
    """The kinds of files a saved command reads: a tuple of endings, () for all, or None when it does not name the changed files."""
    found = CHANGED_FILES.search(saved)
    return found and tuple(found.group(1).split())


def not_run(saved, command, files, cwd="", known=()):
    """Why this recorded command is not the saved one, run in full with its failure showing; None when it is. `known`: the repository's files."""
    kinds, wanted, place = _kinds(saved), [], ""
    for words, _ in _simple(CHANGED_FILES.sub("", saved)):
        if words[:1] == ["cd"] and len(words) == 2:
            place = os.path.join(place, words[1])
        else:
            wanted.append(words)
    if len(wanted) != 1:
        return f"cannot be compared with `{saved}`: save each command by itself, and give a list when there are several"
    (wanted, place), (words, folder) = _without_folder(wanted[0], place), _program(command, cwd)
    if words is None:
        return f"is a shell script that could hide a failure of `{saved}`: run it by itself, with only `cd`, `export` or an install before it, joined with `&&`"
    size = len(wanted)
    at = next((n for n in range(len(words) - size + 1) if _ends(_parts(words[n]), _parts(wanted[0])) and
               words[n + 1:n + size] == wanted[1:] and _starts(words[:n])), None)
    if at is None:
        return f"did not run `{saved}`"
    if not _ends(_parts(folder), _parts(place)):
        return f"did not run `{saved}` in {place}: give the folder in the command"
    more = words[at + size:]
    for i in range(len(more) - 1, 0, -1):
        if more[i - 1:i + 1] == ["-p", "no:cacheprovider"]:
            del more[i - 1:i + 1]
    other = [word for word in more if not SAME_TESTS.fullmatch(word)]
    if more and wanted[0] in TAKES_OWN_OPTIONS and more[0] != "--":
        other = more
    if kinds is not None:
        read = {_file_of(word, {*files, *known}, folder) for word in other}
        left = [name for name in files if (not kinds or name.endswith(kinds)) and name not in read]
        if left:
            return f"ran `{' '.join(wanted)}` without {', '.join(left[:3])}, which changed"
        other = [word for word in other if word.startswith("-")]
    other += [word for word in command + words if "ADDOPTS" in word and "ADDOPTS" not in saved]
    return f"adds {', '.join(other[:3])} to `{saved}`: run it as the repository does" if other else None


# Checking


def _place(run):
    """The folder a recorded run was in, as far as that is known."""
    return _program(run["command"], run.get("cwd") or "")[1] if run.get("command") else ""


class _Proof:
    """The recorded runs of one ticket, held against the commit that will be published."""

    def __init__(self, folder, task):
        worktree = task["worktree"]
        self.folder, self.path, self.base = folder, worktree["path"], worktree["base"]
        self.commands, self.runs = task.get("commands") or {}, None
        self.head, self.tree = _git(self.path, "rev-parse", "HEAD"), _git(self.path, "rev-parse", "HEAD^{tree}")
        self.every = set((_git(self.path, "ls-tree", "-r", "-z", "--name-only", "HEAD") or "").split("\0")) - {""}
        self.commits = set((_git(self.path, "rev-list", f"{self.base}..HEAD") or "").split())

    def named(self, name):
        """The files of the commit with the same last name."""
        return {one for one in self.every if os.path.basename(one) == os.path.basename(name)}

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
        if run.get("executed"):  # without the command itself, which may have several lines
            log = log.split("\n", 1 + " ".join(run["command"]).count("\n"))[-1]
        return (run, log, None) if same else (None, "", f"names run {rid}, whose log was changed after the run: run it again")

    def files(self):
        """The files of the change that still exist, without those that a merge of the base branch brought in."""
        still = _git(self.path, "diff", "--name-only", "--diff-filter=d", "--no-renames", "-z", self.base, "HEAD") or ""
        log = _git(self.path, "log", "--first-parent", "--no-merges", "--no-renames", "--name-only", "--format=", "-z", f"{self.base}..HEAD") or ""
        return sorted({name.strip("\n") for name in log.split("\0")} & set(still.split("\0")) - {""})

    def not_the_repositorys(self, cid, runs):
        """Why these runs are not the repository's own suite or lint, as task.json has it from the start."""
        names = ", ".join(run["id"] for run in runs)
        if cid == "migrations":
            ran = [_program(run["command"])[0] or [] for run in runs]
            return None if any({"makemigrations", "--check"} <= set(words) for words in ran) else f"rests on {names}, which did not run `makemigrations --check`"
        if cid not in ("unit_tests", "lint"):
            return None
        saved = self.commands.get(cid) or {}
        each, source = saved.get("run") or [], saved.get("source")
        each = [text for text in ([each] if isinstance(each, str) else each) if text.strip()]
        if not each:
            return f"has nothing to be compared with: commands.{cid} is not saved in task.json (`run` and `source`)"
        if not self._line(source) and (re.search(r":\d+", str(source)) or not says(source, 3)):
            return f"has commands.{cid} from {source!r}, which does not say where in the repository it is: `<file>:<line>`, or why there is none"
        for text in each:
            if cid == "unit_tests" and any("::" in word or word == "-k" or TEST_FILE.search(word) and re.search(r"\.\w+$", word) for word in text.split()):
                return f"has commands.unit_tests `{text}`, which is a part of the suite: save the command for all of it"
        files, used = self.files(), set()
        # A linter for kinds of files that did not change has nothing to read.
        each = [text for text in each if not _kinds(text) or any(name.endswith(_kinds(text)) for name in files)]
        if not each:
            return f"rests on {names}, and commands.{cid} has none for the files that changed: add one that reads them, or it is NOT_APPLICABLE"
        found = [(text, [not_run(text, run["command"], files, run.get("cwd") or "", self.every) for run in runs]) for text in each]
        for text, wrong in sorted(found, key=lambda one: one[1].count(None)):
            free = [i for i, one in enumerate(wrong) if one is None and i not in used]
            if free:
                used.add(free[0])
            elif None in wrong:
                return f"rests on {names}, which did not run `{text}` as well: each saved command is a run of its own"
            else:
                # With several runs, the one that came closest says most.
                return f"rests on {names}, which {next((one for one in wrong if not one.startswith('did not run')), wrong[0])}"
        return None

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
        run, log, wrong = self.on_head(entry.get("run"))
        if wrong:
            return None, wrong
        known = self.named(name)
        now = outcome(log, test, known, _place(run))
        if now != "passed":
            return None, f"has test {test}, which {'is not in' if now is None else now + ' in'} the log of {entry.get('run')}" + \
                (": have the runner list each test (pytest -rA, unittest -v, jest --verbose)" if now is None else "")
        run, log, wrong = self.without_change(entry.get("baseline_run"))
        if wrong:
            return None, "has no usable baseline_run: " + wrong
        if run["changed"].get(name, _git(self.path, "rev-parse", "--verify", "--quiet", f"{self.base}:{name}")) != blob:
            return None, f"has test {test}, and {name} changed after baseline {run['id']}: run today's test on worktree.base"
        before = outcome(log, test, known, _place(run))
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
        tests, runs, every = cid in ("unit_tests", "studio_tests"), [], ""
        for rid in entry["run"] if isinstance(entry.get("run"), list) and entry["run"] else [entry.get("run")]:
            run, log, wrong = self.on_head(rid, executed=cid != "e2e")
            if wrong:
                return wrong
            clean = COLOUR.sub("", log)
            every += clean + "\n"
            runs.append(run)
            if tests and not SOME_RAN.search(clean):
                return f"rests on {rid}, whose log does not show that any test ran"
            if tests and entry.get("failed_before"):
                wrong = self._new_failures(entry, run, log)
            elif run.get("exit") or (tests or cid == "e2e") and SOME_FAILED.search(clean):
                wrong = f"says PASS, and {rid} failed (exit code {run.get('exit')}): read runs/{rid}.log"
            if wrong:
                return wrong
        if tests and entry.get("failed_before"):
            return self._failed_before(entry) or self.not_the_repositorys(cid, runs)
        if cid == "e2e":
            left = entry.get("not_end_to_end") if isinstance(entry.get("not_end_to_end"), dict) else {}
            named = [rid for rid in requirements if re.search(rf"\b{re.escape(rid)}\b", every)]
            missing = [rid for rid in requirements if rid not in named and not says(left.get(rid), 3)]
            if missing:
                return f"rests on {run['id']}, whose log does not name {', '.join(missing)}: check it, or say why not in not_end_to_end"
            if not named:
                return f"rests on {run['id']}, whose log names no requirement at all: that is NOT_APPLICABLE or NOT_RUN, not PASS"
        return self.not_the_repositorys(cid, runs)

    def _new_failures(self, entry, run, log):
        names, failed = entry["failed_before"], failures(log)
        if not failed and run.get("exit"):
            return f"has failed_before, and the log of {run['id']} does not list what failed: use pytest -rfE, unittest or Jest"
        known = [(name, self.named(name.partition("::")[0])) for name in names]
        new = [one for one in failed if not any(_same_test(one, name, files, _place(run)) for name, files in known)]
        return f"says PASS, and {', '.join(new[:3])} failed in {run['id']}, which failed_before does not name" if new else None

    def _failed_before(self, entry):
        """Did what failed before really fail, on the code from before the change?"""
        earlier, rids = [], entry.get("baseline_run")
        for rid in rids if isinstance(rids, list) and rids else [rids]:
            run, log, wrong = self.without_change(rid)
            if wrong:
                return "has failed_before without a usable baseline_run: " + wrong
            earlier += [(one, _place(run)) for one in failures(log)]
        known = [(name, self.named(name.partition("::")[0])) for name in entry["failed_before"]]
        fine = [name for name, files in known if not any(_same_test(one, name, files, place) for one, place in earlier)]
        return f"has failed_before, and {', '.join(fine[:3])} did not fail in baseline {rids if isinstance(rids, str) else ', '.join(rids)}" if fine else None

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
            wrong = self.finding(one, waived)[1]
            if wrong:
                out.append(f"finding {one['id']} ({one['severity']}, {one['file']}) {wrong}")
        return out

    def finding(self, one, waived):
        """(where this finding is, what is still missing or None)."""
        state, status = one["disposition"], SHOWN.get(one["disposition"], one["disposition"].upper())
        small, prose = one["severity"] == "minor", re.match(r"(PR|pull request)(?=[\s,:]|$)(?!:\d)", one["file"], re.I)
        if state == "open":
            return status, "is open: fix it, or say why not"
        if state == "accepted":
            return status, "is accepted and not fixed yet: fix it, or leave it with a reason"
        if state == "duplicate":
            return f"{status} of {one['duplicate_of']}", None
        if state == "fixed" and not prose:
            if not self._after(one.get("commit"), one.get("head")):
                return status, f"is fixed, and {one.get('commit')!r} is not a commit of this change made after {str(one.get('head'))[:12]}"
            if "test" not in one:
                return status, None  # saved by an older version, which did not ask what shows it
            wrong = self.shown(one)
            return ("VERIFIED", None) if not wrong else (f"{status}, WAIVED", None) if one["id"] in waived else (status, f"is fixed, and {wrong}")
        if not says(one.get("reason"), 3):
            return status, f"is {state} without a reason"
        if state == "rejected" and not small and not self._line(one.get("evidence"), True) and one["id"] not in waived:
            return status, "is rejected without evidence: name the `path:line` in the commit that shows it does not hold, or in another " \
                           "repository with its full path"
        if state == "left" and not small and one["id"] not in waived:
            return status, f"is left: only a minor one may be, unless the developer waives {one['id']}"
        return "VERIFIED" if state == "fixed" else status, None

    def recorded(self):
        """(record, log) of every whole run of this ticket that `evidence.py run` made, the last one first."""
        if self.runs is None:
            place = os.path.join(self.folder, "runs")
            names = [name[:-5] for name in os.listdir(place) if name.endswith(".json")] if os.path.isdir(place) else []
            loaded = [self.load(name) for name in names]
            self.runs = sorted(((run, log) for run, log, wrong in loaded if not wrong and run.get("executed")),
                               key=lambda one: str(one[0].get("finished_at")), reverse=True)
        return self.runs

    def shown(self, one):
        """Why no run shows that this fix works, or None."""
        test = one.get("test")
        if not test:
            return None if says(one.get("no_test"), 3) else "names no `test` (`<path>::<name>`) that shows it, and `no_test` does not say why there is none"
        name = str(test).partition("::")[0]
        if "::" not in str(test) or not self.blob(name) or not TEST_FILE.search(name):
            return f"has test {test!r}, which is not `<path>::<name>` of a test file in the commit"
        for run, log in self.recorded():
            now = outcome(log, test, self.named(name), _place(run)) if run.get("commit") == self.head and not self.on_head(run["id"])[2] else None
            if now:
                return None if now == "passed" else f"its test {test} {now} in {run['id']}, the last run on the final commit"
        return f"no recorded run on {self.head[:12]} lists its test {test}: run it there, with a runner that names each test"

    def failed_in(self, one):
        """The run in which the finding's test was seen to fail, or None."""
        test = one.get("test")
        name = str(test).partition("::")[0]
        return next((run["id"] for run, log in self.recorded() if test and outcome(log, test, self.named(name), _place(run)) == "failed"), None)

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
        if isinstance(rid, list):
            return "; ".join(filter(None, map(command, rid)))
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
                status = "PASS as reported" if entry.get("id") == "review" or \
                    not all((proof.load(rid)[0] or {}).get("executed") for rid in (entry["run"] if isinstance(entry.get("run"), list) else [entry.get("run")])) else "Verified PASS"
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
        why = "; ".join(filter(None, (one.get("reason"), one.get("evidence"), one.get("test") or one.get("no_test"), str(one.get("commit") or "")[:12])))
        rows.append(f"| {one['id']} {_cell(one['finding'])} | {_cell(one['file'])} | {one['severity']} | {proof.finding(one, waived)[0]} | {_cell(why)} |")
    return "\n".join(rows)


def progress(folder, task):
    """(lines that say where each finding is, are all of them settled?)"""
    proof, waived, out, missing, count = _Proof(folder, task), _waived(task), [], 0, {}
    for one in load_review(folder)["findings"]:
        status, wrong = proof.finding(one, waived)
        if status == "FIXED" and not wrong:
            wrong = "is fixed, and nothing is saved that shows it: add its `test`"
        count[status.split(" of ")[0]] = count.get(status.split(" of ")[0], 0) + 1
        missing += bool(wrong)
        before = proof.failed_in(one) if status == "VERIFIED" and one.get("test") else None
        about = [str(one.get("commit") or "")[:12], one.get("test") or one.get("no_test"), before and f"seen to fail in {before}",
                 "its test was never seen to fail" if one.get("test") and status == "VERIFIED" and not before else None, one.get("reason"), one.get("evidence")]
        out.append(f"{one['id']} {status} ({one['severity']}, {one['file']}, {one['source']}): {one['finding'][:100]}")
        out += [f"    {text}" for text in ("; ".join(filter(None, about)), wrong and f"MISSING: {one['id']} {wrong}") if text]
    if "review" not in waived and proof.head not in [one.get("head") for one in load_review(folder)["reviews"]]:
        missing += 1
        out.append(f"MISSING: no review of the final commit {str(proof.head)[:12]} is saved")
    out.append(", ".join(f"{number} {status}" for status, number in sorted(count.items())) or "no findings")
    out.append(f"NOT COMPLETE: {missing} to settle" if missing else "COMPLETE: every finding is settled")
    return out, not missing


def main(argv):
    command = None
    if "--" in argv:
        argv, command = argv[:argv.index("--")], argv[argv.index("--") + 1:]
    ap = argparse.ArgumentParser(description="Record what a ticket's results rest on")
    ap.add_argument("what", choices=("run", "attach", "review", "findings", "report"))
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
        if a.what == "findings":
            task = json.loads(_read(a.folder, "task.json"))
            if not (task.get("worktree") or {}).get("path"):
                print("NOT COMPLETE: the ticket has no worktree yet, so nothing is fixed")
                return 1
            lines, settled = progress(a.folder, task)
            print("\n".join(lines))
            return 0 if settled else 1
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
