"""Tests for ladder.py. Run: python3 -m unittest skills/openedx/test_ladder.py"""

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


class Final(unittest.TestCase):
    def test_one_line_per_stage_with_time_cost_reason_and_total(self):
        at = {"status": "done", "started_at": "2026-12-24T10:00:00Z", "finished_at": "2026-12-24T10:04:00Z"}
        text = ladder.final(task(
            stages={**{name: at for name in ladder.STAGES}, "e2e": {"status": "skipped", "reason": "a README"}},
            cost={name: {"main": {"usd": 0.25}, "agent": {"usd": 0.25}} for name in ladder.STAGES if name != "e2e"},
            pr="https://github.com/o/r/pull/2"))
        self.assertEqual(len(text.splitlines()), 13)
        self.assertRegex(text, r"^Ticket #10\n✔ define +4 min  \$0.50\n")
        self.assertRegex(text, r"– e2e +skipped: a README")
        self.assertIn("Total: $4.50", text)
        self.assertTrue(text.endswith("pull/2"))

    def test_waiting_and_unknown_costs_are_said(self):
        text = ladder.final(task(state="AWAITING_APPROVAL", stages={"define": DONE}))
        self.assertTrue(text.startswith("Ticket #10 (waiting for approval)\n✔ define"), text)
        self.assertIn("cost unknown", text)
        self.assertIn("⏸ learn", text)
        self.assertTrue(text.endswith("Total: unknown"))
        some = ladder.final(task(stages={"define": DONE, "learn": DONE}, cost={"define": {"main": {"usd": 1}}}))
        self.assertIn("Total: at least $1.00", some)

    def test_odd_task_json_does_not_break_it(self):
        for odd in ({}, {"ticket": "typed", "state": "BLOCKED"}, {"stages": ["x"], "cost": [1]},
                    {"stages": {"define": {"status": "done", "started_at": 1}}, "cost": {"define": {"main": 3}}}):
            self.assertIn("define", ladder.final(odd))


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

    def test_a_damaged_task_json_is_named(self):
        for text in ("{", "[]"):
            (self.workspace / "task.json").write_text(text)
            out = self.run_script(str(self.workspace), "--final")
            self.assertEqual((out.returncode, out.stderr), (0, ""))
            self.assertIn("task.json cannot be read", out.stdout)

    def test_prints_nothing_when_there_is_no_ticket_or_bad_input(self):
        for stdin in (json.dumps({"session_id": "s", "cwd": str(self.root / "other")}), "", "[]", "{"):
            out = self.run_script(stdin=stdin)
            self.assertEqual((out.returncode, out.stdout, out.stderr), (0, "", ""), stdin)


if __name__ == "__main__":
    unittest.main()
