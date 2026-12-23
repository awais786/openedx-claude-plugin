"""Tests for check_task.py. Run: python3 -m unittest skills/ticket/test_check_task.py"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_task  # noqa: E402

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "check_task.py")


def task(**over):
    t = {
        "ticket": "https://github.com/org/repo/issues/10",
        "risk": "low",
        "state": "READY_TO_BUILD",
        "plan_version": 1,
        "requirements": ["REQ-01", "REQ-02"],
        "approvals": [],
        "waivers": [],
    }
    t.update(over)
    return t


def high(**over):
    approval = {"plan_version": 1, "reporter_answer": "https://github.com/org/repo/issues/10#issuecomment-1",
                "session_approval": "approved"}
    return task(risk="high", approvals=[approval], **over)


def verification(*reqs, checks=None):
    reqs = reqs or ({"id": "REQ-01", "result": "PASS", "evidence": "test_a passed"},
                    {"id": "REQ-02", "result": "PASS", "evidence": "test_b passed"})
    return {"requirements": list(reqs), "checks": checks or [{"id": "unit_tests", "result": "PASS", "evidence": "931 passed"}]}


def mentions(problems, text):
    return any(text in p for p in problems)


class Build(unittest.TestCase):
    def test_low_risk_without_approval_may_build(self):
        self.assertEqual(check_task.problems(task(), None, "build"), [])

    def test_medium_risk_without_approval_may_build(self):
        self.assertEqual(check_task.problems(task(risk="medium"), None, "build"), [])

    def test_high_risk_with_both_approvals_may_build(self):
        self.assertEqual(check_task.problems(high(), None, "build"), [])

    def test_high_risk_without_session_approval_is_refused(self):
        t = high()
        t["approvals"][0]["session_approval"] = "pending"
        self.assertTrue(mentions(check_task.problems(t, None, "build"), "not approved in the session"))

    def test_high_risk_without_reporter_answer_is_refused(self):
        t = high()
        t["approvals"][0]["reporter_answer"] = ""
        self.assertTrue(mentions(check_task.problems(t, None, "build"), "reporter"))

    def test_approval_of_an_older_plan_version_is_refused(self):
        p = check_task.problems(high(plan_version=2), None, "build")
        self.assertTrue(mentions(p, "plan version 2"))

    def test_critical_risk_is_always_refused(self):
        p = check_task.problems(task(risk="critical"), None, "build")
        self.assertTrue(mentions(p, "critical"))

    def test_unknown_risk_and_state_are_refused(self):
        p = check_task.problems(task(risk="huge", state="DONE"), None, "build")
        self.assertTrue(mentions(p, "risk"))
        self.assertTrue(mentions(p, "state"))

    def test_skipped_stage_needs_a_reason(self):
        p = check_task.problems(task(stages={"e2e": {"status": "skipped"}}), None, "build")
        self.assertTrue(mentions(p, "e2e"))

    def test_index_status_must_be_known(self):
        p = check_task.problems(task(index={"status": "broken"}), None, "build")
        self.assertTrue(mentions(p, "index"))
        self.assertEqual(check_task.problems(task(index={"status": "ready", "files": 527}), None, "build"), [])

    def test_head_that_moved_is_reported(self):
        t = task(worktree={"path": "/w", "head": "aaa111"})
        self.assertTrue(mentions(check_task.problems(t, None, "build", head="bbb222"), "HEAD"))
        self.assertEqual(check_task.problems(t, None, "build", head="aaa111"), [])


class PullRequest(unittest.TestCase):
    def test_all_passing_may_open_a_pr(self):
        self.assertEqual(check_task.problems(task(), verification(), "pr"), [])

    def test_missing_verification_is_refused(self):
        self.assertTrue(mentions(check_task.problems(task(), None, "pr"), "verification.json"))

    def test_failed_requirement_is_refused(self):
        v = verification({"id": "REQ-01", "result": "FAIL", "evidence": "1 failed"},
                         {"id": "REQ-02", "result": "PASS", "evidence": "ok"})
        self.assertTrue(mentions(check_task.problems(task(), v, "pr"), "REQ-01"))

    def test_not_run_without_waiver_is_refused_and_with_waiver_allowed(self):
        v = verification(checks=[{"id": "e2e", "result": "NOT_RUN"}])
        self.assertTrue(mentions(check_task.problems(task(), v, "pr"), "e2e"))
        waived = task(waivers=[{"check": "e2e", "reason": "developer: no Studio change"}])
        self.assertEqual(check_task.problems(waived, v, "pr"), [])

    def test_requirement_without_a_result_is_refused(self):
        v = verification({"id": "REQ-01", "result": "PASS", "evidence": "ok"})
        self.assertTrue(mentions(check_task.problems(task(), v, "pr"), "REQ-02"))

    def test_blocked_and_not_applicable_need_a_reason(self):
        v = verification(checks=[{"id": "e2e", "result": "BLOCKED"}, {"id": "migrations", "result": "NOT_APPLICABLE"}])
        p = check_task.problems(task(), v, "pr")
        self.assertTrue(mentions(p, "e2e"))
        self.assertTrue(mentions(p, "migrations"))

    def test_blocked_with_a_reason_is_allowed(self):
        v = verification(checks=[{"id": "e2e", "result": "BLOCKED", "reason": "servers did not start"}])
        self.assertEqual(check_task.problems(task(), v, "pr"), [])

    def test_pass_needs_evidence(self):
        v = verification({"id": "REQ-01", "result": "PASS"}, {"id": "REQ-02", "result": "PASS", "evidence": "ok"})
        self.assertTrue(mentions(check_task.problems(task(), v, "pr"), "REQ-01"))

    def test_pr_also_needs_the_build_approval(self):
        t = high()
        t["approvals"] = []
        self.assertTrue(mentions(check_task.problems(t, verification(), "pr"), "approval"))


class CommandLine(unittest.TestCase):
    def run_cli(self, folder, stage):
        r = subprocess.run([sys.executable, "-I", SCRIPT, folder, stage], capture_output=True, text=True)
        return r.returncode, r.stdout + r.stderr

    def test_broken_task_file_gives_a_clear_message(self):
        with tempfile.TemporaryDirectory() as d:
            open(os.path.join(d, "task.json"), "w").write("{not json")
            code, out = self.run_cli(d, "build")
        self.assertEqual(code, 1)
        self.assertIn("task.json: not valid JSON", out)
        self.assertNotIn("Traceback", out)

    def test_missing_task_file_gives_a_clear_message(self):
        with tempfile.TemporaryDirectory() as d:
            code, out = self.run_cli(d, "build")
        self.assertEqual(code, 1)
        self.assertIn("task.json: missing", out)

    def test_ok_exits_zero_and_problems_exit_one(self):
        with tempfile.TemporaryDirectory() as d:
            json.dump(task(), open(os.path.join(d, "task.json"), "w"))
            self.assertEqual(self.run_cli(d, "build")[0], 0)
            code, out = self.run_cli(d, "pr")
        self.assertEqual(code, 1)
        self.assertIn("verification.json", out)

    def test_unknown_stage_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            json.dump(task(), open(os.path.join(d, "task.json"), "w"))
            code, out = self.run_cli(d, "deploy")
        self.assertEqual(code, 1)
        self.assertIn("stage", out)


if __name__ == "__main__":
    unittest.main()
