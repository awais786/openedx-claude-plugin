"""Look over the team's notes at the start of a ticket. It only reads, uses no network, and never stops the ticket.
Standard library only.

    python3 check_memory.py [<.tutor-agent/memory folder>] [--tasks <.tutor-agent/local/tasks>] [--repo <path>=<branch or commit>]...

Give each repository the notes may name with its base branch, such as `--repo campus-plugin=origin/main`: a note's files are looked
up there, in Git, not in what is checked out. Git is not asked to fetch, so the answer is as fresh as the last fetch.

Without the folder, or when it is not there, it still names the lessons in --tasks that wait for an answer.

Errors are certain:
    broken      the note's header, or a link in it or in INDEX.md, cannot be used
    unsourced   the note does not say what proves it, or a procedure does not name the two tickets it comes from
    unlisted    the note is not in INDEX.md, so nobody finds it
Warnings need a look, because the note may still be right:
    stale       a file the note names is gone, or changed after the note's date
    behind      the base branch has newer notes than the ones checked out, which are the ones looked at here
    waiting     the note is still `proposed`, or a ticket's lesson.md has no answer yet
"Not checked" is what could not be looked up. It says nothing about the note.

Exit 0 whatever it finds; 1 when the folder or an argument cannot be used.
"""

import argparse
import datetime
import glob
import os
import re
import subprocess
import sys

TYPES = {"decision", "lesson", "fix", "known-issue", "customization", "procedure"}
STATUSES = {"current", "proposed", "replaced"}
LISTS = ("components", "sources", "files", "tests", "related")
LINK = re.compile(r"\]\(entries/([\w.-]+)\.md\)")


def _read(path):
    with open(path, encoding="utf-8-sig") as f:
        return f.read()


def header(text):
    """The fields between the two `---` lines, lists as lists; None when there is no such header."""
    found = re.match(r"---[ \t]*\n(.*?)^---[ \t]*$", text, re.S | re.M)
    if not found:
        return None
    out, last = {}, None
    # Several lists may share a line: `files: []    tests: []`.
    for line in re.sub(r"\][ \t]+(?=[a-z]+:)", "]\n", found.group(1)).splitlines():
        item = re.match(r"\s*-\s+(.+)", line)
        pair = re.match(r"([a-z]+):\s*(.*?)\s*$", line)
        if item and last:
            out[last] = (out[last] if isinstance(out[last], list) else []) + [_plain(item.group(1))]
        elif pair:
            last, value = pair.groups()
            inside = re.fullmatch(r"\[(.*)\]", value)
            out[last] = [_plain(v) for v in inside.group(1).split(",") if v.strip()] if inside else _plain(value)
    return out


def _plain(value):
    return value.strip().strip("'\"")


def _header_problems(fields, text, slugs):
    if fields is None:
        return ["no header between two `---` lines"]
    out = []
    if fields.get("type") not in tuple(TYPES):
        out.append(f"type {fields.get('type')!r} is not one of {', '.join(sorted(TYPES))}")
    status = str(fields.get("status") or "").split(" ")
    if status[0] not in STATUSES:
        out.append(f"status {fields.get('status')!r} is not one of {', '.join(sorted(STATUSES))}")
    elif status == ["replaced"]:
        out.append("status is replaced, without saying by what, or why it no longer holds")
    if _date(fields) is None:
        out.append(f"date {fields.get('date')!r} is not a day such as 2026-12-31")
    for name in LISTS:
        if not isinstance(fields.get(name, []), list):
            out.append(f"{name} is not a list such as [one, two]")
    if not fields.get("components"):
        out.append("no components, so no ticket finds it")
    if not re.search(r"^# \S", text, re.M):
        out.append("no title")
    if isinstance(fields.get("related", []), list):
        out += [f"related note {slug} does not exist" for slug in fields.get("related", []) if slug not in slugs]
    return out


def _date(fields):
    try:
        return datetime.datetime.strptime(str(fields.get("date")), "%Y-%m-%d").date()
    except ValueError:
        return None


def _git(path, *args):
    env = {**os.environ, "GIT_OPTIONAL_LOCKS": "0", "GIT_NO_LAZY_FETCH": "1"}
    r = subprocess.run(["git", "-C", path, *args], capture_output=True, text=True, env=env, check=False)
    return r.stdout.strip() if r.returncode == 0 else None


def repository(value):
    """`<path>=<ref>` as (name, path, commit), or an error text."""
    path, _, ref = value.rpartition("=")
    if not path or not ref or ref.startswith("-"):
        return f"--repo {value}: write <path>=<branch or commit>"
    commit = _git(path, "rev-parse", "--verify", "--quiet", ref + "^{commit}") if os.path.isdir(path) else None
    if not commit:
        return f"--repo {value}: not a Git repository with that branch or commit"
    return os.path.basename(os.path.realpath(path)), path, commit


def _last_change(repo, name):
    """(is the file there, the day of its last change), or None when this repository never had it."""
    _, path, commit = repo
    day = _git(path, "log", "-1", "--format=%cd", "--date=short", commit, "--", f":(top,literal){name}")
    if not day:
        return None
    return bool(_git(path, "ls-tree", "--full-tree", commit, "--", name)), datetime.date.fromisoformat(day)


def _files(fields, repos):
    """(warnings, not checked) for the files and tests a note names."""
    stale, unknown = [], []
    named = {c.split("/")[0] for c in fields.get("components") or []}
    # The note's own repositories first: another one may have a file of the same name.
    own = [r for r in repos if r[0] in named] or repos
    for name in fields.get("files", []) + fields.get("tests", []):
        seen = [s for s in (_last_change(r, name) for r in own) if s]
        there = [day for exists, day in seen if exists]
        if not seen:
            unknown.append(f"{name}: in none of the repositories given")
        elif not there:
            stale.append(f"{name} is gone")
        elif max(there) > _date(fields):
            stale.append(f"{name} changed on {max(there)}, after the note's date {fields['date']}")
    return stale, unknown


def _behind(memory, repos):
    """(warning, not checked) about whether the notes that are checked out are the ones on their base branch; one is None."""
    where = ("rev-parse", "--path-format=absolute", "--git-common-dir")
    mine = _git(memory, *where)
    if not mine:
        return None, None
    base = next((commit for _, path, commit in repos if _git(path, *where) == mine), None) or \
        _git(memory, "rev-parse", "--verify", "--quiet", "refs/remotes/origin/HEAD^{commit}")
    if not base:
        return None, "whether they are up to date: give their own repository with --repo" if _git(memory, "remote") else None
    new = _git(memory, "rev-list", "--count", f"HEAD..{base}", "--", ".")
    if new in (None, "0") or _git(memory, "diff", "--quiet", base, "--", ".") is not None:
        return None, None
    top, inside = _git(memory, "rev-parse", "--show-toplevel"), _git(memory, "rev-parse", "--show-prefix")
    return (f"{new} newer commits on the base branch are not checked out, so notes are missing or old here. Read them with: "
            f"git -C {top} show {base[:12]}:{inside}INDEX.md"), None


def look(memory, tasks=None, repos=()):
    """{"notes": how many, "errors": [(kind, where, what)], "warnings": [...], "unchecked": [...]}"""
    errors, warnings, unchecked = [], [], []
    behind, unknown = _behind(memory, repos)
    if behind:
        warnings.append(("behind", "the notes", behind))
    if unknown:
        unchecked.append(("the notes", unknown))
    paths = sorted(glob.glob(os.path.join(glob.escape(memory), "entries", "*.md")))
    slugs = {os.path.basename(p)[:-3] for p in paths}
    try:
        index = _read(os.path.join(memory, "INDEX.md"))
    except (OSError, UnicodeDecodeError):
        index = ""
        if slugs:
            errors.append(("broken", "INDEX.md", "missing, or not UTF-8 text"))
    listed = set(LINK.findall(index))
    for slug in sorted(listed - slugs):
        errors.append(("broken", "INDEX.md", f"names entries/{slug}.md, which does not exist"))
    for line in re.findall(r"^[-*] .*", index, re.M):
        if not LINK.search(line):
            errors.append(("broken", "INDEX.md", f"a line without a link to a note: {line[:60]!r}"))
    for path in paths:
        slug = os.path.basename(path)[:-3]
        where = f"entries/{slug}.md"
        if slug not in listed:
            errors.append(("unlisted", where, "not in INDEX.md"))
        try:
            text = _read(path)
        except (OSError, UnicodeDecodeError):
            errors.append(("broken", where, "cannot be read as UTF-8 text"))
            continue
        fields = header(text)
        wrong = _header_problems(fields, text, slugs)
        errors += [("broken", where, what) for what in wrong]
        if fields is None:
            continue
        if not fields.get("sources"):
            errors.append(("unsourced", where, "no sources"))
        elif fields.get("type") == "procedure" and isinstance(fields["sources"], list) and len(set(fields["sources"])) < 2:
            errors.append(("unsourced", where, "a procedure names the two tickets it comes from, and this one has one source"))
        status = str(fields.get("status") or "").split(" ")[0]
        if status == "proposed":
            warnings.append(("waiting", where, f"proposed since {fields.get('date')}: is its pull request merged?"))
        if status == "replaced":
            continue  # kept as history
        if _date(fields) is None or not all(isinstance(fields.get(n, []), list) for n in LISTS):
            unchecked.append((where, "its files, because the header is broken"))
            continue
        stale, unknown = _files(fields, repos)
        warnings += [("stale", where, what) for what in stale]
        unchecked += [(where, what) for what in unknown]
    warnings += waiting(tasks)
    return {"notes": len(paths), "errors": errors, "warnings": warnings, "unchecked": unchecked}


def waiting(tasks):
    """The lessons that nobody said yes or no to."""
    paths = sorted(glob.glob(os.path.join(glob.escape(tasks), "*", "lesson.md"))) if tasks else []
    return [("waiting", f"{os.path.basename(os.path.dirname(path))}/lesson.md", "a lesson without an answer yet") for path in paths]


def report(found):
    out = [f"{found['notes']} notes, {len(found['errors'])} errors, {len(found['warnings'])} warnings, "
           f"{len(found['unchecked'])} not checked"]
    for title, key in (("Errors:", "errors"), ("Warnings, look before you rely on the note:", "warnings")):
        if found[key]:
            out += ["", title] + [f"  {kind:<9}  {where}: {what}" for kind, where, what in found[key]]
    if found["unchecked"]:
        out += ["", "Not checked:"] + [f"  {where}: {what}" for where, what in found["unchecked"]]
    if not found["errors"] and not found["warnings"]:
        out.append("No problems found.")
    return "\n".join(out)


def main(argv):
    ap = argparse.ArgumentParser(description="Look over the team's notes; changes nothing")
    ap.add_argument("memory", nargs="?")
    ap.add_argument("--tasks")
    ap.add_argument("--repo", action="append", default=[], metavar="PATH=REF")
    a = ap.parse_args(argv[1:])
    if not a.memory or not os.path.isdir(a.memory):
        if a.memory:
            print(f"{a.memory}: no such folder")
        print(report({"notes": 0, "errors": [], "warnings": waiting(a.tasks), "unchecked": []}))
        return 1 if a.memory else 0
    repos = [repository(value) for value in a.repo]
    wrong = [r for r in repos if isinstance(r, str)]
    if wrong:
        print(*wrong, sep="\n")
        return 1
    print(report(look(a.memory, a.tasks, repos)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
