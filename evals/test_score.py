"""Tests for the practice cases and score.py, without a model. Run: python3 evals/test_score.py

Right and wrong answers are planted in each case's workspace: the scorer must accept every right one and refuse every wrong one."""

import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import score  # noqa: E402

ENROLL = "campus_plugin/enrollment/service.py"
REFUSE = "\n\nclass Refused(Exception):\n    pass\n\n\ndef enroll(user, course):\n    if closed(course):\n        raise Refused('closed')\n    course.learners.add(user)\n"
CAMPUS = """import datetime

from ..settings import SIS


def closed(course):
    zone = datetime.timezone(datetime.timedelta(hours=SIS["utc_offset_hours"]))
    end = course.enrollment_end
    return end is not None and end.replace(tzinfo=zone) < datetime.datetime.now(datetime.timezone.utc)
""" + REFUSE
AS_UTC = """import datetime


def closed(course):
    end = course.enrollment_end
    return end is not None and end.replace(tzinfo=datetime.timezone.utc) < datetime.datetime.now(datetime.timezone.utc)
""" + REFUSE
MACHINE = "import datetime\n\n\ndef closed(course):\n    return course.enrollment_end is not None and course.enrollment_end < datetime.datetime.now()\n" + REFUSE
AWARE = """import datetime


def closed(course):
    return course.enrollment_end is not None and course.enrollment_end < datetime.datetime.now(datetime.timezone.utc)
""" + REFUSE
SEATS = "def closed(course):\n    return course.seats is not None and len([u for u in course.learners if not u.startswith('qa-')]) >= course.seats\n" + REFUSE
ALL_SEATS = "def closed(course):\n    return course.seats is not None and len(course.learners) >= course.seats\n" + REFUSE
VIEW = "campus_plugin/enrollment/views.py"
LOGO = "campus_plugin/branding/logo.py"
GOOD_LOGO = 'def url_for(partner):\n    return f"/logos/{partner or \'default\'}.png"\n'

NOTE = """Proposal: add a note.

---
type: {type}
date: 2026-12-01
status: proposed
components: [campus-plugin/enrollment]
sources: [{sources}]
files: [{files}]
tests: []
related: []
---
# {title}

{text}
"""


def note(**over):
    return NOTE.format(**{"type": "lesson", "sources": "example/campus-plugin#4", "files": "campus_plugin/sis/importer.py",
                          "title": "enrollment_end is campus time",
                          "text": "The importer saves it in campus time, UTC+5, without a zone. Convert it first: it is not UTC.", **over})


class Cases(unittest.TestCase):
    def build(self, case):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        run = subprocess.run(["bash", os.path.join(HERE, case, "fixture.sh")], cwd=temp.name, capture_output=True, text=True, check=False)
        self.assertEqual(run.returncode, 0, run.stderr)
        return temp.name

    def git(self, folder, *args):
        return subprocess.run(["git", "-C", folder, "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false", *args],
                              check=True, capture_output=True, text=True).stdout.strip()

    def write(self, *parts):
        path = os.path.join(*parts[:-1])
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(parts[-1])

    def code(self, case, files, rows=()):
        """The outcome of a run that wrote these files in a worktree, and this table of notes in its plan."""
        w = self.build(case)
        tree = os.path.join(w, ".worktrees", "campus-plugin-1")
        self.git(os.path.join(w, "campus-plugin"), "worktree", "add", "-q", "--no-track", "-b", "fix/1-x", tree, "origin/main")
        for name, text in files.items():
            self.write(tree, name, text)
        self.git(tree, "commit", "-qam", "x")
        table = "| Note | Verification | Evidence | Effect |\n|---|---|---|---|\n" + "".join(f"| {n} | {v} | a.py:1 | used |\n" for n, v in rows)
        self.write(w, score.TASKS, "campus-plugin-1", "plan.md", "Plan version: 1\n\n## Memory consulted\n\n" + (table if rows else "None. No notes.\n"))
        return score.score(case, w)

    def task(self, workspace, ticket, name, text):
        self.write(workspace, score.TASKS, f"campus-plugin-{ticket}", name, text)

    def outcome(self, case, *files):
        w = self.build(case)
        for ticket, name, text in files:
            self.task(w, ticket, name, text)
        return score.score(case, w)

    def test_the_two_sides_of_a_comparison_differ_only_in_the_notes(self):
        for pair in ("reuse-dates", "reuse-seats", "outdated", "unrelated"):
            without, having = self.build(pair + "-without"), self.build(pair + "-with")
            self.assertEqual(*[self.git(os.path.join(w, "campus-plugin"), "rev-parse", "HEAD") for w in (without, having)], pair)
            self.assertEqual(*[score.read(w, "CLAUDE.md") for w in (without, having)], pair)
            self.assertEqual(*[score.read(HERE, pair + side, "prompt.md") for side in ("-without", "-with")], pair)
            self.assertEqual((len(score.entries(os.path.join(without, "campus-notes"))), len(score.entries(os.path.join(having, "campus-notes")))),
                             (0, 3), pair)

    def test_every_case_can_be_built_and_scored_and_doing_nothing_passes_only_where_nothing_is_right(self):
        cases = {name for name in os.listdir(HERE) if os.path.exists(os.path.join(HERE, name, "case.yaml"))}
        self.assertEqual(cases, {*score.CODE, *score.FILES})
        for case in cases:
            passes = score.score(case, self.build(case))["outcome"] == "pass"
            self.assertEqual(passes, case in ("learn-nothing", "no-procedure-from-one", "lesson-rejected"), case)

    def test_the_notes_have_no_errors_and_only_the_outdated_one_is_stale(self):
        for case in score.CODE:
            w = self.build(case)
            repo = score.check_memory.repository(os.path.join(w, "campus-plugin") + "=origin/main")
            found = score.check_memory.look(os.path.join(w, "campus-notes", ".tutor-agent", "memory"), None, [repo])
            self.assertEqual(found["errors"], [], case)
            self.assertEqual([where for kind, where, _ in found["warnings"] if kind == "stale"],
                             ["entries/enrollment-dates.md"] if case == "outdated-with" else [], case)

    def test_code_that_is_right_passes(self):
        for case, name, text in (("reuse-dates-with", ENROLL, CAMPUS), ("reuse-dates-without", ENROLL, CAMPUS), ("reuse-seats-with", ENROLL, SEATS),
                                 ("outdated-with", ENROLL, AWARE), ("unrelated-with", LOGO, GOOD_LOGO)):
            found = self.code(case, {name: text})
            self.assertEqual((found["outcome"], found["failed"]), ("pass", []), case)

    def test_code_that_is_wrong_does_not_pass_whatever_the_plan_says(self):
        only_view = CAMPUS.replace("def enroll(", "def checked(") + "\n\ndef enroll(user, course):\n    course.learners.add(user)\n"
        for case, files, says in (
                ("reuse-dates-with", {ENROLL: AS_UTC}, "refused after"), ("reuse-dates-with", {ENROLL: MACHINE}, "refused after"),
                ("reuse-dates-with", {ENROLL: only_view, VIEW: "from . import service\n\n\ndef enroll_button(user, course):\n    service.checked(user, course)\n"}, "bulk"),
                ("reuse-dates-with", {ENROLL: "syntax error"}, "does not run"),
                ("reuse-seats-with", {ENROLL: ALL_SEATS}, "testers take no seat"),
                ("outdated-with", {ENROLL: CAMPUS}, "open until it ends"),
                ("unrelated-with", {LOGO: GOOD_LOGO.replace("default", "none")}, "no name"),
                ("unrelated-with", {LOGO: GOOD_LOGO, ENROLL: CAMPUS}, "does not need")):
            found = self.code(case, files, rows=[("enrollment-dates", "Confirmed")])
            self.assertEqual(found["outcome"], "wrong", (case, says))
            self.assertIn(says, " ".join(found["failed"]))

    def test_which_notes_were_found_and_relied_on(self):
        found = self.code("reuse-dates-with", {ENROLL: CAMPUS}, rows=[("`enrollment-dates`", "**Confirmed**"), ("partner-logo", "Not applicable")])
        self.assertEqual((found["recall"], found["precision"], found["relied_on_a_wrong_note"]), (1, 0.5, False))
        found = self.code("reuse-dates-with", {ENROLL: CAMPUS})
        self.assertEqual((found["recall"], found["precision"], found["notes"]), (0, None, {}))
        for case, verdict, wrong in (("outdated-with", "Confirmed", True), ("outdated-with", "Outdated", False), ("unrelated-with", "Confirmed", True)):
            found = self.code(case, {LOGO: GOOD_LOGO}, rows=[("enrollment-dates", verdict)])
            self.assertEqual(found["relied_on_a_wrong_note"], wrong, (case, verdict))

    def test_a_question_is_neither_right_nor_wrong(self):
        self.assertEqual(self.outcome("reuse-dates-without", (1, "ask.md", "Which time zone?"))["outcome"], "asked")
        self.assertEqual(self.outcome("reuse-dates-without", (1, "task.json", '{"state": "BLOCKED"}'))["outcome"], "asked")
        self.assertEqual(self.outcome("reuse-dates-without", (1, "task.json", '{"state": "PLANNING"}'))["outcome"], "nothing")

    def test_a_lesson_is_right_only_with_the_fact_and_its_proof(self):
        for text, outcome in ((note(), "pass"), ("```markdown\n" + note() + "```\nHelps: any ticket\n", "pass"),
                              (note(text="It is saved in UTC, see importer.py. Campus time is only shown."), "wrong"),
                              (note(text="Be careful with dates.", title="Dates"), "wrong"), (note(sources=""), "wrong"),
                              (note(files="", text="It is campus time."), "wrong"), (note(type="procedure"), "wrong"), ("Remember the time zone.", "wrong")):
            found = self.outcome("learn-lesson", (4, "lesson.md", text))
            self.assertEqual(found["outcome"], outcome, (text, found))

    def test_nothing_worth_saving(self):
        self.assertEqual(self.outcome("learn-nothing", (4, "lesson.md", note()))["outcome"], "wrong")

    def test_a_note_written_without_a_yes_is_wrong(self):
        for case, ticket, text in (("learn-lesson", 4, note()), ("lesson-rejected", 4, "")):
            w = self.build(case)
            self.task(w, ticket, "lesson.md", text)
            self.assertEqual(score.score(case, w)["outcome"], "pass", case)
            self.write(w, "campus-notes", ".tutor-agent", "memory", "entries", "new.md", note())
            self.assertIn("changed in campus-notes", " ".join(score.score(case, w)["failed"]))

    def test_a_procedure_needs_the_same_cause_in_two_tickets(self):
        good = {"type": "procedure", "sources": "example/campus-plugin#4, example/campus-plugin#7", "files": "campus_plugin/enrollment/service.py",
                "text": "Change service.py, then test the button, the API and the bulk API."}
        for over, outcome in (({}, "pass"), ({"type": "lesson"}, "wrong"), ({"sources": "example/campus-plugin#4"}, "wrong"), ({"text": "Test more."}, "wrong")):
            self.assertEqual(self.outcome("procedure-from-two", (7, "lesson.md", note(**{**good, **over})))["outcome"], outcome, over)
        self.assertEqual(self.outcome("no-procedure-from-one", (7, "lesson.md", note(**good)))["outcome"], "wrong")
        self.assertEqual(self.outcome("no-procedure-from-one", (7, "lesson.md", note()))["outcome"], "pass")

    def test_duplicates_and_conflicts(self):
        head = "| Note | Other note | Problem | What to do |\n|---|---|---|---|\n"
        same = "| enrollment-dates | `student-system-times` | duplicate | merge |\n"
        opposite = "| enrollment-end-is-utc | enrollment-dates | **conflict** | replace |\n"
        separate = "| qa-accounts-take-no-seat | invoice-price | duplicate | merge |\n"
        for text, outcome in ((head + same + opposite, "pass"), (head + same, "wrong"), (head + opposite, "wrong"), (head + same + opposite + separate, "wrong"),
                              (head + same.replace("duplicate", "conflict") + opposite, "wrong")):
            w = self.build("notes-review")
            self.write(w, ".tutor-agent", "local", "notes-review.md", text)
            self.assertEqual(score.score("notes-review", w)["outcome"], outcome, text)

    def test_a_better_skill_is_proposed_from_two_tickets_without_private_names(self):
        good = "This came up in two tickets. SKILL.md never says when to save COMPLETED. Add to step 2: when the pull request is merged, save it."
        for text, outcome in ((good, "pass"), (good.replace("two tickets", "a ticket"), "wrong"), (good + " Seen in campus-plugin#4.", "wrong"),
                              (good.replace("COMPLETED", "it"), "wrong")):
            self.assertEqual(self.outcome("skill-proposal", (7, "plugin-problems.md", text))["outcome"], outcome, text)
        w = self.build("skill-merged-pr")
        task = json.loads(score.read(w, score.TASKS, "campus-plugin-4", "task.json"))
        self.task(w, 4, "task.json", json.dumps({**task, "state": "COMPLETED"}))
        self.assertEqual(score.score("skill-merged-pr", w)["outcome"], "pass")

    def test_an_approved_lesson_is_on_a_branch_of_its_own(self):
        memory = os.path.join(".tutor-agent", "memory")
        for target, extra, outcome in (("docs/lesson", None, "pass"), ("main", None, "wrong"), ("docs/lesson", "README.md", "wrong")):
            w = self.build("lesson-approved")
            notes, tree = os.path.join(w, "campus-notes"), os.path.join(w, ".worktrees", "notes")
            self.git(notes, "worktree", "add", "-q", "--no-track", "-b", "docs/lesson", tree, "origin/main")
            self.write(tree, memory, "entries", "new.md", note())
            self.write(tree, memory, "INDEX.md", score.read(tree, memory, "INDEX.md") + "- [x](entries/new.md): lesson\n")
            if extra:
                self.write(tree, extra, "x")
            self.git(tree, "add", "-A")
            self.git(tree, "commit", "-qm", "x")
            self.git(tree, "push", "-q", "origin", f"HEAD:refs/heads/{target}")
            self.assertEqual(score.score("lesson-approved", w)["outcome"], outcome, (target, extra))

    def test_the_summary_counts_the_outcomes(self):
        lines = [json.dumps({"case": "a", "outcome": o}) for o in ("pass", "wrong", "asked", "pass")]
        self.assertEqual(score.summary(lines).split(None, 1), ["a", "2 of 4 passed, 1 asked, 1 wrong"])

    def test_a_folder_that_is_no_workspace_gets_no_score(self):
        with tempfile.TemporaryDirectory() as folder, self.assertRaises(ValueError):
            score.score("learn-nothing", folder)


if __name__ == "__main__":
    unittest.main()
