"""A whole review, replayed through the scripts: what a real one found, and four small cases. Run: python3 -m unittest test_review_replay

It shows that the record of a review cannot say more than what was done. Whether Claude finds the right things, and rejects the wrong ones, only a
live run shows.
"""

import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import evidence  # noqa: E402
import test_evidence  # noqa: E402

# One real pull request, in the order it was found: who found it, how serious, and what became of it. Its texts and names are left out.
# "=26": the same as F-26. That review had no word for it, and saved it as rejected.
REAL = """review major fixed, review major left, review major fixed, reviewer minor left, guidelines minor left, reviewer minor rejected,
review major fixed, review major fixed, review major fixed, review major left, review minor left, review major fixed, review major fixed,
review major fixed, review major fixed, review major fixed, review major fixed, review major fixed, review major fixed, review major fixed,
review major fixed, review major fixed, e2e major left, reviewer major =26, reviewer major =27, reviewer major fixed, reviewer major fixed,
review minor left, review minor left"""
FOUND = [(f"F-{n:02}", *one.split()) for n, one in enumerate(REAL.split(","), 1)]
FIXED = [name for name, _, _, end in FOUND if end == "fixed"]


def test_of(name):
    return f"tests/test_rules.py::Rules::test_{name[2:]}"


class Replay(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        names = [name[2:] for name, *_ in FOUND]
        tests = "import unittest\nfrom app import rules\n\n\nclass Rules(unittest.TestCase):\n" + "\n".join(
            f"    def test_{n}(self):\n        self.assertTrue(rules.rule_{n}())\n" for n in names if f"F-{n}" in FIXED)
        self.rules = {n: False for n in names}
        self.ticket = test_evidence.Ticket(os.path.realpath(temp.name), before={"app/rules.py": self.code()})
        self.ticket.write({"tests/test_rules.py": tests})
        self.reviewed = self.ticket.commit("tests that show the problems")

    def code(self):
        return "\n\n".join(f"def rule_{n}():\n    return {right}\n" for n, right in self.rules.items())

    def find(self, found):
        return self.save({"head": self.reviewed, "findings": [{"source": source, "file": "app/rules.py:2", "severity": severity, "finding": f"rule {name} is wrong"}
                                                              for name, source, severity, _ in found]})

    def save(self, change):
        r = self.ticket.cli("review", self.ticket.folder, text=json.dumps(change))
        return r.returncode, r.stdout

    def end(self, name, how, **more):
        return self.save({"findings": [{"id": name, "disposition": how, **more}]})

    def fix(self, *names):
        for name in names:
            self.rules[name[2:]] = True
        self.ticket.write({"app/rules.py": self.code()})
        return self.ticket.commit("fix " + ", ".join(names))

    def progress(self, **task):
        """Each time a process of its own, that knows only what is in the task folder: as good as a new session."""
        self.ticket.save("task.json", {**self.ticket.task, **task})
        r = self.ticket.cli("findings", self.ticket.folder)
        return r.returncode, r.stdout

    def test_a_real_review_is_complete_only_with_its_proof(self):
        self.find(FOUND)
        waivers = [{"check": name, "plan_version": 1, "reason": "developer: accepted, and written in the README"} for name, _, severity, end in FOUND
                   if (severity, end) == ("major", "left")]
        self.ticket.run("red", test_evidence.UNIT)
        commit = self.fix(*FIXED)
        self.save({"head": commit, "findings": []})
        for name, _, _, end in FOUND:
            how = {"id": name, "disposition": end, "reason": "outside of this change, said in the README"}
            if end == "fixed":
                how = {"id": name, "disposition": end, "commit": commit}
            elif end == "rejected":
                how["evidence"] = "app/rules.py:1"
            elif end.startswith("="):
                how = {"id": name, "disposition": "duplicate", "duplicate_of": f"F-{end[1:]}"}
            self.assertEqual(self.save({"findings": [how]})[0], 0, how)
        # As that review ended: every fix has a commit, and nothing that shows it.
        code, out = self.progress(waivers=waivers)
        self.assertEqual((code, out.splitlines()[-1]), (1, "NOT COMPLETE: 18 to settle"))
        for name in FIXED:
            self.end(name, "fixed", commit=commit, test=test_of(name))
        self.assertIn("NOT COMPLETE: 18 to settle", self.progress(waivers=waivers)[1])  # named, and not run on the final commit
        self.ticket.run("unit_tests", test_evidence.UNIT)
        code, out = self.progress(waivers=waivers)
        self.assertEqual((code, out.splitlines()[-2:]), (0, ["8 DEFERRED, 2 DUPLICATE, 1 REJECTED, 18 VERIFIED", "COMPLETE: every finding is settled"]), out)
        self.assertNotIn("never seen to fail", out)
        self.assertIn("NOT COMPLETE: 3 to settle", self.progress()[1])  # the majors that were left, without the developer's yes

    def test_a_fix_that_does_not_work_is_not_verified(self):
        self.find(FOUND[:1])
        self.ticket.write({"app/rules.py": self.code() + "# tried\n"})
        self.end("F-01", "fixed", commit=self.ticket.commit("fix"), test=test_of("F-01"))
        run = self.ticket.run("unit_tests", test_evidence.UNIT)
        code, out = self.progress()
        self.assertEqual(code, 1)
        self.assertIn(f"failed in {run}", out)

    def test_a_false_positive_needs_the_line_that_shows_it(self):
        self.find(FOUND[:1])
        self.end("F-01", "rejected", reason="the rule is only for the staff page")
        self.assertIn("rejected without evidence", self.progress()[1])
        self.end("F-01", "rejected", evidence="app/rules.py:1")
        self.assertEqual(self.progress()[0], 0)

    def test_the_same_problem_twice_is_fixed_once(self):
        self.find(FOUND[:1] * 2)
        self.end("F-02", "duplicate", duplicate_of="F-01")
        out = self.progress()[1]
        self.assertIn("F-02 DUPLICATE of F-01", out)
        self.assertIn("MISSING: F-01 is open", out)
        self.assertNotIn("MISSING: F-02", out)

    def test_a_session_that_stops_halfway_is_taken_up_where_it_was(self):
        self.find(FOUND[:4])
        self.end("F-01", "accepted")
        self.end("F-03", "accepted")
        self.end("F-01", "fixed", commit=self.fix("F-01"), test=test_of("F-01"))
        before = evidence.load_review(self.ticket.folder)
        out = self.progress()[1]
        for name, where in (("F-01", "FIXED"), ("F-02", "OPEN"), ("F-03", "ACCEPTED"), ("F-04", "OPEN")):
            self.assertIn(f"{name} {where}", out)
        self.assertEqual(evidence.load_review(self.ticket.folder), before)  # to look changes nothing
        # The next session fixes F-03 only, and the first fix still counts on the new commit.
        self.end("F-03", "fixed", commit=self.fix("F-03"), test=test_of("F-03"))
        self.ticket.run("unit_tests", test_evidence.UNIT)
        out = self.progress()[1]
        self.assertIn("F-01 VERIFIED", out)
        self.assertIn("F-03 VERIFIED", out)


if __name__ == "__main__":
    unittest.main()
