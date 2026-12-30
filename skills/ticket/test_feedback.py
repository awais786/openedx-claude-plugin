"""Tests for feedback.py, with GitHub's answers made here. Run: python3 -m unittest skills/ticket/test_feedback.py"""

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
import evidence  # noqa: E402
import feedback  # noqa: E402

HEAD, NEXT = "a" * 40, "b" * 40
CONTAINS = getattr(feedback, "contains", None)


def comment(number, body, who="reviewer", kind="User", **more):
    return {"databaseId": number, "url": f"https://github.com/o/app/pull/7#c{number}", "body": body, "createdAt": f"2026-01-01T00:00:{number % 60:02}Z",
            "isMinimized": False, "authorAssociation": "MEMBER", "author": {"login": who, "__typename": kind}, **more}


def thread(name, *comments, **more):
    return {"id": name, "isResolved": False, "isOutdated": False, "path": "app/views.py", "line": 12, "comments": {"nodes": list(comments)}, **more}


def answer(threads=(), comments=(), reviews=(), head=HEAD, state="OPEN", before=None):
    def part(nodes):
        return {"nodes": list(nodes), "pageInfo": {"hasPreviousPage": bool(before), "startCursor": before}}
    return {"viewer": {"login": "dev"}, "repository": {"pullRequest": {
        "headRefOid": head, "state": state, "reviewThreads": part(threads), "comments": part(comments), "reviews": part(reviews)}}}


class Feedback(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        same = mock.patch.object(feedback, "contains", side_effect=lambda path, commit, head: commit == head)  # these commits are not real
        same.start()
        self.addCleanup(same.stop)
        self.workspace = os.path.realpath(temp.name)
        self.folder = self.ticket("app-1", 7)

    def ticket(self, name, number, **more):
        folder = os.path.join(self.workspace, ".tutor-agent", "local", "tasks", name)
        os.makedirs(folder)
        task = {"ticket": f"https://github.com/o/app/issues/{name}", "state": "PR_READY", "pr": f"https://github.com/o/app/pull/{number}",
                "requirements": ["REQ-01"], "stages": {"pr": {"status": "done"}, "remember": {"status": "done"}},
                "worktree": {"path": "/w", "branch": "b", "base": "0" * 40, "head": HEAD, "commits": [HEAD]}, **more}
        self.write(folder, "task.json", task)
        return folder

    def write(self, folder, name, value):
        with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
            json.dump(value, f)

    def read(self, folder=None, name="feedback.json"):
        with open(os.path.join(folder or self.folder, name), encoding="utf-8") as f:
            return json.load(f)

    def run_it(self, *args, github=None, stdin=None):
        """(exit code, what it printed). `github` is one answer, a list of them, or a function of the pull request's number."""
        def ask(owner, repo, number, cursors):
            got = github(number) if callable(github) else github.pop(0) if isinstance(github, list) else github
            if isinstance(got, Exception):
                raise got
            return got
        out = io.StringIO()
        with mock.patch.object(feedback, "ask", side_effect=ask) as asked, contextlib.redirect_stdout(out), \
                mock.patch.object(sys, "stdin", io.StringIO(json.dumps(stdin) if stdin is not None else "")):
            code = feedback.main(["feedback.py", *args])
        self.asked = asked.call_count
        return code, out.getvalue()

    def sync(self, github):
        code, out = self.run_it("sync", self.workspace, github=github)
        self.assertEqual(code, 0, out)
        return out

    def save(self, items, code=0, **more):
        got, out = self.run_it("save", self.folder, stdin={"items": items, **more})
        self.assertEqual(got, code, out)
        return out

    # What is found

    def test_several_inline_comments_a_review_and_a_general_comment(self):
        out = self.sync(answer([thread("T1", comment(1, "off by one")), thread("T2", comment(2, "no test"))], [comment(3, "why this way?")],
                               [comment(4, "please change", state="CHANGES_REQUESTED"), comment(5, "", state="COMMENTED"), comment(6, "", state="APPROVED")]))
        self.assertEqual(list(self.read()["items"]), ["thread-1", "thread-2", "comment-3", "review-4"])
        for text in ("4 waiting for the developer", "app/views.py:12", "off by one", "no test", "why this way?", "please change", "REQ-01"):
            self.assertIn(text, out)

    def test_changes_requested_without_text_counts(self):
        self.sync(answer(reviews=[comment(4, "", state="CHANGES_REQUESTED")]))
        self.assertIn("review-4", self.read()["items"])

    def test_an_ai_reviewer_counts_and_is_named_as_a_bot(self):
        self.assertIn("copilot (bot)", self.sync(answer([thread("T1", comment(1, "wrong currency", "copilot", "Bot"))])))

    def test_the_developers_own_and_hidden_comments_do_not_count(self):
        self.sync(answer([thread("T1", comment(1, "note to self", "dev"))], [comment(2, "spam", isMinimized=True)]))
        self.assertEqual(self.read()["items"], {})

    def test_a_deleted_account_can_have_written_it(self):
        self.assertIn("ghost", self.sync(answer(comments=[{**comment(1, "hm"), "author": None}])))

    def test_what_is_resolved_or_answered_is_not_waiting(self):
        out = self.sync(answer([thread("T1", comment(1, "a"), isResolved=True), thread("T2", comment(2, "b"), comment(3, "done", "dev"))]))
        self.assertIn("nothing waiting", out)
        self.assertIn("1 answered in its thread", out)
        self.assertIn("1 resolved", out)

    def test_an_answer_to_the_developers_reply_is_waiting(self):
        out = self.sync(answer([thread("T1", comment(1, "a"), comment(2, "done", "dev"), comment(3, "not quite"))]))
        self.assertIn("1 waiting", out)
        self.assertIn("not quite", out)

    def test_all_pages_are_read(self):
        self.sync([answer(comments=[comment(9, "new")], before="X"), answer(comments=[comment(1, "old")])])
        self.assertEqual(self.asked, 2)
        self.assertEqual(set(self.read()["items"]), {"comment-1", "comment-9"})

    # Again, after a restart or a commit

    def test_a_second_look_keeps_decisions_and_adds_only_what_is_new(self):
        first = thread("T1", comment(1, "a"))
        self.sync(answer([first]))
        self.save({"thread-1": {"class": "suggestion", "decision": "none", "reason": "the plan chose this"}})
        out = self.sync(answer([first, thread("T2", comment(2, "after the push"))], head=NEXT))
        self.assertEqual(self.read()["items"]["thread-1"]["decision"], "none")
        self.assertIn("1 waiting", out)
        self.assertIn("after the push", out)
        self.assertNotIn("  | a\n", out)

    def test_an_edited_comment_is_waiting_again_but_a_bots_summary_is_not(self):
        self.sync(answer(comments=[comment(1, "a"), comment(2, "80%", "cov", "Bot")]))
        self.save({key: {"class": "nothing asked", "decision": "none", "reason": "only a report"} for key in ("comment-1", "comment-2")})
        out = self.sync(answer(comments=[comment(1, "a, and fix b"), comment(2, "81%", "cov", "Bot")]))
        self.assertIn("1 waiting", out)
        self.assertIn("a, and fix b", out)
        self.assertEqual(self.read()["items"]["comment-2"]["body"], "81%")

    def test_a_commit_the_ticket_does_not_know_is_named(self):
        self.assertIn("does not know", self.sync(answer(head=NEXT)))
        self.assertNotIn("does not know", self.sync(answer()))

    def test_a_bots_long_report_is_cut_and_a_persons_comment_is_not(self):
        out = self.sync(answer(comments=[comment(1, "<!-- id -->\n<details>\nreport " + "x" * 900, "ci", "Bot"), comment(2, "y" * 900)]))
        self.assertNotIn("x" * 600, out)
        self.assertIn("y" * 900, out)
        self.assertNotIn("<!--", out)
        self.assertNotIn("<details>", out)
        self.assertIn("x" * 900, self.read()["items"]["comment-1"]["body"])

    def test_two_pull_requests_stay_apart(self):
        other = self.ticket("app-2", 8)
        out = self.sync(lambda number: answer(comments=[comment(number, f"for {number}")]))
        self.assertEqual(list(self.read()["items"]), ["comment-7"])
        self.assertEqual(list(self.read(other)["items"]), ["comment-8"])
        self.assertIn("app-1", out)
        self.assertIn("app-2", out)

    def test_one_pull_request_can_be_chosen(self):
        self.ticket("app-2", 8)
        self.assertEqual(self.run_it("sync", self.workspace, "--pr", "https://github.com/o/app/pull/8/files", github=answer())[0], 0)
        self.assertFalse(os.path.exists(os.path.join(self.folder, "feedback.json")))
        code, out = self.run_it("sync", self.workspace, "--pr", "https://github.com/o/app/pull/9", github=answer())
        self.assertEqual(code, 1)
        self.assertIn("no ticket", out)

    def test_finished_tickets_and_those_without_a_pull_request_are_left_alone(self):
        self.write(self.folder, "task.json", {"state": "COMPLETED", "pr": "https://github.com/o/app/pull/7"})
        self.ticket("app-2", 8, pr=None)
        self.assertIn("No ticket here has an open pull request", self.sync(answer()))
        self.assertEqual(self.asked, 0)

    def test_a_merged_pull_request_is_said_and_not_asked_about_again(self):
        self.assertIn("MERGED", self.sync(answer(state="MERGED")))
        self.sync(answer(state="MERGED"))
        self.assertEqual(self.asked, 0)

    def test_a_failed_request_keeps_what_is_known_and_the_others_go_on(self):
        self.sync(answer(comments=[comment(1, "a")]))
        self.ticket("app-2", 8)
        code, out = self.run_it("sync", self.workspace, github=lambda number: OSError("no network") if number == 7 else answer())
        self.assertEqual(code, 1)
        self.assertIn("no network", out)
        self.assertIn("app-2", out)
        self.assertIn("comment-1", self.read()["items"])

    def test_the_task_file_is_never_written(self):
        before = self.read(name="task.json")
        self.sync(answer(comments=[comment(1, "a")]))
        self.save({"comment-1": {"class": "bug", "decision": "fix", "file": "app/x.py:3"}})
        self.assertEqual(self.read(name="task.json"), before)

    def test_a_ticket_that_is_at_work_is_named(self):
        self.write(self.folder, "task.json", {**self.read(name="task.json"), "state": "IMPLEMENTING"})
        self.assertIn("at work (IMPLEMENTING)", self.sync(answer(comments=[comment(1, "a")])))

    # Decisions

    def test_a_fix_becomes_a_finding_of_the_review(self):
        self.sync(answer([thread("T1", comment(1, "off by one"))]))
        self.save({"thread-1": {"class": "bug", "decision": "fix"}})
        found = self.read(name="review.json")["findings"]
        self.assertEqual([(f["id"], f["file"], f["severity"], f["disposition"], f["head"]) for f in found],
                         [("F-01", "app/views.py:12", "major", "open", HEAD)])
        self.assertIn("#c1", found[0]["source"])
        self.assertEqual(self.read()["items"]["thread-1"]["finding"], "F-01")
        self.save({"thread-1": {"class": "bug", "decision": "fix"}})
        self.assertEqual(len(self.read(name="review.json")["findings"]), 1)

    def test_a_suggestion_is_minor_and_a_general_comment_needs_its_file(self):
        self.sync(answer(comments=[comment(1, "a"), comment(2, "b")]))
        self.assertIn("file", self.save({"comment-1": {"class": "suggestion", "decision": "fix"}}, code=1))
        self.save({"comment-1": {"class": "suggestion", "decision": "fix", "file": "app/x.py:3"}})
        self.assertEqual(self.read(name="review.json")["findings"][0]["severity"], "minor")

    def test_wrong_decisions_save_nothing(self):
        self.sync(answer(comments=[comment(1, "a"), comment(2, "b")]))
        for wrong in ({"comment-9": {"class": "bug"}}, {"comment-1": {"class": "nice"}}, {"comment-1": {"decision": "maybe"}},
                      {"comment-1": {"decision": "none", "class": "false positive"}}, {"comment-1": {"decision": "reply"}},
                      {"comment-1": {"body": "x"}}, {"comment-1": {"class": "bug"}, "comment-2": {"class": "nice"}}):
            self.save(wrong, code=1)
        self.assertNotIn("class", self.read()["items"]["comment-1"])

    def test_status_follows_a_fix_to_the_push_and_the_reply(self):
        self.sync(answer([thread("T1", comment(1, "off by one"))]))
        self.save({"thread-1": {"class": "bug", "decision": "fix"}})
        status = lambda: self.run_it("status", self.workspace)[1]  # noqa: E731
        self.assertIn("to fix (F-01)", status())
        self.assertEqual(evidence.save_review(self.folder, {"findings": [{"id": "F-01", "disposition": "fixed", "commit": NEXT}]}), [])
        self.assertIn("fixed, not pushed", status())
        self.save({}, push_approval={"head": NEXT, "at": "now"})
        self.sync(answer([thread("T1", comment(1, "off by one"))], head=NEXT))
        self.assertIn("fixed, not answered", status())
        self.sync(answer([thread("T1", comment(1, "off by one"), comment(2, "done", "dev"))], head=NEXT))
        self.assertIn("1 answered in its thread", status())

    def test_status_asks_github_nothing(self):
        self.sync(answer())
        self.run_it("status", self.workspace)
        self.assertEqual(self.asked, 0)

    # The yes before a push

    def test_a_push_needs_a_yes_for_that_commit_only_while_a_fix_is_open(self):
        self.assertEqual(feedback.push_problems(self.folder, [HEAD]), [])  # no feedback at all
        self.sync(answer([thread("T1", comment(1, "a"))]))
        self.assertEqual(feedback.push_problems(self.folder, [HEAD]), [])
        self.save({"thread-1": {"class": "bug", "decision": "fix"}})
        self.assertIn("push_approval", feedback.push_problems(self.folder, [NEXT])[0])
        self.save({}, push_approval={"head": NEXT, "at": "now"})
        self.assertEqual(feedback.push_problems(self.folder, [NEXT]), [])
        self.assertTrue(feedback.push_problems(self.folder, ["c" * 40]))
        evidence.save_review(self.folder, {"findings": [{"id": "F-01", "disposition": "fixed", "commit": NEXT}]})
        self.sync(answer([thread("T1", comment(1, "a"))], head=NEXT))
        self.assertEqual(feedback.push_problems(self.folder, ["c" * 40]), [])

    def test_a_look_before_the_fix_is_made_does_not_close_it(self):
        """The pull request is still at the commit that the ticket knows, so nothing was pushed."""
        github = answer([thread("T1", comment(1, "a"))])
        self.sync(github)
        self.save({"thread-1": {"class": "bug", "decision": "fix"}})
        self.assertIn("to fix (F-01)", self.sync(github))
        self.assertTrue(feedback.push_problems(self.folder, [NEXT]))

    def test_a_push_by_the_developer_also_closes_the_fix(self):
        self.sync(answer([thread("T1", comment(1, "a"))]))
        self.save({"thread-1": {"class": "bug", "decision": "fix"}})
        evidence.save_review(self.folder, {"findings": [{"id": "F-01", "disposition": "fixed", "commit": NEXT}]})
        task = self.read(name="task.json")
        self.write(self.folder, "task.json", {**task, "worktree": {**task["worktree"], "head": NEXT}})
        self.assertIn("fixed, not answered", self.sync(answer([thread("T1", comment(1, "a"))], head=NEXT)))

    def settle(self, name, disposition="fixed", **more):
        self.assertEqual(evidence.save_review(self.folder, {"findings": [{"id": name, "disposition": disposition, **more}]}), [])

    def test_an_accepted_fix_still_waits_and_a_duplicate_waits_for_the_one_that_stays(self):
        two = answer([thread("T1", comment(1, "a")), thread("T2", comment(2, "the same"))])
        self.sync(two)
        self.save({"thread-1": {"class": "bug", "decision": "fix"}, "thread-2": {"class": "bug", "decision": "fix"}})
        self.settle("F-01", "accepted")
        self.settle("F-02", "duplicate", duplicate_of="F-01")
        shown = self.sync(two)
        self.assertIn("to fix (F-01)", shown)
        self.assertIn("to fix (F-02)", shown)
        self.assertTrue(all("pushed" not in one for one in self.read()["items"].values()))
        self.assertTrue(feedback.push_problems(self.folder, [NEXT]))
        self.settle("F-01", commit=NEXT)
        self.sync(answer(two["repository"]["pullRequest"]["reviewThreads"]["nodes"], head=NEXT))
        self.assertEqual([one["pushed"] for one in self.read()["items"].values()], [NEXT, NEXT])

    def test_an_edit_during_the_fix_waits_with_its_new_text_and_the_push_still_needs_a_yes(self):
        edited = answer([thread("T1", comment(1, "fix a and b"))])
        self.sync(answer([thread("T1", comment(1, "fix a"))]))
        self.save({"thread-1": {"class": "bug", "decision": "fix"}})
        out = self.sync(edited)
        for text in ("1 waiting", "fix a and b", "being fixed as F-01"):
            self.assertIn(text, out)
        self.assertTrue(feedback.push_problems(self.folder, [NEXT]))
        self.save({"thread-1": {"class": "bug"}})  # the edit asks for nothing more
        self.assertIn("to fix (F-01)", self.sync(edited))
        self.sync(answer([thread("T1", comment(1, "fix a, b and c"))]))
        self.save({"thread-1": {"decision": "fix"}})
        self.assertEqual([one["finding"] for one in self.read(name="review.json")["findings"]], ["fix a", "fix a, b and c"])

    def test_a_second_round_needs_its_own_yes(self):
        """The approval of the first round is for the commit that the pull request is still at."""
        first, second = thread("T1", comment(1, "a")), thread("T2", comment(2, "b"))
        self.sync(answer([first]))
        self.save({"thread-1": {"class": "bug", "decision": "fix"}})
        self.save({}, push_approval={"head": HEAD, "at": "now"})
        self.settle("F-01", commit=HEAD)
        self.sync(answer([first, second]))
        self.assertNotIn("push_approval", self.read())
        self.save({"thread-2": {"class": "bug", "decision": "fix"}})
        self.settle("F-02", commit=NEXT)
        self.assertIn("fixed, not pushed", self.sync(answer([first, second])))
        self.assertTrue(feedback.push_problems(self.folder, [NEXT]))

    def test_a_fix_that_was_rejected_needs_no_push(self):
        github = answer([thread("T1", comment(1, "a"))])
        self.sync(github)
        self.save({"thread-1": {"class": "suggestion", "decision": "fix"}})
        self.settle("F-01", "left", reason="not worth it now")
        self.assertIn("left, not answered", self.sync(github))

    def test_a_decision_to_fix_is_not_a_review_of_the_commit(self):
        self.sync(answer([thread("T1", comment(1, "a"))]))
        self.save({"thread-1": {"class": "bug", "decision": "fix"}})
        self.assertEqual(self.read(name="review.json")["reviews"], [])

    def test_a_fix_is_not_dropped_while_its_finding_is_open(self):
        self.sync(answer([thread("T1", comment(1, "a"))]))
        self.save({"thread-1": {"class": "suggestion", "decision": "fix"}})
        self.assertIn("F-01 is open", self.save({"thread-1": {"decision": "later"}}, code=1))
        self.assertEqual(self.read()["items"]["thread-1"]["decision"], "fix")
        self.settle("F-01", "left", reason="the developer waits with it")
        self.save({"thread-1": {"decision": "later"}})

    def test_a_pushed_fix_can_be_chosen_again(self):
        github = answer([thread("T1", comment(1, "a"))])
        self.sync(github)
        self.save({"thread-1": {"class": "bug", "decision": "fix"}})
        self.settle("F-01", commit=HEAD)
        self.sync(github)
        self.save({"thread-1": {"decision": "fix"}})
        self.assertIn("to fix (F-02)", self.sync(github))

    def test_the_commit_is_looked_for_in_the_pull_request(self):
        path = os.path.join(self.workspace, "repo")
        git = ["git", "-C", path, "-c", "user.name=t", "-c", "user.email=t@example.com"]
        subprocess.run(["git", "init", "-q", path], check=True)
        commits = []
        for text in "ab":
            subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", text], check=True)
            commits.append(subprocess.run([*git, "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip())
        self.assertTrue(CONTAINS(path, commits[0][:9], commits[1]))
        self.assertFalse(CONTAINS(path, commits[1], commits[0]))
        self.assertFalse(CONTAINS(path, commits[0], "c" * 40))
        self.assertFalse(CONTAINS(path, None, commits[0]))

    def test_a_broken_file_is_never_written_over(self):
        with open(os.path.join(self.folder, "feedback.json"), "w", encoding="utf-8") as f:
            f.write("{")
        code, out = self.run_it("sync", self.workspace, github=answer())
        self.assertEqual(code, 1)
        self.assertIn("feedback.json", out)
        self.assertTrue(feedback.push_problems(self.folder, [HEAD]))

    def test_gh_is_asked_once_with_the_pull_request(self):
        done = subprocess.CompletedProcess([], 0, json.dumps({"data": answer()}), "")
        with mock.patch.object(subprocess, "run", return_value=done) as run:
            self.assertEqual(feedback.ask("o", "app", 7, {})["viewer"]["login"], "dev")
        command = run.call_args[0][0]
        self.assertEqual(command[:3], ["gh", "api", "graphql"])
        self.assertIn("number=7", command)
        with mock.patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 1, "", "HTTP 502")):
            self.assertRaisesRegex(OSError, "502", feedback.ask, "o", "app", 7, {})


if __name__ == "__main__":
    unittest.main()
