"""Tests for feedback_watch.py, without waiting and without GitHub. Run: python3 -m unittest skills/ticket/test_feedback_watch.py"""

import contextlib
import io
import json
import os
import subprocess
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import feedback  # noqa: E402
import feedback_watch  # noqa: E402
import test_feedback  # noqa: E402
from test_feedback import answer, comment, thread  # noqa: E402

SCRIPT = os.path.abspath(feedback_watch.__file__)


class Watch(unittest.TestCase):
    ticket, write, read = test_feedback.Feedback.ticket, test_feedback.Feedback.write, test_feedback.Feedback.read
    setUp = test_feedback.Feedback.setUp

    def watch(self, *looks, session="s1", parents=None, after=None):
        """(exit code, output, how many looks). Each look is an answer, an error, or {pull request: answer}; after the last one it is stopped."""
        looks, self.looked = list(looks), 0

        def ask(owner, repo, number, cursors):
            got = looks[self.looked]
            if callable(got):
                got = got()
            got = got[number] if number in (got if isinstance(got, dict) else ()) else got
            if isinstance(got, Exception):
                raise got
            return got

        def sleep(seconds):
            self.slept += seconds
            if self.slept % feedback_watch.EVERY == 0:
                self.looked += 1
                if self.looked == len(looks):
                    feedback_watch.save(self.workspace, on=False)
        self.slept, out = 0, io.StringIO()
        with mock.patch.object(feedback, "ask", side_effect=ask), mock.patch.object(feedback_watch.time, "sleep", side_effect=sleep), \
                mock.patch.object(feedback_watch, "parents", side_effect=parents or (lambda: [1])), contextlib.redirect_stdout(out):
            code = feedback_watch.main(["x", "watch", self.workspace, "--session", session, *(["--after", after] if after else [])])
        return code, out.getvalue()

    def test_it_is_quiet_until_something_is_written_and_then_ends(self):
        code, out = self.watch(answer(), answer(), answer([thread("T1", comment(1, "a")), thread("T2", comment(2, "b"))], reviews=[
            comment(3, "fix", state="CHANGES_REQUESTED")]))
        self.assertEqual((code, self.looked), (0, 2))
        self.assertIn("app-1: 2 inline comments, 1 review from reviewer. https://github.com/o/app/pull/7", out)
        self.assertIn("openedx:pr-feedback", out)
        self.assertIn(f"watch {self.workspace} --session s1 --after news", out)
        self.assertTrue(feedback_watch.load(self.workspace)["on"])

    def test_each_comment_is_told_once_also_by_a_later_watcher(self):
        first = comment(1, "a")
        self.assertIn("1 general comment", self.watch(answer(comments=[first]))[1])
        self.assertEqual(self.watch(answer(comments=[first]), after="news")[1], "")
        self.on()
        self.assertIn("1 general comment", self.watch(answer(comments=[first, comment(2, "b")]), after="news")[1])
        self.assertIn("1 general comment", self.watch(answer(comments=[comment(1, "a, and c"), comment(2, "b")]), after="news")[1])

    def on(self):
        feedback_watch.save(self.workspace, on=True)

    def sync(self, github):
        with mock.patch.object(feedback, "ask", return_value=github), contextlib.redirect_stdout(io.StringIO()):
            feedback.main(["x", "sync", self.workspace])

    def test_news_that_nobody_read_is_told_again_in_the_next_session(self):
        """Claude Code was closed after the watcher ended and before the comments were shown."""
        github = answer(comments=[comment(1, "a")])
        self.watch(github)
        self.assertIn("1 general comment", self.watch(github, after="restart")[1])
        self.sync(github)
        self.assertEqual(self.watch(github, after="restart")[1], "")

    def test_a_sync_does_not_use_up_the_news_of_a_ticket_at_work(self):
        github, task = answer(comments=[comment(1, "a")]), self.read(name="task.json")
        self.write(self.folder, "task.json", {**task, "state": "IMPLEMENTING"})
        self.sync(github)
        self.write(self.folder, "task.json", task)
        self.assertIn("1 general comment", self.watch(github)[1])

    def test_a_stop_during_a_look_holds(self):
        def stopped():
            feedback_watch.save(self.workspace, on=False)
            return answer(comments=[comment(1, "a")])
        self.assertEqual(self.watch(stopped)[1], "")
        self.assertFalse(feedback_watch.load(self.workspace)["on"])

    def test_only_the_developer_turns_it_on_again(self):
        for after in ("news", "restart"):
            feedback_watch.save(self.workspace, on=False)
            self.assertEqual(self.watch(answer(comments=[comment(1, "a")]), after=after)[1], "")
            self.assertFalse(feedback_watch.load(self.workspace)["on"])
        self.assertIn("1 general comment", self.watch(answer(comments=[comment(1, "a")]))[1])

    def test_watch_right_after_stop_waits_for_the_old_one_to_end(self):
        feedback_watch.save(self.workspace, on=False, session="s1")
        held = feedback_watch.lock(self.workspace)
        done, real = [], feedback_watch.lock

        def lock(workspace):
            done.append(1)
            if len(done) == 3:
                held.close()
            return real(workspace)
        with mock.patch.object(feedback_watch, "lock", side_effect=lock):
            code, out = self.watch(answer(comments=[comment(1, "a")]), session="s2")
        self.assertEqual(code, 0)
        self.assertIn("1 general comment", out)

    def test_each_ticket_that_cannot_be_reached_is_told(self):
        away = OSError("gone")
        self.ticket("app-2", 8)
        self.assertIn("app-1: OSError", self.watch(*[{7: away, 8: answer()}] * 3)[1])
        out = self.watch(*[{7: away, 8: away}] * 3, after="news")[1]
        self.assertIn("app-2: OSError", out)
        self.assertNotIn("app-1", out)
        self.assertIn("app-1: OSError", self.watch(*[{7: away, 8: answer()}] * 3)[1])  # typed again: told again

    def test_a_machine_without_ps_can_watch(self):
        with mock.patch.object(subprocess, "run", side_effect=FileNotFoundError("ps")):
            self.assertEqual(feedback_watch.parents(), [os.getppid()])

    def test_what_a_sync_already_showed_is_not_told(self):
        github = answer(comments=[comment(1, "a")])
        self.sync(github)
        self.assertEqual(self.watch(github)[1], "")

    def test_several_pull_requests_are_told_apart(self):
        self.ticket("app-2", 8)
        out = self.watch({7: answer(comments=[comment(1, "a")]), 8: answer([thread("T", comment(2, "b", "ai", "Bot"))])})[1]
        self.assertIn("app-1: 1 general comment from reviewer. https://github.com/o/app/pull/7", out)
        self.assertIn("app-2: 1 inline comment from ai (bot). https://github.com/o/app/pull/8", out)

    def test_a_ticket_at_work_is_told_when_it_is_back_at_its_pull_request(self):
        github, task = answer(comments=[comment(1, "a")]), self.read(name="task.json")
        self.write(self.folder, "task.json", {**task, "state": "IMPLEMENTING"})
        self.assertEqual(self.watch(github)[1], "")
        self.write(self.folder, "task.json", task)
        self.assertIn("1 general comment", self.watch(github)[1])

    def test_an_edit_of_a_comment_that_is_being_fixed_is_told(self):
        self.watch(answer(comments=[comment(1, "a")]))
        with mock.patch.object(feedback, "contains", return_value=False):
            self.assertEqual(feedback.save(self.folder, {"items": {"comment-1": {"class": "bug", "decision": "fix", "file": "app/x.py:3"}}}), [])
            edited = answer(comments=[comment(1, "a and b")])
            self.assertIn("1 general comment", self.watch(edited)[1])
            self.assertEqual(self.watch(edited, after="news")[1], "")

    def test_a_merged_pull_request_is_told_once(self):
        self.assertIn("is MERGED", self.watch(answer(state="MERGED"))[1])
        self.assertEqual(self.watch(OSError("not asked again"))[1], "")

    def test_github_away_is_told_once_after_three_looks(self):
        away = OSError("no network")
        self.assertEqual(self.watch(away, away, answer())[1], "")
        code, out = self.watch(away, away, away)
        self.assertEqual((code, self.looked), (0, 2))
        self.assertIn("3 times in a row: app-1: OSError: no network", out)
        self.assertEqual(self.watch(away, away, away, away, after="news")[1], "")
        self.on()
        self.watch(answer(), after="news")
        self.assertEqual(feedback_watch.load(self.workspace)["failing"], [])

    def test_a_second_watcher_does_not_start(self):
        feedback_watch.save(self.workspace, on=True, session="s1")
        with feedback_watch.lock(self.workspace):
            code, out = self.watch(answer(), session="s2")
        self.assertEqual(code, feedback_watch.TAKEN)
        self.assertIn("by session s1", out)

    def test_it_ends_when_claude_code_is_gone(self):
        chain = iter([[5, 4], [1]])
        self.assertEqual(self.watch(answer(), answer(comments=[comment(1, "a")]), parents=lambda: next(chain))[1], "")
        self.assertEqual(self.read()["items"], {})

    def test_a_folder_without_tickets_is_refused(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(feedback_watch.main(["x", "watch", os.path.join(self.workspace, "other")]), 1)
        self.assertIn("no tickets", out.getvalue())

    # The hook

    def run_hook(self, cwd=None, text=None):
        done = subprocess.run([sys.executable, "-B", SCRIPT, "hook"], capture_output=True, text=True,
                              input=text or json.dumps({"cwd": cwd or self.workspace, "session_id": "s9", "source": "startup"}))
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        return done.stdout

    def test_a_new_session_is_told_to_watch_again_only_when_it_was_on(self):
        self.assertEqual(self.run_hook(), "")
        feedback_watch.save(self.workspace, on=True)
        given = json.loads(self.run_hook(self.folder))["hookSpecificOutput"]
        self.assertEqual(given["hookEventName"], "SessionStart")
        self.assertIn(f"watch {self.workspace} --session s9 --after restart", given["additionalContext"])
        with feedback_watch.lock(self.workspace):
            self.assertEqual(self.run_hook(), "")
        with contextlib.redirect_stdout(io.StringIO()):
            feedback_watch.main(["x", "stop", self.workspace])
        self.assertEqual(self.run_hook(), "")

    def test_the_hook_never_stops_a_session(self):
        self.assertEqual(self.run_hook(text="not json"), "")

    def test_the_real_process_ends_soon_after_stop(self):
        self.write(self.folder, "task.json", {"state": "COMPLETED"})
        with subprocess.Popen([sys.executable, "-B", SCRIPT, "watch", self.workspace], stdout=subprocess.PIPE, text=True) as process:
            while not feedback_watch.load(self.workspace).get("on"):
                self.assertIsNone(process.poll())
            subprocess.run([sys.executable, "-B", SCRIPT, "stop", self.workspace], check=True, capture_output=True)
            self.assertEqual(process.communicate(timeout=20)[0], "")
            self.assertEqual(process.returncode, 0)


if __name__ == "__main__":
    unittest.main()
