"""Tests for check_task.py. Run: python3 -m unittest skills/ticket/test_check_task.py"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_task  # noqa: E402
import real_results  # noqa: E402

PLAN = "Plan version: 1\n\nREQ-01 the field takes several courses\nREQ-02 saving stores all\n"
NONE = "\n## Memory consulted\n\nNone. No note names this part.\n"
HEAD = "| Note | Verification | Evidence | Effect |\n|---|---|---|---|\n"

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
        "author_association": "MEMBER",
        "fork": False,
        "stages": {"build": {"status": "done"}, "check": {"status": "done"}, "e2e": {"status": "done"}},
        "worktree": {"path": "/w", "base": "000000", "head": "aaa111"},
    }
    t.update(over)
    return t


def high(**over):
    approval = {"plan_version": 1, "risk": "high", "plan_sha256": check_task.sha256(PLAN),
                "reporter_answer": "https://github.com/org/repo/issues/10#issuecomment-1", "session_approval": "approved"}
    return task(risk="high", approvals=[approval], **over)


def verification(*reqs, checks=None):
    reqs = reqs or ({"id": "REQ-01", "result": "PASS", "evidence": "test_a passed"},
                    {"id": "REQ-02", "result": "PASS", "evidence": "test_b passed"})
    checks = checks or [{"id": "unit_tests", "result": "PASS", "evidence": "931 passed"},
                        {"id": "lint", "result": "PASS", "evidence": "pre-commit passed"},
                        {"id": "review", "result": "PASS", "evidence": "code-review: no blockers", "head": "aaa111"},
                        {"id": "e2e", "result": "PASS", "evidence": "e2e.md: 7 of 7"}]
    return {"plan_version": 1, "head": "aaa111", "requirements": list(reqs), "checks": checks}


def mentions(problems, text):
    return any(text in p for p in problems)


def contribution(**over):
    approval = {"plan_version": 1, "risk": "low", "plan_sha256": check_task.sha256(PLAN), "session_approval": "approved"}
    given = {"fork": True, "approvals": [approval], "publish_approval": {"head": "aaa111", "target": "org/repo", "fork": "me/repo"}}
    return task(**{**given, **over})


class Fork(unittest.TestCase):
    """Someone else's project: the plan and the exact commit are approved by the developer."""

    def test_approved_plan_and_commit_may_be_published(self):
        self.assertEqual(check_task.problems(contribution(), None, "build", plan=PLAN), [])
        self.assertEqual(check_task.problems(contribution(), verification(), "pr", plan=PLAN), [])

    def test_the_plan_needs_approval_whoever_wrote_the_issue(self):
        t = contribution(approvals=[], author_association="OWNER")
        self.assertTrue(mentions(check_task.problems(t, None, "build"), "no approval for plan version 1"))

    def test_building_needs_no_approval_to_publish(self):
        self.assertEqual(check_task.problems(contribution(publish_approval={}), None, "build"), [])

    def test_no_push_without_approval_to_publish(self):
        for given in ({}, {"head": "aaa111"}, {"target": "org/repo"}, {"head": "aaa111", "target": "org/repo"}):
            found = check_task.problems(contribution(publish_approval=given), verification(), "pr")
            self.assertTrue(mentions(found, "publishing is not approved"), given)

    def test_a_later_commit_needs_a_new_approval(self):
        repo = {"head": "bbb222", "new_commits": ["bbb222"], "dirty": False}
        self.assertTrue(mentions(check_task.problems(contribution(), verification(), "pr", repo=repo), "ask again"))

    def test_a_ticket_of_the_team_needs_no_approval_to_publish(self):
        self.assertEqual(check_task.problems(task(), verification(), "pr"), [])

    def test_a_fork_needs_an_end_to_end_result_too(self):
        checks = [c for c in verification()["checks"] if c["id"] != "e2e"]
        stages = {"build": {"status": "done"}, "check": {"status": "done"}, "e2e": {"status": "skipped", "reason": "no stage"}}
        found = check_task.problems(contribution(stages=stages), verification(checks=checks), "pr", plan=PLAN)
        self.assertTrue(mentions(found, "check e2e has no result"))

    def test_high_risk_in_a_fork_needs_the_reporter_and_the_developer(self):
        approval = {**contribution()["approvals"][0], "risk": "high"}
        t = contribution(risk="high", approvals=[approval])
        self.assertTrue(mentions(check_task.problems(t, None, "build", plan=PLAN), "reporter"))
        self.assertTrue(mentions(check_task.problems({**t, "approvals": []}, None, "build", plan=PLAN), "no approval"))
        answered = {**approval, "reporter_answer": "https://github.com/org/repo/issues/10#issuecomment-1"}
        self.assertEqual(check_task.problems({**t, "approvals": [answered]}, None, "build", plan=PLAN), [])

    def test_fork_must_be_true_or_false(self):
        self.assertTrue(mentions(check_task.problems(task(fork="yes"), None, "build"), "fork must be"))

    def test_a_ticket_that_does_not_say_whose_repository_it_is_stops(self):
        t = task()
        del t["fork"]
        for stage, results in (("build", None), ("pr", verification())):
            self.assertTrue(mentions(check_task.problems(t, results, stage), "fork is missing"), stage)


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

    def test_a_task_started_before_0_8_0_may_still_hold_an_index_report(self):
        self.assertEqual(check_task.problems(task(index={"status": "ready", "files": 527}), None, "build"), [])

    def test_outside_commits_are_reported_and_own_commits_are_not(self):
        t = task(worktree={"path": "/w", "head": "aaa111", "commits": ["bbb222"]})
        own = {"head": "bbb222", "new_commits": ["bbb222"], "dirty": False}
        self.assertEqual(check_task.problems(t, None, "build", repo=own), [])
        outside = {"head": "ccc333", "new_commits": ["bbb222", "ccc333"], "dirty": False}
        p = check_task.problems(t, None, "build", repo=outside)
        self.assertTrue(mentions(p, "ccc333"))
        self.assertFalse(mentions(p, "bbb222"))

    def test_head_that_is_not_after_the_saved_commit_is_reported(self):
        t = task(worktree={"path": "/w", "head": "aaa111"})
        p = check_task.problems(t, None, "build", repo={"head": "zzz999", "new_commits": None, "dirty": False})
        self.assertTrue(mentions(p, "not after"))

    def test_outside_commits_under_the_saved_head_are_reported(self):
        t = task(worktree={"path": "/w", "base": "000000", "head": "bbb222", "commits": ["bbb222"]})
        repo = {"head": "bbb222", "new_commits": [], "all_commits": ["ccc333", "bbb222"], "dirty": False}
        p = check_task.problems(t, None, "build", repo=repo)
        self.assertTrue(mentions(p, "ccc333"))
        self.assertFalse(mentions(p, "bbb222"))

    def test_a_waiting_or_stopped_ticket_does_not_go_on(self):
        for state in ("AWAITING_APPROVAL", "BLOCKED", "FAILED", "CANCELLED"):
            for stage in ("build", "pr"):
                self.assertTrue(mentions(check_task.problems(task(state=state), verification(), stage), state))

    def test_a_ticket_without_requirements_is_refused(self):
        self.assertTrue(mentions(check_task.problems(task(requirements=[]), None, "build"), "no requirements"))

    def test_a_ticket_from_outside_the_project_needs_the_developers_approval(self):
        for who in ("NONE", "CONTRIBUTOR", "FIRST_TIME_CONTRIBUTOR"):
            t = task(author_association=who)
            self.assertTrue(mentions(check_task.problems(t, None, "build", plan=PLAN), "outside the project"), who)
            t["approvals"] = [{"plan_version": 1, "risk": "low", "plan_sha256": check_task.sha256(PLAN),
                               "session_approval": "approved"}]
            self.assertEqual(check_task.problems(t, None, "build", plan=PLAN), [], who)
        t = task()
        del t["author_association"]
        self.assertTrue(mentions(check_task.problems(t, None, "build"), "author_association"))

    def test_unreadable_worktree_is_reported(self):
        t = task(worktree={"path": "/gone", "head": "aaa111"})
        p = check_task.problems(t, None, "build", repo={"error": "not a git repository"})
        self.assertTrue(mentions(p, "/gone"))

    def test_wrong_types_give_messages_not_exceptions(self):
        for over in ({"worktree": "x"}, {"stages": ["a"]}, {"approvals": ["a"]}, {"waivers": ["a"]},
                     {"requirements": "REQ-01"}, {"worktree": {"head": 123}}, {"risk": ["low"]},
                     {"state": ["NEW"]}, {"waivers": [{"check": ["e2e"]}]}):
            p = check_task.problems(task(**over), verification(), "pr")
            self.assertTrue(p, over)
        v = verification()
        v["requirements"] = {"REQ-01": "PASS"}
        self.assertTrue(mentions(check_task.problems(task(), v, "pr"), "requirements"))
        v = verification({"id": "REQ-01", "result": ["PASS"], "evidence": "x"})
        self.assertTrue(mentions(check_task.problems(task(), v, "pr"), "not one of"))
        v = verification({"id": ["REQ-01"], "result": "PASS", "evidence": "x"})
        self.assertTrue(check_task.problems(task(), v, "pr"))

    def test_plan_header_and_ids_must_match_task(self):
        self.assertEqual(check_task.problems(task(), None, "build", plan=PLAN), [])
        p = check_task.problems(task(plan_version=2), None, "build", plan=PLAN)
        self.assertTrue(mentions(p, "plan.md"))
        p = check_task.problems(task(), None, "build", plan=PLAN + "REQ-03 a new one\n")
        self.assertTrue(mentions(p, "REQ-03"))

    def test_plan_changed_after_approval_is_refused(self):
        self.assertEqual(check_task.problems(high(), None, "build", plan=PLAN), [])
        p = check_task.problems(high(), None, "build", plan=PLAN + "Use a fork instead.\n")
        self.assertTrue(mentions(p, "changed since"))

    def test_approval_given_at_a_lower_risk_does_not_count_for_high(self):
        t = high()
        t["approvals"][0]["risk"] = "medium"
        self.assertTrue(mentions(check_task.problems(t, None, "build"), "risk"))


class PullRequest(unittest.TestCase):
    def test_a_lower_risk_needs_the_developers_approval(self):
        for highest in ("high", "critical"):
            for now in ("low", "medium"):
                lowered = task(risk=now, highest_risk=highest)
                for stage in ("build", "pr"):
                    p = check_task.problems(lowered, verification(), stage, plan=PLAN + NONE)
                    self.assertTrue(mentions(p, f"risk lowered from {highest}: no approval"), (highest, now, stage))
                approval = {"plan_version": 1, "risk": now, "plan_sha256": check_task.sha256(PLAN + NONE), "session_approval": "approved"}
                self.assertEqual(check_task.problems({**lowered, "approvals": [approval]}, verification(), "pr", plan=PLAN + NONE), [])
        self.assertEqual(check_task.problems(task(risk="low", highest_risk="medium"), verification(), "pr"), [])

    def test_commands_are_text(self):
        for wrong in (["pytest"], {"lint": "pytest"}, {"lint": {"run": 1}}, {"lint": {"run": ["make lint", 1]}}):
            self.assertTrue(mentions(check_task.problems(task(commands=wrong), verification(), "pr"), "commands must be"), wrong)

    def test_all_passing_may_open_a_pr(self):
        self.assertEqual(check_task.problems(task(), verification(), "pr"), [])

    def test_missing_verification_is_refused(self):
        self.assertTrue(mentions(check_task.problems(task(), None, "pr"), "verification.json"))

    def test_failed_requirement_is_refused(self):
        v = verification({"id": "REQ-01", "result": "FAIL", "evidence": "1 failed"},
                         {"id": "REQ-02", "result": "PASS", "evidence": "ok"})
        self.assertTrue(mentions(check_task.problems(task(), v, "pr"), "REQ-01"))

    def test_not_run_without_waiver_is_refused_and_with_waiver_allowed(self):
        v = verification()
        v["checks"][3] = {"id": "e2e", "result": "NOT_RUN"}
        self.assertTrue(mentions(check_task.problems(task(), v, "pr"), "e2e"))
        waived = task(waivers=[{"check": "e2e", "plan_version": 1, "reason": "developer: no Studio change"}])
        self.assertEqual(check_task.problems(waived, v, "pr"), [])

    def test_requirement_without_a_result_is_refused(self):
        v = verification({"id": "REQ-01", "result": "PASS", "evidence": "ok"})
        self.assertTrue(mentions(check_task.problems(task(), v, "pr"), "REQ-02"))

    def test_blocked_and_not_applicable_need_a_reason(self):
        v = verification()
        v["checks"][3] = {"id": "e2e", "result": "BLOCKED"}
        v["checks"].append({"id": "migrations", "result": "NOT_APPLICABLE"})
        p = check_task.problems(task(), v, "pr")
        self.assertTrue(mentions(p, "e2e"))
        self.assertTrue(mentions(p, "migrations"))

    def test_blocked_needs_a_waiver_even_with_a_reason(self):
        v = verification()
        v["checks"].append({"id": "studio_tests", "result": "BLOCKED", "reason": "MongoDB is down"})
        self.assertTrue(mentions(check_task.problems(task(), v, "pr"), "studio_tests"))
        waived = task(waivers=[{"check": "studio_tests", "plan_version": 1, "reason": "developer: CI runs them"}])
        self.assertEqual(check_task.problems(waived, v, "pr"), [])

    def test_an_optional_check_that_does_not_apply_needs_only_a_reason(self):
        v = verification()
        v["checks"].append({"id": "migrations", "result": "NOT_APPLICABLE", "reason": "no model changed"})
        self.assertEqual(check_task.problems(task(), v, "pr"), [])

    def test_required_results_that_did_not_pass_need_a_waiver(self):
        for result in ("BLOCKED", "NOT_APPLICABLE", "NOT_RUN"):
            for place, i, name in (("requirements", 0, "REQ-01"), ("checks", 0, "unit_tests"), ("checks", 1, "lint"),
                                   ("checks", 2, "review")):
                v = verification()
                v[place][i] = {"id": name, "result": result, "reason": "why"}
                self.assertTrue(mentions(check_task.problems(task(), v, "pr"), name), (name, result))
                waived = task(waivers=[{"check": name, "plan_version": 1, "reason": "developer: CI runs it"}])
                self.assertEqual(check_task.problems(waived, v, "pr"), [], (name, result))

    def test_a_failure_cannot_be_waived(self):
        v = verification()
        v["checks"][0] = {"id": "unit_tests", "result": "FAIL", "evidence": "1 failed"}
        waived = task(waivers=[{"check": "unit_tests", "plan_version": 1, "reason": "developer: flaky"}])
        self.assertTrue(mentions(check_task.problems(waived, v, "pr"), "FAILED"))

    def test_tests_that_failed_before_are_named_with_the_commit_they_failed_on(self):
        for extra, ok in (({"failed_before": ["test_x"], "baseline": "000000"}, True), ({"failed_before": ["test_x"]}, False),
                          ({"failed_before": ["test_x"], "baseline": "aaa111"}, False),
                          ({"failed_before": [], "baseline": "000000"}, False), ({"failed_before": "all", "baseline": "000000"}, False)):
            v = verification()
            v["checks"][0].update(extra)
            self.assertEqual(not mentions(check_task.problems(task(), v, "pr"), "failed_before"), ok, extra)

    def test_unfinished_stages_stop_the_pr(self):
        for name in ("build", "check", "e2e"):
            t = task()
            t["stages"][name] = {"status": "pending"}
            self.assertTrue(mentions(check_task.problems(t, verification(), "pr"), f"stage {name}"), name)
            del t["stages"][name]
            self.assertTrue(mentions(check_task.problems(t, verification(), "pr"), f"stage {name}"), name)
            self.assertEqual(check_task.problems(t, None, "build"), [])

    def test_a_review_of_an_older_commit_is_refused(self):
        v = verification()
        for head in ("999999", None):
            v["checks"][2]["head"] = head
            self.assertTrue(mentions(check_task.problems(task(), v, "pr"), "review the changes made since"), head)

    def test_a_pr_needs_the_commit_the_run_started_from(self):
        t = task(worktree={"path": "/w", "head": "aaa111"})
        self.assertTrue(mentions(check_task.problems(t, verification(), "pr"), "worktree.base"))

    def test_e2e_must_pass_unless_the_developer_waives_it(self):
        waived = task(waivers=[{"check": "e2e", "plan_version": 1, "reason": "developer: README only"}])
        for result in ("BLOCKED", "NOT_APPLICABLE"):
            v = verification()
            v["checks"][3] = {"id": "e2e", "result": result, "reason": "frontend only"}
            self.assertTrue(mentions(check_task.problems(task(), v, "pr"), "e2e"), result)
            self.assertEqual(check_task.problems(waived, v, "pr"), [], result)

    def test_a_waiver_for_another_plan_version_does_not_count(self):
        v = verification()
        v["checks"][3] = {"id": "e2e", "result": "NOT_RUN"}
        for waiver in ({"plan_version": 0}, {}):
            t = task(waivers=[{"check": "e2e", "reason": "developer: README only", **waiver}])
            self.assertTrue(mentions(check_task.problems(t, v, "pr"), "e2e"), waiver)

    def test_results_must_be_for_the_current_commit(self):
        t = task(worktree={"path": "/w", "base": "000000", "head": "bbb222", "commits": ["aaa111", "bbb222"]})
        repo = {"head": "bbb222", "new_commits": [], "dirty": False}
        for tested, ok in (("bbb222", True), ("aaa111", False), (None, False)):
            v = dict(verification(), head=tested)
            self.assertEqual(not mentions(check_task.problems(t, v, "pr", repo=repo), "run the checks and e2e again"), ok, tested)
        newer = {"head": "ccc333", "new_commits": ["ccc333"], "dirty": False}
        v = dict(verification(), head="bbb222")
        self.assertTrue(mentions(check_task.problems(t, v, "pr", repo=newer), "run the checks and e2e again"))

    def test_a_pr_needs_a_known_commit(self):
        for worktree in ({}, {"path": "/w"}, {"path": "/w", "head": ""}):
            p = check_task.problems(task(worktree=worktree), verification(), "pr")
            self.assertTrue(mentions(p, "worktree.head"), worktree)
        self.assertEqual(check_task.problems(task(worktree={}), None, "build"), [])

    def test_unknown_requirement_id_is_refused(self):
        v = verification()
        v["requirements"].append({"id": "REQ-99", "result": "PASS", "evidence": "ok"})
        self.assertTrue(mentions(check_task.problems(task(), v, "pr"), "REQ-99"))

    def test_verification_of_an_older_plan_is_refused(self):
        v = verification()
        v["plan_version"] = 0
        self.assertTrue(mentions(check_task.problems(task(), v, "pr"), "plan version"))

    def test_required_checks_must_be_present(self):
        v = verification(checks=[{"id": "unit_tests", "result": "PASS", "evidence": "ok"}])
        p = check_task.problems(task(), v, "pr")
        for check in ("lint", "review", "e2e"):
            self.assertTrue(mentions(p, check), check)

    def test_uncommitted_changes_stop_the_pr(self):
        t = task(worktree={"path": "/w", "head": "aaa111"})
        p = check_task.problems(t, verification(), "pr", repo={"head": "aaa111", "new_commits": [], "dirty": True})
        self.assertTrue(mentions(p, "uncommitted"))

    def test_a_placeholder_is_no_evidence_and_no_reason(self):
        for text in ("x", "ok", ".", "passed", "- - - - -", ["931 passed"], True):
            v = verification()
            v["checks"][0]["evidence"] = text
            self.assertTrue(mentions(check_task.problems(task(), v, "pr"), "unit_tests is PASS without evidence"), text)
        v = verification()
        v["checks"][3] = {"id": "e2e", "result": "NOT_RUN"}
        for reason in (".", "fine", "not needed", None, 1):
            p = check_task.problems(task(waivers=[{"check": "e2e", "plan_version": 1, "reason": reason}]), v, "pr")
            self.assertTrue(mentions(p, "the waiver for e2e has no reason") and mentions(p, "check e2e is NOT_RUN"), reason)

    def test_a_skipped_stage_does_not_stand_for_its_results(self):
        skipped = {"status": "skipped", "reason": "nothing to do here"}
        for name in ("build", "check"):
            t = task()
            t["stages"][name] = skipped
            self.assertTrue(mentions(check_task.problems(t, verification(), "pr"), f"stage {name} was skipped"), name)
        t = task(waivers=[{"check": "e2e", "plan_version": 1, "reason": "developer: no Studio change"}])
        t["stages"]["e2e"] = skipped
        self.assertTrue(mentions(check_task.problems(t, verification(), "pr"), "e2e is PASS, and its stage was skipped"))
        v = verification()
        v["checks"][3] = {"id": "e2e", "result": "NOT_RUN"}
        self.assertEqual(check_task.problems(t, v, "pr"), [])

    def test_pass_needs_evidence(self):
        v = verification({"id": "REQ-01", "result": "PASS"}, {"id": "REQ-02", "result": "PASS", "evidence": "ok"})
        self.assertTrue(mentions(check_task.problems(task(), v, "pr"), "REQ-01"))

    def test_pr_also_needs_the_build_approval(self):
        t = high()
        t["approvals"] = []
        self.assertTrue(mentions(check_task.problems(t, verification(), "pr"), "approval"))


class CommandLine(unittest.TestCase):
    def repo_task(self, folder):
        """A task whose worktree is a real repository, and results for its commit."""
        path = os.path.join(folder, "repo")
        git = ["git", "-C", path, "-c", "user.name=t", "-c", "user.email=t@example.com"]
        subprocess.run(["git", "init", "-q", path], check=True)
        subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "x"], check=True)
        base = subprocess.run([*git, "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
        head = real_results.commit_a_document(path)
        results = dict(verification(), head=head)
        results["checks"][2]["head"] = head
        return task(commands=real_results.COMMANDS, worktree={"path": path, "base": base, "head": head, "commits": [head]}), results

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

    def test_missing_plan_is_reported(self):
        with tempfile.TemporaryDirectory() as d:
            json.dump(task(), open(os.path.join(d, "task.json"), "w"))
            code, out = self.run_cli(d, "build")
        self.assertEqual(code, 1)
        self.assertIn("plan.md: missing", out)

    def test_missing_worktree_folder_is_reported(self):
        with tempfile.TemporaryDirectory() as d:
            json.dump(task(worktree={"path": os.path.join(d, "gone"), "head": "aaa111"}), open(os.path.join(d, "task.json"), "w"))
            open(os.path.join(d, "plan.md"), "w").write(PLAN)
            code, out = self.run_cli(d, "build")
        self.assertEqual(code, 1)
        self.assertIn("gone", out)

    def test_ok_exits_zero_and_problems_exit_one(self):
        with tempfile.TemporaryDirectory() as d:
            saved, results = self.repo_task(d)
            json.dump(saved, open(os.path.join(d, "task.json"), "w"))
            open(os.path.join(d, "plan.md"), "w").write(PLAN)
            self.assertEqual(self.run_cli(d, "build")[0], 0)
            code, out = self.run_cli(d, "pr")
            json.dump(results, open(os.path.join(d, "verification.json"), "w"))
            without_runs = self.run_cli(d, "pr")
            json.dump(real_results.for_documents(d), open(os.path.join(d, "verification.json"), "w"))
            self.assertEqual(self.run_cli(d, "pr"), (0, "ok: pr may go on\n"))
        self.assertEqual(without_runs[0], 1)
        self.assertIn("names no run", without_runs[1])
        self.assertEqual(code, 1)
        self.assertIn("verification.json", out)

    def test_a_commit_the_run_did_not_make_is_found_under_its_own(self):
        with tempfile.TemporaryDirectory() as d:
            saved, _ = self.repo_task(d)
            path = saved["worktree"]["path"]
            git = ["git", "-C", path, "-c", "user.name=t", "-c", "user.email=t@example.com"]
            heads = []
            for message in ("someone else", "the run"):
                subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", message], check=True)
                heads.append(subprocess.run([*git, "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip())
            saved["worktree"].update(head=heads[1], commits=[heads[1]])
            json.dump(saved, open(os.path.join(d, "task.json"), "w"))
            open(os.path.join(d, "plan.md"), "w").write(PLAN)
            code, out = self.run_cli(d, "build")
        self.assertEqual(code, 1)
        self.assertIn(heads[0][:12], out)
        self.assertNotIn(heads[1][:12], out)

    def test_plan_that_is_not_text_gives_a_clear_message(self):
        with tempfile.TemporaryDirectory() as d:
            json.dump(task(worktree={}), open(os.path.join(d, "task.json"), "w"))
            open(os.path.join(d, "plan.md"), "wb").write(b"\xff\xfe")
            code, out = self.run_cli(d, "build")
        self.assertEqual(code, 1)
        self.assertIn("plan.md: not UTF-8", out)
        self.assertNotIn("Traceback", out)

    def test_unknown_stage_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            json.dump(task(), open(os.path.join(d, "task.json"), "w"))
            code, out = self.run_cli(d, "deploy")
        self.assertEqual(code, 1)
        self.assertIn("stage", out)


class PlantedRepository(unittest.TestCase):
    def test_the_check_does_not_run_what_a_repository_in_the_worktree_names(self):
        with tempfile.TemporaryDirectory() as d:
            def git(path, *args):
                return subprocess.run(["git", "-C", path, "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
                                      check=True, capture_output=True, text=True).stdout.strip()
            git(d, "init", "-q")
            inside, marker, script = os.path.join(d, "lib"), os.path.join(d, ".git", "ran"), os.path.join(d, ".git", "run.sh")
            os.makedirs(inside)
            git(inside, "init", "-q")
            git(inside, "commit", "-q", "--allow-empty", "-m", "x")
            git(d, "add", "lib")
            git(d, "commit", "-qm", "x")
            with open(script, "w") as f:
                f.write(f"#!/bin/sh\ntouch '{marker}'\n")
            os.chmod(script, 0o755)
            git(inside, "config", "core.fsmonitor", script)
            head = git(d, "rev-parse", "HEAD")
            check_task._repo({"worktree": {"path": d, "base": head, "head": head}})
            self.assertFalse(os.path.exists(marker))
            git(d, "status")
            self.assertTrue(os.path.exists(marker), "Git no longer runs it, so this test proves nothing")


class DocsOnly(unittest.TestCase):
    """unit_tests and e2e need no waiver when the commits change nothing but documents."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = temp.name
        self.git("init", "-q")
        self.base = self.commit({"app.py": "x = 1\n" * 20, "README.md": "a\n"})

    def git(self, *args):
        return subprocess.run(["git", "-C", self.repo, "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
                              capture_output=True, text=True, check=True).stdout.strip()

    def commit(self, files):
        for name, text in files.items():
            with open(os.path.join(self.repo, name), "w") as f:
                f.write(text)
        self.git("add", "-A")
        self.git("commit", "-qm", "c")
        return self.git("rev-parse", "HEAD")

    def docs_only(self):
        head = self.git("rev-parse", "HEAD")
        return check_task._repo({"worktree": {"path": self.repo, "base": self.base, "head": head}})["docs_only"]

    def test_only_documents(self):
        self.commit({"README.md": "b\n", "guide.rst": "g\n"})
        self.assertTrue(self.docs_only())

    def test_code_requirements_and_renamed_code_are_not_documents(self):
        for files in ({"README.md": "c\n", "app.py": "x = 2\n"}, {"requirements.txt": "django\n"}):
            self.git("reset", "-q", "--hard", self.base)
            self.commit(files)
            self.assertFalse(self.docs_only(), files)
        self.git("reset", "-q", "--hard", self.base)
        self.git("mv", "app.py", "app.md")
        self.git("commit", "-qm", "c")
        self.assertFalse(self.docs_only())

    def test_no_change_is_not_a_document_change(self):
        self.assertFalse(self.docs_only())

    def test_what_needs_no_waiver(self):
        def left(cid, result, docs_only):
            entry = {"id": cid, "result": result, "reason": "only a README"}
            return check_task._result_problems("check", entry, set(), docs_only)
        for cid in ("unit_tests", "e2e"):
            self.assertEqual(left(cid, "NOT_APPLICABLE", True), [])
            self.assertTrue(left(cid, "NOT_APPLICABLE", False))
            self.assertTrue(left(cid, "NOT_RUN", True))
            self.assertTrue(left(cid, "FAIL", True))
        self.assertTrue(left("review", "NOT_APPLICABLE", True))
        self.assertTrue(check_task._result_problems("requirement", {"id": "REQ-01", "result": "NOT_APPLICABLE", "reason": "x"},
                                                    set(), True))

    def files(self):
        head = self.git("rev-parse", "HEAD")
        return check_task._repo({"worktree": {"path": self.repo, "base": self.base, "head": head}})["files"]

    def test_the_files_of_the_change_are_its_own(self):
        """Not those that merging the base branch brought in, and not those that were added and taken out again."""
        main = self.git("symbolic-ref", "--short", "HEAD")
        self.git("checkout", "-q", "-b", "ticket")
        self.commit({"app.py": "x = 2\n", "0002_gone.py": ""})
        self.git("rm", "-q", "0002_gone.py")
        self.git("commit", "-qm", "c")
        self.git("checkout", "-q", main)
        self.commit({"0003_theirs.py": ""})
        self.git("checkout", "-q", "ticket")
        self.git("merge", "-q", "--no-edit", main)
        self.assertEqual(self.files(), ["app.py"])


class ChangedFiles(unittest.TestCase):
    """What the change touches decides what is asked of it, not what the ticket was called."""

    def ask(self, files, extra=(), **over):
        v = verification()
        v["checks"] += extra
        repo = {"head": "aaa111", "new_commits": [], "dirty": False, "files": files}
        return check_task.problems(over.pop("task", None) or task(**over), v, "pr", repo=repo)

    def test_models_and_migrations_need_the_migrations_check(self):
        done = {"id": "migrations", "result": "PASS", "evidence": "No changes detected"}
        for name in ("app/models.py", "app/models/course.py"):
            self.assertTrue(mentions(self.ask([name]), "check migrations has no result"), name)
            self.assertEqual(self.ask([name], [done]), [], name)
            self.assertEqual(self.ask([name], [{"id": "migrations", "result": "NOT_APPLICABLE", "reason": "only a comment changed"}]), [])
            self.assertTrue(mentions(self.ask([name], [{"id": "migrations", "result": "NOT_RUN"}]), "migrations is NOT_RUN"), name)
        self.assertTrue(mentions(self.ask(["app/migrations/0002_x.py"], task=high()), "check migrations has no result"))
        p = self.ask(["app/migrations/0007_add_ab_test.py"])
        self.assertTrue(mentions(p, "check migrations has no result") and mentions(p, "is high risk"))

    def test_a_migration_is_high_risk(self):
        done = [{"id": "migrations", "result": "PASS", "evidence": "No changes detected"}]
        for risk in ("low", "medium"):
            self.assertTrue(mentions(self.ask(["app/migrations/0002_x.py"], done, risk=risk), "is high risk, and the ticket says " + risk))
        self.assertEqual(self.ask(["app/migrations/0002_x.py"], done, task=high()), [])

    def test_other_files_ask_for_nothing(self):
        for name in ("app/views.py", "app/migrations/__init__.py", "app/tests/models.py", "tests/test_app/migrations/0001_initial.py", "src/models.js", "app/data_models.py"):
            self.assertEqual(self.ask([name]), [], name)


KNOWN = "\n## Not checked\n\nNone. Every fact the plan rests on was read in the code.\n"
UNKNOWN = "\n## Not checked\n\n| Id | Fact | Why it is not looked up | The plan rests on it |\n|---|---|---|---|\n"
RESEARCHED = {"plan": {"status": "done", "started_at": "2026-12-26T10:00:00Z"}, "research": {"status": "done"}}


class ResearchFirst(unittest.TestCase):
    """A ticket was built on "what the old site did: not checked", and its fixes on no research at all."""

    def ask(self, section=KNOWN, **over):
        return check_task.problems(task(**{"stages": RESEARCHED, **over}), None, "build", plan=PLAN + NONE + section)

    def test_no_build_before_the_research_is_done(self):
        self.assertEqual(self.ask(), [])
        for research in ({}, {"research": {"status": "pending", "started_at": "2026-12-26T09:00:00Z"}}):
            self.assertTrue(mentions(self.ask(stages={"plan": RESEARCHED["plan"], **research}), "stage research is"), research)

    def test_a_skip_with_a_reason_may_start(self):
        self.assertEqual(self.ask(stages={**RESEARCHED, "research": {"status": "skipped", "reason": "only the README"}}), [])

    def test_the_plan_says_what_was_not_checked(self):
        self.assertTrue(mentions(self.ask(""), "no 'Not checked' section"))
        for body in ("", "None", UNKNOWN[len("\n## Not checked\n\n"):]):
            self.assertTrue(mentions(self.ask("\n## Not checked\n\n" + body), "Not checked"), body)

    def test_a_fact_the_plan_rests_on_stops_the_build(self):
        row = "| U-01 | What the old site did for paid courses | no access to it | yes |\n"
        self.assertTrue(mentions(self.ask(UNKNOWN + row), "U-01"))
        waiver = {"check": "U-01", "plan_version": 1, "reason": "the reporter confirmed it by phone"}
        self.assertEqual(self.ask(UNKNOWN + row, waivers=[waiver]), [])
        self.assertTrue(mentions(self.ask(UNKNOWN + row, waivers=[{**waiver, "plan_version": 0}]), "U-01"))
        self.assertTrue(mentions(self.ask(UNKNOWN + row, waivers=[{**waiver, "reason": "ok"}]), "U-01"))

    def test_a_fact_the_plan_does_not_rest_on_says_why(self):
        self.assertEqual(self.ask(UNKNOWN + "| U-01 | The live version | no access | no: both versions have this field |\n"), [])
        for last in ("no", "maybe", ""):
            self.assertTrue(mentions(self.ask(UNKNOWN + f"| U-01 | The live version | no access | {last} |\n"), "U-01"), last)

    def test_two_facts_cannot_share_an_id(self):
        row = "| U-01 | a fact | no access | no: it is only a label |\n"
        self.assertTrue(mentions(self.ask(UNKNOWN + row + row), "twice"))

    def test_code_changed_after_a_skipped_research_stops_the_pull_request(self):
        t = task()
        t["stages"]["research"] = {"status": "skipped", "reason": "only the README", "head": "000000"}
        repo = {"head": "aaa111", "new_commits": [], "dirty": False, "unresearched": ["app/views.py"]}
        self.assertTrue(mentions(check_task.problems(t, verification(), "pr", repo=repo), "app/views.py"))
        self.assertEqual(check_task.problems(t, verification(), "pr", repo={**repo, "unresearched": []}), [])


class TestMemoryConsulted(unittest.TestCase):
    def ask(self, section, **over):
        return check_task.problems(task(**{"stages": RESEARCHED, **over}), None, "build", plan=PLAN + KNOWN + section)

    def test_none_with_a_reason_is_enough(self):
        for section in (NONE, NONE.replace("\n", "\r\n"), "\n**Memory consulted:** None. No relevant note was found.\n",
                        "\n**Memory consulted**\n\nNone: no notes.\n\n**Tests**\n\n| a | b |\n",
                        "\n### Memory consulted\nNone: the team has no notes.\n\n## Tests\n| a | b |\n"):
            self.assertEqual(self.ask(section), [], section)

    def test_a_row_for_each_note_with_every_outcome(self):
        rows = "".join(f"| note-{n} | {o} | `a.py:1` | what it changed |\n"
                       for n, o in enumerate(("Confirmed", "**Outdated**", "contradicted", "Unverified", "Not applicable")))
        self.assertEqual(self.ask("\n## Memory consulted\n\n" + HEAD + rows + "\n## Tests\n| x |\n"), [])

    def test_a_missing_section_stops_the_build(self):
        for section in ("", "\nMemory consulted was not needed.\n"):
            self.assertTrue(mentions(self.ask(section), "no 'Memory consulted' section"), section)

    def test_an_empty_or_unfinished_section_stops_the_build(self):
        start = "\n## Memory consulted\n\n"
        for body in ("", "None", "None.\n\n## Tests\nmore", "I read the notes.", HEAD, "| a | Confirmed | b | c |\n",
                     HEAD + "| a | Confirmed | | c |\n", HEAD + "| a | Confirmed | c |\n", HEAD + "| a | Fine | b | c |\n"):
            self.assertTrue(mentions(self.ask(start + body), "Memory consulted"), body)

    def test_a_build_that_already_started_goes_on(self):
        for build in ({"status": "pending", "started_at": "2026-12-26T11:00:00Z"}, {"status": "done"}):
            stages = {"plan": {"status": "done", "started_at": "2026-12-26T10:00:00Z"}, "build": build}
            self.assertEqual(self.ask("", stages=stages), [])

    def test_a_new_plan_after_the_build_started_needs_the_section(self):
        stages = {"plan": {"status": "done", "started_at": "2026-12-26T12:00:00Z"},
                  "build": {"status": "pending", "started_at": "2026-12-26T11:00:00Z"}, "research": {"status": "done"}}
        self.assertTrue(mentions(self.ask("", stages=stages), "Memory consulted"))

    def test_it_is_not_asked_for_again_before_the_pull_request(self):
        self.assertEqual(check_task.problems(task(), verification(), "pr", plan=PLAN), [])


if __name__ == "__main__":
    unittest.main()
