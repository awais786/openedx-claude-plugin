"""Tests for ladder.py. Run: python3 -m unittest skills/ticket/test_ladder.py"""

import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ladder  # noqa: E402

DONE = {"status": "done"}


def task(number=10, stages=None, **more):
    return {"ticket": f"https://github.com/o/r/issues/{number}", "state": "IMPLEMENTING", "stages": stages or {}, **more}


class Line(unittest.TestCase):
    def test_marks_done_current_and_pending(self):
        line = ladder.ladder(task(stages={"define": DONE, "learn": {"status": "skipped", "reason": "x"}}), color=False)
        self.assertEqual(line, "#10  ✔ define → – learn → ▶ research → ○ plan → ○ worktree → ○ build → ○ check → ○ e2e "
                               "→ ○ pr → ○ remember")

    def test_says_when_people_must_act(self):
        for state, text in (("AWAITING_APPROVAL", "waiting for approval"), ("BLOCKED", "blocked")):
            line = ladder.ladder(task(state=state, stages={"define": DONE}), color=False)
            self.assertIn("⏸ learn", line)
            self.assertTrue(line.endswith(text), line)

    def test_all_done_has_no_current_stage(self):
        line = ladder.ladder(task(stages={name: DONE for name in ladder.STAGES}), color=False)
        self.assertNotIn("▶", line)

    def test_odd_task_json_does_not_break_it(self):
        self.assertIn("▶ define", ladder.ladder({"stages": ["x"], "ticket": None}, color=False))
        self.assertIn("▶ define", ladder.ladder({"stages": {"define": "done"}}, color=False))


class Find(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = pathlib.Path(temp.name)
        self.workspace = self.root / "workspace"
        (self.workspace / ".worktrees" / "repo-10").mkdir(parents=True)
        (self.root / "other").mkdir()

    def save(self, name, value, age=0):
        path = self.workspace / ".tutor-agent" / "local" / "tasks" / name / "task.json"
        path.parent.mkdir(parents=True)
        path.write_text(value if isinstance(value, str) else json.dumps(value))
        os.utime(path, (1_000_000 - age, 1_000_000 - age))

    def number(self, folder, session="s"):
        found = ladder.find(str(folder), session)
        return found and found["ticket"].rsplit("/", 1)[1]

    def test_newest_unfinished_ticket_of_the_workspace(self):
        self.save("r-9", task(9, state="PR_READY"))
        self.save("r-10", task(10), age=10)
        self.save("r-8", task(8), age=20)
        self.assertEqual(self.number(self.workspace / ".worktrees" / "repo-10"), "10")

    def test_the_sessions_own_ticket_wins_even_when_finished(self):
        self.save("r-10", task(10))
        self.save("r-9", task(9, state="PR_READY", sessions=["mine"]), age=10)
        self.assertEqual(self.number(self.workspace, "mine"), "9")

    def test_a_session_started_next_to_the_workspace_shows_only_its_own_ticket(self):
        self.save("r-10", task(10, sessions=["mine"]))
        self.assertEqual(self.number(self.root / "other", "mine"), "10")
        self.assertIsNone(self.number(self.root / "other", "another"))

    def test_a_half_written_file_is_skipped(self):
        self.save("r-10", '{"ticket": ')
        self.save("r-9", task(9), age=10)
        self.assertEqual(self.number(self.workspace), "9")

    def run_script(self, *args, stdin=""):
        return subprocess.run([sys.executable, ladder.__file__, *args], input=stdin, capture_output=True, text=True,
                              check=False)

    def test_as_a_status_line_and_with_a_task_folder(self):
        self.save("r-10", task(10))
        out = self.run_script(stdin=json.dumps({"session_id": "s", "cwd": str(self.workspace)}))
        self.assertIn("#10", out.stdout)
        out = self.run_script(str(self.workspace / ".tutor-agent/local/tasks/r-10"))
        self.assertTrue(out.stdout.startswith("#10  ▶ define"), out.stdout)

    def test_a_task_folder_without_task_json_is_not_an_error(self):
        out = self.run_script(str(self.workspace))
        self.assertEqual((out.returncode, out.stdout, out.stderr), (0, "no task.json yet\n", ""))

    def test_prints_nothing_when_there_is_no_ticket_or_bad_input(self):
        for stdin in (json.dumps({"session_id": "s", "cwd": str(self.root / "other")}), "", "[]", "{"):
            out = self.run_script(stdin=stdin)
            self.assertEqual((out.returncode, out.stdout, out.stderr), (0, "", ""), stdin)


if __name__ == "__main__":
    unittest.main()
