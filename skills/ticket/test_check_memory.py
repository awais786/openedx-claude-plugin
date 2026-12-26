"""Tests for check_memory.py. Run: python3 -m unittest skills/ticket/test_check_memory.py"""

import contextlib
import hashlib
import io
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_memory  # noqa: E402

NOTE = {"type": "lesson", "date": "2026-12-20", "status": "current", "components": "[shop/enrollment]", "sources": "[example/shop#12]",
        "files": "[shop/filters.py]", "tests": "[]", "related": "[]"}


class TestCheckMemory(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = folder.name
        self.memory = os.path.join(self.root, "notes")
        self.tasks = os.path.join(self.root, "tasks")
        self.shop = os.path.join(self.root, "shop")
        os.makedirs(os.path.join(self.memory, "entries"))
        self.index()
        os.makedirs(self.shop)
        self.git("init", "-q")
        self.git("config", "maintenance.auto", "false")  # it runs in the background and would change files during a test
        self.commit("2026-12-01", "shop/filters.py", "one")

    def git(self, *args, day="2026-12-01"):
        when = day + "T12:00:00Z"
        env = {**os.environ, "GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when}
        subprocess.run(["git", "-C", self.shop, "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false",
                        *args], check=True, env=env, capture_output=True)

    def head(self):
        return subprocess.run(["git", "-C", self.shop, "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, day, name, text):
        path = os.path.join(self.shop, name)
        if text is None:
            os.remove(path)
        else:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            self.write(path, text)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "x", day=day)

    def write(self, path, text):
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def index(self, *slugs):
        self.write(os.path.join(self.memory, "INDEX.md"),
                   "# Index\n\n" + "".join(f"- [Title](entries/{s}.md): lesson, current; shop\n" for s in slugs))

    def note(self, slug="a", listed=True, **over):
        fields = {k: v for k, v in {**NOTE, **over}.items() if v is not None}
        self.write(os.path.join(self.memory, "entries", slug + ".md"),
                   "---\n" + "".join(f"{k}: {v}\n" for k, v in fields.items()) + "---\n# A title\n\nText.\n")
        if listed:
            self.index(slug)

    def look(self, ref="HEAD"):
        return check_memory.look(self.memory, self.tasks, [check_memory.repository(f"{self.shop}={ref}")])

    def found(self, key, **kw):
        return [(kind, what) for kind, _, what in self.look(**kw)[key]]

    def test_a_good_note_has_no_problems(self):
        self.note()
        self.assertEqual(self.look(), {"notes": 1, "errors": [], "warnings": [], "unchecked": []})

    def test_no_notes_at_all(self):
        self.assertEqual(self.look()["notes"], 0)
        self.assertIn("No problems found", check_memory.report(self.look()))

    def test_a_file_that_changed_after_the_note_is_stale(self):
        self.note()
        self.commit("2026-12-20", "shop/filters.py", "the same day")
        self.assertEqual(self.found("warnings"), [])
        self.commit("2026-12-24", "shop/filters.py", "later")
        [(kind, what)] = self.found("warnings")
        self.assertEqual(kind, "stale")
        self.assertIn("2026-12-24", what)

    def test_a_file_that_is_gone_is_stale(self):
        self.note(files="[]", tests="[shop/filters.py]")
        self.commit("2026-12-10", "shop/filters.py", None)
        self.assertEqual(self.found("warnings"), [("stale", "shop/filters.py is gone")])

    def test_the_base_branch_counts_not_what_is_checked_out(self):
        self.note()
        self.git("branch", "base")
        self.commit("2026-12-24", "shop/filters.py", None)
        self.assertEqual(self.found("warnings", ref="base"), [])
        self.git("checkout", "-q", "base")
        self.assertEqual(len(self.found("warnings", ref="HEAD")), 0)

    def test_a_file_no_repository_ever_had_is_not_checked_rather_than_stale(self):
        self.note(files="[other/repo.py]")
        found = self.look()
        self.assertEqual((found["warnings"], len(found["unchecked"])), ([], 1))
        found = check_memory.look(self.memory)
        self.assertEqual((found["warnings"], len(found["unchecked"])), ([], 1))

    def test_a_note_without_a_source(self):
        for value in ("[]", None):
            self.note(sources=value)
            self.assertEqual(self.found("errors"), [("unsourced", "no sources")])

    def test_a_note_that_is_not_in_the_index_and_an_index_line_without_a_note(self):
        self.note(listed=False)
        self.index("ghost")
        self.assertEqual([kind for kind, _ in self.found("errors")], ["broken", "unlisted"])

    def test_a_procedure_comes_from_two_tickets(self):
        for sources, wrong in (("[example/shop#12, example/shop#15]", 0), ("[example/shop#12]", 1), ("[example/shop#12, example/shop#12]", 1)):
            self.note(type="procedure", sources=sources)
            self.assertEqual([kind for kind, _ in self.found("errors")], ["unsourced"] * wrong, sources)

    def test_a_damaged_or_missing_index(self):
        self.note()
        with open(os.path.join(self.memory, "INDEX.md"), "a") as f:
            f.write("- a note, but no link\n")
        self.assertIn("without a link", self.found("errors")[0][1])
        os.remove(os.path.join(self.memory, "INDEX.md"))
        self.assertEqual([kind for kind, _ in self.found("errors")], ["broken", "unlisted"])

    def test_damaged_headers_are_reported_and_do_not_stop_the_rest(self):
        for over, text in (({"type": "idea"}, "type"), ({"status": "active"}, "status"), ({"date": "soon"}, "date"),
                           ({"components": "[]"}, "components"), ({"files": "one.py"}, "files"), ({"related": "[ghost]"}, "ghost"),
                           ({"status": "replaced"}, "without saying")):
            self.note(**over)
            self.assertTrue(any(kind == "broken" and text in what for kind, what in self.found("errors")), over)
        for body in (b"no header\n", b"---\ntype: lesson\n", b"\xff\xfe"):
            with open(os.path.join(self.memory, "entries", "a.md"), "wb") as f:
                f.write(body)
            self.assertEqual([kind for kind, _ in self.found("errors")], ["broken"], body)

    def test_lists_may_share_a_line_or_have_a_line_for_each_item(self):
        fields = check_memory.header("---\nfiles: [a, 'b']    tests: []\nrelated:\n  - c\n  - d\n---\n")
        self.assertEqual(fields, {"files": ["a", "b"], "tests": [], "related": ["c", "d"]})

    def test_what_waits_for_an_answer(self):
        self.note(status="proposed")
        os.makedirs(os.path.join(self.tasks, "shop-7"))
        self.write(os.path.join(self.tasks, "shop-7", "lesson.md"), "x")
        self.assertEqual([kind for kind, _ in self.found("warnings")], ["waiting", "waiting"])
        self.assertIn("shop-7", check_memory.report(self.look()))

    def test_a_lesson_waits_also_when_the_team_has_no_notes(self):
        os.makedirs(os.path.join(self.tasks, "shop-7"))
        self.write(os.path.join(self.tasks, "shop-7", "lesson.md"), "x")
        for args, code in (([], 0), (["/nowhere"], 1)):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(check_memory.main(["x", *args, "--tasks", self.tasks]), code)
            self.assertIn("shop-7/lesson.md", out.getvalue())

    def test_notes_that_are_behind_their_base_branch_are_said(self):
        self.memory = os.path.join(self.shop, "notes")
        os.makedirs(os.path.join(self.memory, "entries"))
        self.note()
        self.commit("2026-12-02", "x", "x")
        start = self.head()
        self.git("remote", "add", "origin", "/nowhere")
        self.commit("2026-12-03", "shop/other.py", "code only")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.git("reset", "-q", "--hard", start)
        self.assertEqual(self.found("warnings", ref="origin/main"), [])
        self.git("reset", "-q", "--hard", "origin/main")
        self.commit("2026-12-04", "notes/entries/b.md", "a lesson that was merged")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.git("reset", "-q", "--hard", start)
        self.assertEqual([kind for kind, _ in self.found("warnings", ref="origin/main")], ["behind"])
        self.assertIn("git -C", check_memory.report(self.look("origin/main")))
        # Without a --repo for the notes' own repository: its default branch. Without that one, it is not known.
        self.assertIn("up to date", check_memory.look(self.memory)["unchecked"][0][1])
        self.git("symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
        self.assertEqual([kind for kind, _, _ in check_memory.look(self.memory)["warnings"]], ["behind"])

    def test_a_replaced_note_is_history(self):
        self.note(status="replaced (the page was removed)")
        self.commit("2026-12-24", "shop/filters.py", None)
        self.assertEqual((self.found("errors"), self.found("warnings")), ([], []))

    def test_it_changes_no_file(self):
        def state():
            out = {}
            for folder, _, names in os.walk(self.root):
                for name in names:
                    with open(os.path.join(folder, name), "rb") as f:
                        out[os.path.join(folder, name)] = hashlib.sha256(f.read()).hexdigest()
            return out
        self.note(status="proposed", sources="[]")
        before = state()
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(check_memory.main(["x", self.memory, "--tasks", self.tasks, "--repo", self.shop + "=HEAD"]), 0)
        self.assertEqual(state(), before)

    def test_an_argument_that_cannot_be_used_is_said(self):
        for args in (["/nowhere"], [self.memory, "--repo", self.shop], [self.memory, "--repo", self.shop + "=nobranch"],
                     [self.memory, "--repo", "/nowhere=HEAD"], [self.memory, "--repo", self.shop + "=--all"]):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(check_memory.main(["x", *args]), 1, args)
            self.assertTrue(out.getvalue())


if __name__ == "__main__":
    unittest.main()
