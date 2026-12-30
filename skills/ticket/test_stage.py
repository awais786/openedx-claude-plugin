"""Tests for stage.py. Run: python3 -m unittest skills/ticket/test_stage.py"""

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_task  # noqa: E402
import save_task  # noqa: E402
import stage  # noqa: E402

COST = {"main": {"tokens": 10, "usd": 0.5, "unpriced_models": []}}


class Stage(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = os.path.join(temp.name, ".tutor-agent", "local", "tasks", "app-1")
        save_task.save(self.folder, {"ticket": "https://github.com/o/r/issues/1", "risk": "low", "state": "NEW",
                                     "plan_version": 0, "author_association": "OWNER", "fork": False})

    def run_it(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = stage.main(["stage.py", self.folder, *args])
        with open(os.path.join(self.folder, "task.json"), encoding="utf-8") as f:
            return code, out.getvalue(), json.load(f)

    def test_one_call_ends_a_stage_starts_the_next_and_shows_the_ladder(self):
        self.run_it("--start", "define", "--session", "s1")
        with mock.patch.object(stage, "_cost", return_value=COST):
            code, out, task = self.run_it("--done", "define", "--start", "learn", "--session", "s1")
        self.assertEqual(code, 0)
        self.assertIn("✔ define → ▶ learn", out)
        self.assertEqual((task["state"], task["sessions"], task["cost"]["define"]), ("PROJECT_ANALYSIS", ["s1"], COST))
        self.assertTrue(task["stages"]["define"]["finished_at"] and task["stages"]["learn"]["started_at"])

    def test_a_session_that_resumes_the_ticket_is_saved(self):
        self.run_it("--start", "define", "--session", "s1")
        code, out, task = self.run_it("--session", "s2")
        self.assertEqual((code, task["sessions"], task["state"], task["stages"]["define"]["session"]), (0, ["s1", "s2"], "UNDERSTANDING", "s1"))
        self.assertIn("▶ define", out)

    def test_a_stage_that_runs_again_adds_its_cost_and_done_twice_does_not(self):
        with mock.patch.object(stage, "_cost", return_value=COST):
            for _ in range(2):
                self.run_it("--start", "check", "--session", "s1")
                self.run_it("--done", "check", "--session", "s1")
            _, _, task = self.run_it("--done", "check", "--session", "s1")
        self.assertEqual(task["cost"]["check"]["main"], {"tokens": 20, "usd": 1.0, "unpriced_models": []})

    def test_the_cost_is_read_from_the_sessions_file(self):
        config = os.path.join(self.folder, "claude")
        os.makedirs(os.path.join(config, "projects", "x"))
        with open(os.path.join(config, "projects", "x", "s1.jsonl"), "w") as f:
            f.write(json.dumps({"type": "assistant", "timestamp": "2999-01-01T00:00:00Z", "message": {
                "id": "m", "model": "claude-opus-5-6", "usage": {"input_tokens": 1_000_000}}}))
        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": config}):
            self.run_it("--start", "define")
            _, _, task = self.run_it("--done", "define", "--session", "s1")
            self.run_it("--start", "learn")
            code, _, unknown = self.run_it("--done", "learn", "--session", "gone")
        self.assertEqual(task["cost"]["define"]["main"]["usd"], 4)
        self.assertEqual((code, "learn" in unknown["cost"]), (0, False))

    def test_the_first_stage_counts_from_the_command(self):
        def line(kind, at, **message):
            return json.dumps({"type": kind, "timestamp": at, "message": message}) + "\n"
        config = os.path.join(self.folder, "claude")
        os.makedirs(os.path.join(config, "projects", "x"))
        usage = {"model": "claude-opus-5-6", "usage": {"input_tokens": 1_000_000}}
        asked = "<command-message>openedx:ticket</command-message>\n<command-name>/openedx:ticket</command-name>"
        with open(os.path.join(config, "projects", "x", "s1.jsonl"), "w") as f:
            f.write(line("assistant", "2026-01-01T10:00:00Z", id="before", **usage) + line("user", "2026-01-01T10:01:00.524Z", content=asked)
                    + line("assistant", "2026-01-01T10:02:00Z", id="reads the ticket", **usage)
                    + line("user", "2026-01-01T10:03:00Z", content=[{"type": "text", "text": asked}]))
        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": config}):
            self.run_it("--start", "define", "--session", "s1")
            _, _, task = self.run_it("--done", "define", "--start", "learn", "--session", "s1")
            self.assertEqual(task["cost"]["define"]["main"]["usd"], 4)
            self.assertEqual(task["stages"]["define"]["started_at"], "2026-01-01T10:01:00.524Z")
            self.assertGreater(task["stages"]["learn"]["started_at"], "2026-06")
            _, _, again = self.run_it("--start", "define", "--session", "s1")
        self.assertGreater(again["stages"]["define"]["started_at"], "2026-06")

    def test_the_cost_of_a_stage_that_two_sessions_worked_on_is_both(self):
        def cost(_, session, __):
            return {"s1": COST, "s2": COST}.get(session)
        with mock.patch.object(stage, "_cost", side_effect=cost):
            self.run_it("--start", "plan", "--session", "s1")
            _, _, task = self.run_it("--done", "plan", "--session", "s2")
            self.assertEqual(task["cost"]["plan"]["main"]["usd"], 1.0)
            self.run_it("--start", "learn", "--session", "s2")
            _, _, task = self.run_it("--done", "learn", "--session", "s2")
            self.assertEqual(task["cost"]["learn"]["main"]["usd"], 0.5)

    def test_nothing_is_built_or_published_while_the_checker_finds_problems(self):
        for name in ("worktree", "build", "pr"):
            code, out, task = self.run_it("--start", name)
            self.assertEqual(code, 1)
            self.assertIn("no requirements", out)
            self.assertNotIn(name, task.get("stages", {}))

    def test_the_worktree_starts_when_the_checker_is_satisfied(self):
        save_task.save(self.folder, {"requirements": ["REQ-01"], "plan_version": 1})
        with open(os.path.join(self.folder, "plan.md"), "w") as f:
            f.write("Plan version: 1\nREQ-01\n")
        code, out, task = self.run_it("--start", "worktree")
        self.assertEqual((code, task["state"]), (1, "NEW"))
        self.assertIn("Memory consulted", out)
        with open(os.path.join(self.folder, "plan.md"), "a") as f:
            f.write("\n## Memory consulted\n\nNone. The team has no notes.\n\n## Not checked\n\nNone. All of it was read.\n")
        code, out, _ = self.run_it("--start", "worktree")
        self.assertEqual(code, 1)
        self.assertIn("stage research is not recorded", out)
        save_task.save(self.folder, {"stages": {"research": {"status": "done"}}})
        code, out, task = self.run_it("--start", "worktree")
        self.assertEqual((code, task["state"]), (0, "READY_TO_BUILD"), out)

    def test_code_written_after_a_skipped_research_is_found(self):
        repo = os.path.join(self.folder, "repo")

        def commit(name):
            os.makedirs(os.path.dirname(os.path.join(repo, name)), exist_ok=True)
            with open(os.path.join(repo, name), "a") as f:
                f.write("x\n")
            for args in (["add", "."], ["-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", name]):
                subprocess.run(["git", "-C", repo, *args], check=True)
            return subprocess.run(["git", "-C", repo, "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()

        subprocess.run(["git", "init", "-q", repo], check=True)
        base, before = commit("README.md"), commit("app/old.py")
        save_task.save(self.folder, {"requirements": ["REQ-01"], "plan_version": 1,
                                     "worktree": {"path": repo, "branch": "b", "base": base, "head": before, "commits": [before]},
                                     "stages": {"research": {"status": "skipped", "reason": "only documents"}}})
        with open(os.path.join(self.folder, "plan.md"), "w") as f:
            f.write("Plan version: 1\nREQ-01\n\n## Memory consulted\n\nNone. No notes.\n\n## Not checked\n\nNone. All was read.\n")
        code, out, task = self.run_it("--start", "build")
        self.assertEqual((code, task["stages"]["research"]["head"]), (0, before), out)
        commit("docs/a.md")
        commit("app/tests/test_a.py")
        self.assertEqual(check_task._repo(task)["unresearched"], [])
        commit("app/new.py")
        self.run_it("--start", "build")  # going back to build does not forget where the code began
        with open(os.path.join(self.folder, "task.json"), encoding="utf-8") as f:
            task = json.load(f)
        self.assertEqual(check_task._repo(task)["unresearched"], ["app/new.py"])
        _, _, task = self.run_it("--start", "research")
        self.assertNotIn("head", task["stages"]["research"])

    def test_a_waiting_ticket_does_not_go_on_by_itself(self):
        for state in ("AWAITING_APPROVAL", "BLOCKED"):
            save_task.save(self.folder, {"state": state})
            code, out, task = self.run_it("--start", "build")
            self.assertEqual((code, task["state"]), (1, state))
            self.assertIn(state, out)

    def test_going_back_puts_later_done_stages_back(self):
        save_task.save(self.folder, {"stages": {"build": {"status": "done"}, "check": {"status": "done"},
                                                "e2e": {"status": "done", "started_at": "x"},
                                                "remember": {"status": "skipped", "reason": "x"}}})
        _, _, task = self.run_it("--start", "check")
        self.assertEqual({name: s["status"] for name, s in task["stages"].items()},
                         {"build": "done", "check": "pending", "e2e": "pending", "remember": "skipped"})
        self.assertNotIn("started_at", task["stages"]["e2e"])

    def test_going_back_makes_a_started_pr_stage_start_again(self):
        save_task.save(self.folder, {"stages": {"pr": {"status": "pending", "started_at": "2026-12-24T10:00:00Z"}}})
        self.run_it("--start", "check")
        code, out, task = self.run_it("--done", "pr")
        self.assertEqual((code, task["state"]), (1, "VERIFYING"))
        self.assertIn("never started", out)

    def test_the_pr_is_ready_only_when_its_stage_is_done(self):
        save_task.save(self.folder, {"stages": {"pr": {"status": "pending", "started_at": "2026-12-24T10:00:00Z"}}})
        _, _, task = self.run_it("--done", "pr")
        self.assertEqual(task["state"], "PR_READY")

    def test_a_checked_stage_cannot_be_done_without_having_started(self):
        for name in ("worktree", "build", "check", "e2e", "pr"):
            code, out, task = self.run_it("--done", name)
            self.assertEqual((code, task["state"], task.get("stages")), (1, "NEW", None), name)
            self.assertIn("never started", out)

    def test_a_damaged_task_file_is_left_alone(self):
        path = os.path.join(self.folder, "task.json")
        with open(path, "w") as f:
            f.write("{")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(stage.main(["stage.py", self.folder, "--start", "build"]), 1)
        with open(path) as f:
            self.assertEqual(f.read(), "{")


if __name__ == "__main__":
    unittest.main()
