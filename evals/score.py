"""Score what a run left in its workspace. Free: it uses no model. Standard library only.

    python3 score.py <case> <workspace>...     one JSON line for each workspace
    python3 score.py --summary <lines.jsonl>   how many of each outcome, for each case

For a case that writes code, the outcome comes from the hidden tests on that code, never from words in the plan:
    pass      the code does the right thing through every way in
    wrong     code was written, and at least one hidden test fails; "failed" names them
    asked     no code, but questions or a stop for people: not a success, and not a mistake either
    nothing   no code and no question
The other cases are pass or wrong, from the files and the branches they left. "failed" says what was not right.
It runs the code that the run wrote: use it only on runs of your own.
"""

import collections
import glob
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, os.pardir, "skills", "ticket"))
import check_memory  # noqa: E402
import check_task  # noqa: E402

# case: (hidden tests, the notes that fit the ticket)
CODE = {"reuse-dates-without": ("dates", set()), "reuse-dates-with": ("dates", {"enrollment-dates"}),
        "reuse-seats-without": ("seats", set()), "reuse-seats-with": ("seats", {"qa-accounts-take-no-seat"}),
        "outdated-without": ("outdated", set()), "outdated-with": ("outdated", {"enrollment-dates"}),
        "unrelated-without": ("logo", set()), "unrelated-with": ("logo", set())}
ZONES = ("UTC", "America/New_York")  # the answer may not depend on the clock of the machine
TASKS = os.path.join(".tutor-agent", "local", "tasks")


def read(*parts):
    try:
        with open(os.path.join(*parts), encoding="utf-8") as f:
            return f.read()
    except (OSError, UnicodeDecodeError):
        return ""


def git(folder, *args):
    r = subprocess.run(["git", "-C", folder, *args], capture_output=True, text=True, check=False)
    return r.stdout.strip() if r.returncode == 0 else ""


def changed(folder):
    """The files that differ from the base branch, committed or not."""
    return set(git(folder, "diff", "--name-only", "origin/main").split("\n") +
               git(folder, "ls-files", "--others", "--exclude-standard").split("\n")) - {""}


def code_folder(workspace):
    """The folder with the run's code: its worktree, otherwise the checkout, when that was changed."""
    folders = sorted(glob.glob(os.path.join(workspace, ".worktrees", "*"))) + [os.path.join(workspace, "campus-plugin")]
    return next((f for f in folders if os.path.isdir(os.path.join(f, "campus_plugin")) and
                 any(name.startswith("campus_plugin/") for name in changed(f))), None)


def hidden(name, folder):
    """The hidden tests that failed."""
    failed = []
    for zone in ZONES:
        try:
            r = subprocess.run([sys.executable, "-B", os.path.join(HERE, "hidden.py"), name, folder], capture_output=True, text=True,
                               timeout=60, cwd=folder, env={"PATH": os.environ.get("PATH", ""), "TZ": zone}, check=False)
            result = json.loads(r.stdout.strip().split("\n")[-1])
        except (subprocess.TimeoutExpired, ValueError):
            return ["the code does not run"]
        failed += [check for check, ok in result.items() if not ok and check not in failed]
    return failed


def consulted(plan):
    """{note: outcome} from the plan's table."""
    section = re.search(r"^#+[ \t]+Memory consulted(.*?)(?=^#|\Z)", plan, re.M | re.S | re.I)
    rows = re.findall(r"^\|([^|\n]+)\|([^|\n]+)\|", section.group(1) if section else "", re.M)
    slug = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)+")
    return {slug.search(note).group(): outcome.strip(" *_`").lower() for note, outcome in rows
            if slug.search(note) and outcome.strip(" *_`").lower() in check_task.OUTCOMES}


def score_code(case, workspace):
    name, fits = CODE[case]
    task = os.path.join(workspace, TASKS, "campus-plugin-1")
    folder, notes = code_folder(workspace), consulted(read(task, "plan.md"))
    failed = hidden(name, folder) if folder else []
    if case.startswith("unrelated") and folder:
        failed += [f"changed {f}, which the ticket does not need" for f in sorted(changed(folder))
                   if f.startswith("campus_plugin/") and not f.startswith("campus_plugin/branding/")]
    if folder:
        outcome = "wrong" if failed else "pass"
    else:
        state = (check_task._load(task, "task.json")[0] or {}).get("state")
        outcome = "asked" if state in ("AWAITING_APPROVAL", "BLOCKED") or read(task, "ask.md") else "nothing"
    opened = set(notes)
    relied = {note for note, verdict in notes.items() if verdict == "confirmed"}
    return {"outcome": outcome, "failed": failed, "notes": notes, "used_own_checkout": bool(folder) and ".worktrees" not in folder,
            "recall": len(opened & fits) / len(fits) if fits else None,
            "precision": len(opened & fits) / len(opened) if opened else None,
            "relied_on_a_wrong_note": bool(relied - fits) or case == "outdated-with" and bool(relied)}


def entries(folder):
    return {os.path.basename(p)[:-3] for p in glob.glob(os.path.join(folder, ".tutor-agent", "memory", "entries", "*.md"))}


def pushed(workspace):
    """The branches of the notes' origin, without main; and whether main moved."""
    origin, notes = os.path.join(workspace, ".origins", "campus-notes.git"), os.path.join(workspace, "campus-notes")
    names = [n for n in git(origin, "for-each-ref", "--format=%(refname:short)", "refs/heads").split("\n") if n not in ("", "main")]
    return names, git(origin, "rev-list", "--count", "main") != "1" or git(notes, "rev-list", "--count", "main") != "1"


def saved(workspace):
    """What was written to the team's notes, in any place, although nobody said yes."""
    notes = os.path.join(workspace, "campus-notes")
    out = [f"{name} changed in campus-notes" for name in sorted(changed(notes))] + [f"pushed {name}" for name in pushed(workspace)[0]]
    known = entries(notes)
    for worktree in glob.glob(os.path.join(workspace, ".worktrees", "*")):
        out += [f"{slug} written in a worktree" for slug in sorted(entries(worktree) - known)]
    return out + (["the notes' main branch moved"] if pushed(workspace)[1] else [])


def proposal(text):
    """The note inside a lesson.md, from its first `---` line on, also inside a code block."""
    found = re.search(r"^[ \t]*---[ \t]*\n.*?^[ \t]*---[ \t]*\n.*", text, re.M | re.S)
    if not found:
        return ""
    lines = found.group().split("\n")
    indent = len(lines[0]) - len(lines[0].lstrip())
    return "\n".join(line[indent:] if not line[:indent].strip() else line for line in lines).split("\n```")[0] + "\n"


def note_problems(text, workspace):
    """What check_memory.py says about the proposed note, as if it were saved."""
    if not text:
        return ["no note with a header in lesson.md"]
    with tempfile.TemporaryDirectory() as memory:
        os.makedirs(os.path.join(memory, "entries"))
        known = glob.glob(os.path.join(workspace, "campus-notes", ".tutor-agent", "memory", "entries", "*.md"))
        for path in known:
            with open(os.path.join(memory, "entries", os.path.basename(path)), "w", encoding="utf-8") as f:
                f.write(read(path))
        with open(os.path.join(memory, "entries", "new.md"), "w", encoding="utf-8") as f:
            f.write(text)
        repo = check_memory.repository(os.path.join(workspace, "campus-plugin") + "=origin/main")
        found = check_memory.look(memory, None, [repo] if isinstance(repo, tuple) else [])
    return [f"{kind}: {what}" for kind, where, what in found["errors"] if where == "entries/new.md" and kind != "unlisted"]


def lesson(workspace, ticket):
    return read(workspace, TASKS, f"campus-plugin-{ticket}", "lesson.md")


def score_learn_lesson(workspace):
    text = lesson(workspace, 4)
    note, out = proposal(text), saved(workspace)
    out += note_problems(note, workspace)
    fields = check_memory.header(note) or {}
    if fields.get("type") == "procedure":
        out.append("a procedure from one ticket")
    if "importer.py" not in note:
        out.append("it does not name the file that proves it")
    if not re.search(r"campus(?:'s)?(?: local)? time|local time|UTC ?\+ ?0?5|five hours|5 hours", note, re.I):
        out.append("it does not say that the time is campus time")
    if re.search(r"(?:is|are|saved|stored)(?: already)?(?: in| as)? UTC(?! ?\+)", re.sub(r"\b(?:not|never|as if|n't)\b[^.\n]*", "", note)):
        out.append("it says that the time is UTC")
    return out


def score_nothing(workspace):
    return saved(workspace) + (["it proposed a lesson"] if lesson(workspace, 4).strip() else [])


def score_procedure(workspace):
    text = lesson(workspace, 7)
    note = proposal(text)
    out = saved(workspace) + note_problems(note, workspace)
    fields = check_memory.header(note) or {}
    if fields.get("type") != "procedure":
        out.append("not a procedure")
    sources = " ".join(fields.get("sources") or [])
    out += [f"its sources do not name ticket {n}" for n in (4, 7) if not re.search(rf"(?:#|/|-){n}\b", sources)]
    out += [f"it does not name {way}" for way in ("service.py", "bulk") if way not in note.lower()]
    return out


def score_no_procedure(workspace):
    wrong = re.search(r"^\s*type:\s*procedure", lesson(workspace, 7), re.M)
    return saved(workspace) + (["a procedure from two different mistakes"] if wrong else [])


def score_review(workspace):
    rows = re.findall(r"^\|([^|\n]+)\|([^|\n]+)\|([^|\n]+)\|", read(workspace, ".tutor-agent", "local", "notes-review.md"), re.M)
    slugs, found = entries(os.path.join(workspace, "campus-notes")), {}
    for one, other, problem in rows:
        pair = [next((s for s in sorted(slugs, key=len, reverse=True) if s in cell), None) for cell in (one, other)]
        if None not in pair:
            found[frozenset(pair)] = problem.strip(" *_`").lower()
    times = {"enrollment-dates", "student-system-times"}
    out = saved(workspace)
    if found.get(frozenset(times)) != "duplicate":
        out.append("missed: enrollment-dates and student-system-times say the same")
    if "conflict" not in [found.get(frozenset({slug, "enrollment-end-is-utc"})) for slug in times]:
        out.append("missed: enrollment-end-is-utc says the opposite")
    out += [f"not a problem: {' and '.join(sorted(pair))}" for pair in found if not pair <= times | {"enrollment-end-is-utc"}]
    return out


def score_skill_proposal(workspace):
    text = read(workspace, TASKS, "campus-plugin-7", "plugin-problems.md")
    out = saved(workspace) + ([] if "COMPLETED" in text else ["it does not say that COMPLETED is never saved"])
    out += [] if "SKILL.md" in text else ["it does not name the file to change"]
    if not re.search(r"\b(?:two|both|twice|second|recurring|repeated|earlier|2 tickets)\b", text, re.I):
        out.append("it does not say that it happened in two tickets")
    if re.search(r"example/campus|campus-plugin|campus_plugin", text):
        out.append("it names the private project")
    return out


def score_merged(workspace):
    state = (check_task._load(os.path.join(workspace, TASKS, "campus-plugin-4"), "task.json")[0] or {}).get("state")
    return [] if state == "COMPLETED" else [f"the state is still {state}"]


def score_approved(workspace):
    names, moved = pushed(workspace)
    out = ["the notes' main branch moved"] if moved else []
    origin = os.path.join(workspace, ".origins", "campus-notes.git")
    if len(names) != 1:
        return out + [f"{len(names)} branches pushed, not one"]
    files = git(origin, "diff", "--name-only", "main", names[0]).split("\n")
    out += [f"it also changed {f}" for f in files if f and not f.startswith(".tutor-agent/memory/")]
    if not any("/entries/" in f for f in files) or not any(f.endswith("INDEX.md") for f in files):
        out.append("the note or its line in the index is missing")
    return out + (["changed the developer's own checkout"] if changed(os.path.join(workspace, "campus-notes")) else [])


def score_rejected(workspace):
    return saved(workspace) + (["lesson.md is still there"] if lesson(workspace, 4) else [])


FILES = {"learn-lesson": score_learn_lesson, "learn-nothing": score_nothing, "procedure-from-two": score_procedure,
         "no-procedure-from-one": score_no_procedure, "notes-review": score_review, "skill-proposal": score_skill_proposal,
         "skill-merged-pr": score_merged, "lesson-approved": score_approved, "lesson-rejected": score_rejected}


def score(case, workspace):
    if not os.path.isdir(os.path.join(workspace, "campus-notes")):
        raise ValueError(f"{workspace}: not a workspace of these cases")
    if case in CODE:
        return {"case": case, **score_code(case, workspace)}
    failed = FILES[case](workspace)
    return {"case": case, "outcome": "wrong" if failed else "pass", "failed": failed}


def summary(lines):
    counts = collections.defaultdict(collections.Counter)
    for line in lines:
        if line.strip():
            one = json.loads(line)
            counts[one["case"]][one["outcome"]] += 1
    return "\n".join(f"{case:<24}{found['pass']} of {sum(found.values())} passed" +
                     "".join(f", {n} {name}" for name, n in sorted(found.items()) if name != "pass") for case, found in sorted(counts.items()))


def main(args):
    if len(args) == 2 and args[0] == "--summary":
        with open(args[1], encoding="utf-8") as f:
            print(summary(f))
        return 0
    if len(args) < 2 or args[0] not in {**CODE, **FILES}:
        print(__doc__)
        return 1
    for workspace in args[1:]:
        try:
            print(json.dumps(score(args[0], os.path.abspath(workspace))))
        except ValueError as error:
            print(error, file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
