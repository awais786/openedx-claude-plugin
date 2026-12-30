"""Tests for evidence.py: results that look right and are not. Real repositories and real test runs. Run: python3 -m unittest test_evidence"""

import copy
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check_task  # noqa: E402
import evidence  # noqa: E402

SCRIPT = os.path.join(HERE, "evidence.py")
OLD = "def price(total, member):\n    return total\n\n\ndef checkout(total, member):\n    return price(total, member)\n"
NEW = OLD.replace("    return total\n", "    return total * 0.9 if member else total\n", 1)
GOOD = """import unittest
from unittest import mock
from app import shop


class Price(unittest.TestCase):
    def test_a_member_pays_less(self):
        self.assertEqual(shop.checkout(100, True), 90)

    def test_others_pay_the_same(self):
        self.assertEqual(shop.checkout(100, False), 100)

    def test_the_price_is_mocked(self):
        with mock.patch.object(shop, "price", return_value=90):
            self.assertEqual(shop.checkout(100, True), 90)
"""
UNIT = [sys.executable, "-B", "-m", "unittest", "-v"]
MEMBER, SAME, MOCKED = (f"tests/test_price.py::Price::{name}" for name in
                        ("test_a_member_pays_less", "test_others_pay_the_same", "test_the_price_is_mocked"))


class Ticket:
    """A ticket whose change is one line of app/shop.py."""

    def __init__(self, root, before=None, code=NEW, tests=None):
        self.path, self.folder = os.path.join(root, "app-1"), os.path.join(root, "task")
        os.makedirs(self.folder)
        os.makedirs(self.path)
        self.git("init", "-q")
        self.write({"app/__init__.py": "", "app/shop.py": OLD, "tests/__init__.py": "", **(before or {})})
        self.base = self.commit("base")
        self.task = {"ticket": "https://github.com/o/r/issues/1", "risk": "low", "author_association": "OWNER", "fork": False,
                     "state": "VERIFYING", "plan_version": 1, "requirements": ["REQ-01"], "waivers": [],
                     "commands": {"unit_tests": {"run": " ".join(UNIT[:-1]), "source": "app/shop.py:1"},
                                  "lint": {"run": "git diff --check HEAD~1", "source": "no CI in this repository"}},
                     "stages": {name: {"status": "done"} for name in ("build", "check", "e2e")},
                     "worktree": {"path": self.path, "branch": "b", "base": self.base, "head": self.base, "commits": []}}
        self.save("task.json", self.task)
        with open(os.path.join(self.folder, "plan.md"), "w") as f:
            f.write("Plan version: 1\nREQ-01 a member pays 10% less\n")
        self.write(tests or {"tests/test_price.py": GOOD})
        self.before = self.run("before", UNIT)
        self.write({"app/shop.py": code})
        self.head = self.commit("change")
        self.unit, self.lint = self.run("unit_tests", UNIT), self.run("lint", ["git", "diff", "--check", "HEAD~1"])
        with open(os.path.join(self.folder, "e2e-run.log"), "w") as f:
            f.write("REQ-01 POST /checkout as e2e-member: 200, price 90\n")
        self.e2e = evidence.record(self.folder, "e2e", log=os.path.join(self.folder, "e2e-run.log"))["id"]
        evidence.save_review(self.folder, {"head": self.head, "findings": []})
        passed = {"result": "PASS", "evidence": "a member pays 90 of 100"}
        self.results = {"plan_version": 1, "head": self.head,
                        "requirements": [{"id": "REQ-01", **passed, "test": MEMBER, "run": self.unit, "baseline_run": self.before}],
                        "checks": [{"id": "unit_tests", **passed, "run": self.unit}, {"id": "lint", **passed, "run": self.lint},
                                   {"id": "review", **passed, "head": self.head}, {"id": "e2e", **passed, "run": self.e2e}]}

    def git(self, *args):
        return subprocess.run(["git", "-C", self.path, "-c", "user.name=t", "-c", "user.email=t@example.com", *args], check=True,
                              capture_output=True, text=True).stdout.strip()

    def write(self, files):
        for name, text in files.items():
            os.makedirs(os.path.dirname(os.path.join(self.path, name)), exist_ok=True)
            with open(os.path.join(self.path, name), "w") as f:
                f.write(text)

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)
        head = self.git("rev-parse", "HEAD")
        if hasattr(self, "task"):
            self.task["worktree"].update(head=head, commits=self.task["worktree"]["commits"] + [head])
            self.save("task.json", self.task)
        return head

    def save(self, name, value):
        with open(os.path.join(self.folder, name), "w") as f:
            json.dump(value, f)

    def cli(self, *args, cwd=None, text=""):
        return subprocess.run([sys.executable, "-B", SCRIPT, *args], cwd=cwd or self.path, capture_output=True, text=True, input=text)

    def run(self, name, command):
        out = self.cli("run", self.folder, name, "--", *command).stdout
        return out.splitlines()[-1].split()[1].rstrip(":")

    def problems(self, results=None, **task):
        self.save("task.json", {**self.task, **task})
        self.save("verification.json", results or self.results)
        return "\n".join(check_task.check(self.folder, "pr"))


class Case(unittest.TestCase):
    """One honest ticket for all the tests that only change what is claimed about it."""

    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.ticket = Ticket(os.path.realpath(temp.name))

    def setUp(self):
        self.results = copy.deepcopy(self.ticket.results)
        self.requirement, (self.unit, self.lint, self.review, self.e2e) = self.results["requirements"][0], self.results["checks"]
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = os.path.realpath(temp.name)

    def refused(self, text, **task):
        self.assertIn(text, self.ticket.problems(self.results, **task))


class Claims(Case):
    def test_an_honest_ticket_passes(self):
        self.assertEqual(self.ticket.problems(), "")

    # Scenario 1: the test mocks the function it should test. 2: it passes with and without the change.
    def test_a_test_that_passes_without_the_change_proves_nothing(self):
        for test in (MOCKED, SAME):
            self.requirement["test"] = test
            self.refused("also passes without the change, so it proves nothing")

    def test_behaviour_that_must_stay_the_same_is_said_and_does_not_count_as_proof(self):
        self.requirement.update(test=SAME, baseline_note="others must keep paying the full price")
        self.refused("no requirement has a test that failed without the change")
        waiver = [{"check": "baseline", "plan_version": 1, "reason": "developer: a refactoring, nothing changes"}]
        self.assertEqual(self.ticket.problems(self.results, waivers=waiver), "")

    def test_a_waived_review_does_not_hide_what_it_found(self):
        self.addCleanup(evidence._write, os.path.join(self.ticket.folder, "review.json"), evidence.load_review(self.ticket.folder))
        evidence.save_review(self.ticket.folder, {"head": self.ticket.head, "findings": [Findings.NEW]})
        self.results["checks"][2] = {"id": "review", "result": "NOT_RUN"}
        self.refused("finding F-01 (major, app/shop.py:2) is open",
                     waivers=[{"check": "review", "plan_version": 1, "reason": "developer: reviewed by hand"}])

    # Scenario 3: the log is not there, or not the one that was made.
    def test_a_missing_empty_or_changed_log(self):
        for name, change, text in (("gone", os.remove, "missing or broken"), ("empty", lambda p: open(p, "w").close(), "is empty"),
                                   ("changed", lambda p: open(p, "a").write("930 passed\n"), "was changed after the run")):
            rid = self.ticket.run(name, UNIT)
            change(os.path.join(self.ticket.folder, "runs", rid + ".log"))
            self.unit["run"] = rid
            self.refused(text)
        for rid in ("never-1", None, "../task", {"x": 1}, [["x"]]):
            self.unit["run"] = rid
            self.refused("run it again" if rid == "never-1" else "names no run")

    def test_text_is_not_a_run(self):
        for entry in (self.requirement, self.unit, self.lint, self.e2e):
            del entry["run"]
        for name in ("requirement REQ-01", "check unit_tests", "check lint", "check e2e"):
            self.refused(f"{name} names no run")

    def test_only_a_command_that_was_run_shows_tests_and_lint(self):
        path = os.path.join(self.temp, "said.log")
        with open(path, "w") as f:
            f.write("930 passed in 12.1s\nPASSED tests/test_price.py::Price::test_a_member_pays_less\n")
        self.requirement["run"] = self.unit["run"] = self.lint["run"] = evidence.record(self.ticket.folder, "said", log=path)["id"]
        for name in ("requirement REQ-01", "check unit_tests", "check lint"):
            self.refused(f"{name} rests on said-1, a log that was attached")

    # Scenario 5: nothing ran, and everything is waived.
    def test_a_ticket_where_nothing_ran_cannot_be_waived(self):
        waivers = [{"check": name, "plan_version": 1, "reason": "developer: it is fine like this"}
                   for name in ("REQ-01", "unit_tests", "lint", "review", "e2e", "baseline")]
        for entry in (*self.results["requirements"], *self.results["checks"]):
            entry["result"] = "NOT_RUN"
        self.refused("nothing shows that the change works", waivers=waivers)

    # Scenario 6: a regression behind a good summary.
    def test_a_failing_run_is_not_a_pass_whatever_the_summary_says(self):
        self.unit.update(run=self.ticket.before, evidence="930 passed, 0 failed")
        self.refused("check unit_tests rests on before-1")
        self.lint["run"] = self.ticket.run("lint", ["git", "diff", "--quiet", "HEAD~1"])
        self.refused("says PASS, and lint-")

    def test_no_test_ran(self):
        self.unit["run"] = self.ticket.run("none", ["git", "log", "-1"])
        self.refused("does not show that any test ran")

    def test_the_test_must_be_in_the_commit_and_in_the_log(self):
        for test, text in (("tests/test_gone.py::A::test_x", "not a test file in the commit"), ("app/shop.py::price", "not a test file"),
                           ("tests/test_price.py", "write `<path"), ("tests/test_price.py::Price::test_other", "is not in the log")):
            self.requirement["test"] = test
            self.refused(text)

    def test_a_requirement_without_a_test_says_why_and_is_in_its_log(self):
        del self.requirement["test"]
        self.refused("no_test does not say why")
        self.requirement.update(no_test="only a page shows it, see e2e", run=self.ticket.e2e)
        self.assertNotIn("REQ-01", self.ticket.problems(self.results))
        self.requirement["run"] = self.ticket.lint
        self.refused("REQ-01 is not named in the log")

    def test_a_failed_run_or_its_own_command_line_shows_no_requirement(self):
        self.requirement.pop("test")
        self.requirement["no_test"] = "only a page shows it, see e2e"
        for script, text in (("echo 'E2E FAIL REQ-01 a title is kept'; exit 1", "failed (exit code 1)"), ("echo E2E FAIL REQ-01 a title is kept", "failed (exit code 0)"),
                             ("echo fine # REQ-01", "is not named in the log")):
            self.requirement["run"] = self.ticket.run("e2e", ["bash", "-c", script])
            self.refused(text)

    def test_the_end_to_end_log_names_each_requirement(self):
        path = os.path.join(self.temp, "said.log")
        with open(path, "w") as f:
            f.write("everything looked fine to me, also REQ-011\n")
        self.e2e["run"] = evidence.record(self.ticket.folder, "e2e", log=path)["id"]
        self.refused("does not name REQ-01")
        self.e2e["not_end_to_end"] = {"REQ-01": "fine"}
        self.refused("does not name REQ-01")
        self.e2e["not_end_to_end"] = {"REQ-01": "only a log line, see the unit test"}
        self.refused("names no requirement at all")

    def test_a_requirement_that_nobody_can_see_is_named_with_the_reason(self):
        self.results["requirements"].append({**self.requirement, "id": "REQ-02"})
        self.e2e["not_end_to_end"] = {"REQ-02": "only a log line, see the unit test"}
        plan = os.path.join(self.ticket.folder, "plan.md")
        with open(plan) as f:
            text = f.read()
        self.addCleanup(lambda: open(plan, "w").write(text))
        with open(plan, "a") as f:
            f.write("REQ-02 it is logged\n")
        self.assertEqual(self.ticket.problems(self.results, requirements=["REQ-01", "REQ-02"]), "")
        self.assertIn("not end to end: REQ-02, only a log line", self.ticket.cli("report", self.ticket.folder).stdout)

    def test_e2e_that_failed(self):
        path = os.path.join(self.temp, "e2e.log")
        with open(path, "w") as f:
            f.write("E2E FAIL a title is kept\nE2E RESULT 0 passed, 1 failed\n")
        self.e2e["run"] = evidence.record(self.ticket.folder, "e2e", log=path)["id"]
        self.refused("check e2e says PASS")

    def test_a_record_that_cannot_be_read_never_passes(self):
        self.save_run("odd-1", "[]")
        self.unit["run"] = "odd-1"
        self.refused("missing or broken")

    def save_run(self, rid, text):
        for name in (".json", ".log"):
            with open(os.path.join(self.ticket.folder, "runs", rid + name), "w") as f:
                f.write(text)

    def test_the_table_does_not_call_everything_verified(self):
        self.lint.update(result="NOT_RUN")
        self.ticket.problems(self.results, waivers=[{"check": "lint", "plan_version": 1, "reason": "developer: CI runs it"}])
        out = self.ticket.cli("report", self.ticket.folder).stdout
        for row in ("| REQ-01 | Verified PASS | `tests/test_price.py::Price", "| unit_tests | Verified PASS |",
                    "| lint | WAIVED (NOT_RUN) | developer: CI runs it |", "| e2e | PASS as reported |", "| review | PASS as reported |"):
            self.assertIn(row, out)
        self.assertNotIn(self.ticket.path, out)
        self.unit["result"], self.requirement["test"] = "FAIL", SAME
        self.ticket.problems(self.results)
        out = self.ticket.cli("report", self.ticket.folder).stdout
        self.assertIn("| unit_tests | Verified FAIL |", out)
        self.assertIn("| REQ-01 | NOT PROVED: ", out)


    def commands(self, **over):
        return {**self.ticket.task["commands"], **over}

    def test_a_linter_for_files_that_did_not_change_is_not_needed(self):
        lint = {"run": ["git diff --check HEAD~1", "eslint <changed .js files>"], "source": "app/shop.py:1"}
        self.assertEqual(self.ticket.problems(self.results, commands=self.commands(lint=lint)), "")
        self.refused("none for the files that changed", commands=self.commands(lint={**lint, "run": "eslint <changed .js files>"}))

    def test_one_run_is_not_two_commands(self):
        lint = {"run": ["git diff --check HEAD~1", "git diff --check HEAD~1"], "source": "app/shop.py:1"}
        self.refused("did not run", commands=self.commands(lint=lint))

    def test_a_command_of_several_lines_is_not_its_output(self):
        self.requirement.pop("test")
        self.requirement.update(no_test="only a page shows it", run=self.ticket.run("e2e", ["bash", "-c", "echo fine\n# REQ-01"]))
        self.refused("is not named in the log")

    def test_the_end_to_end_logs_are_read_together(self):
        self.results["requirements"].append({**self.requirement, "id": "REQ-02"})
        path, plan = os.path.join(self.temp, "second.log"), os.path.join(self.ticket.folder, "plan.md")
        with open(path, "w") as f:
            f.write("REQ-02 GET /log: 200\n")
        with open(plan) as f:
            text = f.read()
        self.addCleanup(lambda: open(plan, "w").write(text))
        with open(plan, "a") as f:
            f.write("REQ-02 it is logged\n")
        self.e2e["run"] = [self.e2e["run"], evidence.record(self.ticket.folder, "e2e", log=path)["id"]]
        self.assertEqual(self.ticket.problems(self.results, requirements=["REQ-01", "REQ-02"]), "")

    def test_a_part_of_the_suite_is_not_the_suite(self):
        part = self.ticket.run("unit_tests", [*UNIT, "tests.test_price.Price.test_a_member_pays_less"])
        self.results["checks"][0]["run"] = part
        self.refused("adds tests.test_price.Price.test_a_member_pays_less")
        self.results["requirements"][0]["run"], self.results["checks"][0]["run"] = part, self.ticket.unit
        self.assertEqual(self.ticket.problems(self.results), "")

    def test_any_command_is_not_the_lint(self):
        self.results["checks"][1]["run"] = self.ticket.run("lint", ["git", "log", "-1"])
        self.refused("did not run `git diff --check HEAD~1`")

    def test_the_commands_are_saved_with_where_they_come_from(self):
        self.refused("commands.lint is not saved", commands={"unit_tests": self.commands()["unit_tests"]})
        self.refused("commands.unit_tests is not saved", commands={})
        for source in ("app/shop.py:999", "gone.yml:3", "ci", None):
            self.refused("does not say where", commands=self.commands(lint={"run": "git diff --check HEAD~1", "source": source}))
        for one in ("python -m pytest tests/test_price.py", "pytest -k price", "pytest tests/test_price.py::Price"):
            self.refused("is a part of the suite", commands=self.commands(unit_tests={"run": one, "source": "app/shop.py:1"}))
        self.assertIn("app/shop.py:1", self.ticket.cli("report", self.ticket.folder).stdout if not self.ticket.problems(self.results) else "")

    def test_the_migrations_check_ran_makemigrations(self):
        self.results["checks"].append({"id": "migrations", "result": "PASS", "evidence": "No changes detected", "run": self.ticket.lint})
        self.refused("did not run `makemigrations --check`")


class Commands(unittest.TestCase):
    INSIDE = ["tutor", "dev", "run", "--rm", "-v", "/w:/mnt/app", "lms", "bash", "-c"]

    def ran(self, saved, *command, files=()):
        return evidence.not_run(saved, list(command), files)

    def test_the_way_it_is_started_does_not_matter(self):
        for command in (["pytest", "--cov"], ["python", "-Wd", "-m", "pytest", "--cov", "-q", "-rA", "-p", "no:cacheprovider"], ["/w/venv/bin/pytest", "--cov"],
                        ["uv", "run", "--with", "x", "pytest", "--cov"], ["env", "A=1", "coverage", "run", "-m", "pytest", "--cov"],
                        ["docker", "compose", "exec", "-T", "lms", "pytest", "--cov"], ["bash", "-lc", "set -e && pip install -e . && pytest --cov"],
                        [*self.INSIDE, "cd /mnt/app && export A=b && DJANGO_SETTINGS_MODULE=x python -m pytest --cov --cov-report=xml -rA 2>&1"]):
            self.assertIsNone(self.ran("pytest --cov", *command), command)
        for saved, command in (("make test", ["make", "test"]), ("make test", ["make", "-C", "/w/app", "test"]), ("npm test", ["npm", "--prefix", "/w/app", "test"]), ("npm test", ["npm", "test", "--", "--verbose"]), ("cd frontend && npm test", ["bash", "-c", "cd /w/frontend && npm test"]),
                               ("python -Wd -m pytest -m 'not slow'", ["python", "-Wd", "-m", "pytest", "-m", "not slow", "-rA"])):
            self.assertIsNone(self.ran(saved, *command), command)

    def test_the_folder_counts(self):
        for saved, right, wrong in (("cd admin && npm test", ["npm", "--prefix", "/w/admin", "test"], ["npm", "--prefix", "/w/web", "test"]),
                                    ("cd admin && npm test", ["bash", "-c", "cd /w && cd admin && npm test"], ["npm", "test"]),
                                    ("npm --prefix admin test", ["docker", "run", "-w", "/w/admin", "i", "npm", "test"], ["docker", "run", "-w", "/w/web", "i", "npm", "test"]),
                                    ("web/run.sh", ["/w/web/run.sh"], ["/w/admin/run.sh"])):
            self.assertIsNone(self.ran(saved, *right), right)
            self.assertTrue(self.ran(saved, *wrong), wrong)
        self.assertIsNone(evidence.not_run("cd admin && npm test", ["npm", "test"], [], cwd="/w/admin"))

    def test_less_than_it_or_a_hidden_failure_does(self):
        for command in (["pytest"], ["pytest", "--cov", "tests/test_x.py"], ["pytest", "--cov", "-k", "x"], ["pytest", "--cov", "--ignore=tests/slow"],
                        ["pytest", "--cov", "--co"], ["pytest", "--cov", "-x"], ["pytest", "--cov", "--cov-fail-under=0"], ["pytest", "--cov", "--cov-config=x"], ["pytest", "--cov", "--no-cov"],
                        ["echo", "pytest", "--cov"], ["python", "-c", "x", "pytest", "--cov"], ["git", "commit", "-m", "pytest --cov"], ["echo", "bash", "-c", "pytest --cov"],
                        ["env", "PYTEST_ADDOPTS=-k x", "pytest", "--cov"], ["docker", "run", "-e", "PYTEST_ADDOPTS=-k x", "i", "pytest", "--cov"]):
            self.assertTrue(self.ran("pytest --cov", *command), command)
        for script in ("echo pytest --cov", "pytest --cov || true", "pytest --cov; true", "pytest --cov | tail", "pytest --cov &", "pytest --cov 'x", "! pytest --cov",
                       "true || pytest --cov", "exit 0 && pytest --cov", "npm test && pytest --cov", "pytest --cov && npm test", "pytest --cov\ntrue",
                       "if pytest --cov; then true; fi", "export PYTEST_ADDOPTS='-k x' && pytest --cov", "PYTEST_ADDOPTS='-k x' pytest --cov", "(pytest --cov) || true"):
            self.assertTrue(self.ran("pytest --cov", "bash", "-c", script), script)
            self.assertTrue(self.ran("pytest --cov", *self.INSIDE, script), script)
        for command in (["cat", "make", "lint"], ["make", "-n", "make", "lint"], ["make", "lint", "-n"], ["make", "lint", "-v"], ["bash", "-c", "true || make lint"], ["grep", "make", "lint"]):
            self.assertTrue(self.ran("make lint", *command), command)

    def test_lint_on_the_changed_files_names_them_all(self):
        saved, files = "pre-commit run --files <changed files>", ["app/a.py", "app/b.py"]
        self.assertIsNone(self.ran(saved, "uvx", "pre-commit", "run", "--files", "app/a.py", "/mnt/app/app/b.py", files=files))
        self.assertIn("app/b.py", self.ran(saved, "pre-commit", "run", "--files", "app/a.py", files=files))
        files = ["setup.py", "plugins/x/setup.py"]
        self.assertIn("without setup.py", self.ran(saved, "pre-commit", "run", "--files", "plugins/x/setup.py", files=files))
        self.assertIsNone(self.ran(saved, "pre-commit", "run", "--files", *files, files=files))

    def test_lint_on_a_file_of_the_same_name(self):
        every = {"setup.py", "plugins/x/setup.py"}
        for named, changed, fine in ((["setup.py"], ["plugins/x/setup.py"], False), (["/mnt/app/plugins/x/setup.py"], ["setup.py", "plugins/x/setup.py"], False),
                                     (["/mnt/app/plugins/x/setup.py"], ["plugins/x/setup.py"], True), (["/mnt/app/setup.py"], ["setup.py"], True)):
            wrong = evidence.not_run("ruff check <changed files>", ["ruff", "check", *named], changed, known=every)
            self.assertEqual(wrong is None, fine, named)

    def test_lint_that_reads_only_some_kinds_of_files(self):
        files = ["app/a.py", "CHANGELOG.rst", "src/b.jsx"]
        self.assertIsNone(self.ran("ruff check <changed .py files>", "ruff", "check", "app/a.py", files=files))
        self.assertIsNone(self.ran("eslint <changed .js .jsx files>", "npx", "eslint", "src/b.jsx", files=files))
        self.assertIn("app/a.py", self.ran("ruff check <changed .py files>", "ruff", "check", "setup.py", files=files))
        self.assertIn("--exit-zero", self.ran("ruff check <changed .py files>", "ruff", "check", "--exit-zero", "app/a.py", files=files))


class Suites(unittest.TestCase):
    """A repository with two suites: each is a run of its own."""

    def test_each_command_has_its_own_run(self):
        with tempfile.TemporaryDirectory() as root:
            old = "import unittest\n\n\nclass Old(unittest.TestCase):\n    def test_old(self):\n        self.fail()\n"
            t = Ticket(root, before={"more/__init__.py": "", "more/test_more.py": old.replace("self.fail()", "pass"), "tests/test_old.py": old})
            python, unit = " ".join(UNIT[:-1]), t.results["checks"][0]
            one, two = f"{python} discover -s tests -t .", f"{python} discover -s more -t ."
            saved = {"commands": {**t.task["commands"], "unit_tests": {"run": [one, two], "source": "app/shop.py:1"}}}
            first, second = (t.run("unit_tests", [*command.split(), "-v"]) for command in (one, two))
            known = {"failed_before": ["tests/test_old.py::Old::test_old"], "baseline": t.base, "baseline_run": t.before}
            unit.update(run=[first, second], **known)
            self.assertEqual(t.problems(**saved), "")
            out = t.cli("report", t.folder).stdout
            self.assertTrue(f"{one.split('-m')[1]} -v`" in out and f"{two.split('-m')[1]} -v`" in out, out)
            both = t.run("unit_tests", ["bash", "-c", f"{one} -v && {two} -v"])
            for runs, text in (([first], f"did not run `{two}`"), (first, f"did not run `{two}`"), ([both], "could hide a failure"), ([], "names no run"), ([first, "x-1"], "names run x-1")):
                unit["run"] = runs
                self.assertIn(text, t.problems(**saved), runs)
            unit["run"] = [first, second]
            saved["commands"]["unit_tests"]["run"] = f"{one} && {two}"
            self.assertIn("give a list", t.problems(**saved))


class Commits(unittest.TestCase):
    """Tickets of their own, because their code differs."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = os.path.realpath(temp.name)

    # Scenario 4: the evidence is of another commit.
    def test_runs_of_another_commit_or_of_files_that_are_not_committed(self):
        t = Ticket(self.root)
        t.write({"app/shop.py": NEW + "# more\n"})
        dirty = t.run("dirty", UNIT)
        t.git("checkout", "-q", "app/shop.py")
        results = copy.deepcopy(t.results)
        results["checks"][0]["run"] = dirty
        self.assertIn("files that are not in the commit", t.problems(results))
        t.write({"app/shop.py": NEW + "# more\n"})
        results = dict(copy.deepcopy(t.results), head=t.commit("more"))  # only the claimed commit is brought up to date
        for name in ("requirement REQ-01", "check unit_tests", "check lint", "check e2e"):
            self.assertIn(f"{name} rests on", t.problems(results))
        self.assertIn("run it again", t.problems(results))
        self.assertIn("review.json has no review of", t.problems(results))

    def test_an_edit_in_the_second_of_the_commit_is_seen(self):
        t = Ticket(self.root)
        t.write({"app/shop.py": NEW.replace("0.9", "0.7")})
        t.commit("again")
        t.write({"app/shop.py": NEW.replace("0.9", "0.8")})  # as long as before
        time.sleep(1.1)
        self.assertNotEqual(evidence._Files(t.path).tree("-A"), t.git("rev-parse", "HEAD^{tree}"))

    # A finding of the review, from open to verified.
    def test_a_fix_is_verified_by_its_test_on_the_final_commit(self):
        t = Ticket(self.root)
        limit = "tests/test_limit.py::Limit::test_no_negative_price"
        evidence.save_review(t.folder, {"head": t.head, "findings": [Findings.NEW]})

        def where():
            t.save("task.json", t.task)
            r = t.cli("findings", t.folder)
            return r.returncode, r.stdout
        self.assertIn("F-01 OPEN", where()[1])
        evidence.save_review(t.folder, {"findings": [{"id": "F-01", "disposition": "accepted"}]})
        self.assertIn("F-01 ACCEPTED", where()[1])
        self.assertIn("F-01 (major, app/shop.py:2) is accepted and not fixed yet", t.problems())
        t.write({"tests/test_limit.py": "import unittest\nfrom app import shop\n\n\nclass Limit(unittest.TestCase):\n    def test_no_negative_price(self):\n"
                                        "        self.assertEqual(shop.checkout(-5, False), 0)\n"})
        red = t.run("red", UNIT)
        t.write({"app/shop.py": NEW.replace("else total", "else max(total, 0)")})
        fixed = {"id": "F-01", "disposition": "fixed", "commit": t.commit("fix")}
        evidence.save_review(t.folder, {"findings": [fixed]})
        self.assertIn("names no `test`", t.problems())
        evidence.save_review(t.folder, {"findings": [{**fixed, "test": limit}]})
        code, out = where()
        self.assertEqual(code, 1)
        self.assertIn("F-01 FIXED", out)
        self.assertIn(f"lists its test {limit}", out)
        t.run("unit_tests", UNIT)
        self.assertNotIn("F-01", t.problems())
        code, out = where()
        self.assertIn("F-01 VERIFIED", out)
        self.assertIn(f"seen to fail in {red}", out)
        self.assertIn("no review of the final commit", out)  # the fix itself was not reviewed yet
        self.assertEqual(code, 1)
        evidence.save_review(t.folder, {"head": t.git("rev-parse", "HEAD"), "findings": []})
        self.assertEqual((where()[0], where()[1].splitlines()[-1]), (0, "COMPLETE: every finding is settled"))
        # A later commit that breaks it again, before and after the tests ran on it.
        t.write({"app/shop.py": NEW})
        t.commit("undo")
        self.assertIn("F-01 FIXED", where()[1])
        t.run("unit_tests", UNIT)
        self.assertIn(f"its test {limit} failed in", t.problems())
        self.assertIn("F-01 FIXED, WAIVED", evidence.progress(t.folder, {**t.task, "waivers": [
            {"check": "F-01", "plan_version": 1, "reason": "developer: goes in the next change"}]})[0][0])

    def test_a_baseline_that_already_had_the_change(self):
        t = Ticket(self.root)
        t.results["requirements"][0]["baseline_run"] = t.unit
        self.assertIn("already had the change in app/shop.py", t.problems())
        del t.results["requirements"][0]["baseline_run"]
        self.assertIn("no usable baseline_run", t.problems())

    def test_a_test_that_changed_after_it_failed_is_run_again_on_the_old_code(self):
        t = Ticket(self.root)
        t.write({"tests/test_price.py": GOOD.replace("shop.checkout(100, True), 90", "round(shop.checkout(100, True)), 90")})
        head = t.commit("test")
        t.results["head"] = t.results["checks"][2]["head"] = head
        evidence.save_review(t.folder, {"head": head, "findings": []})
        t.unit, t.lint = t.run("unit_tests", UNIT), t.run("lint", ["git", "diff", "--check", "HEAD~1"])
        t.results["requirements"][0]["run"] = t.results["checks"][0]["run"] = t.unit
        t.results["checks"][1]["run"] = t.lint
        t.results["checks"][3]["run"] = evidence.record(t.folder, "e2e", log=os.path.join(t.folder, "e2e-run.log"))["id"]
        self.assertIn("changed after baseline before-1", t.problems())
        old = os.path.join(self.root, "old")
        t.git("worktree", "add", "-q", "--detach", old, t.base)
        subprocess.run(["git", "-C", old, "checkout", "-q", head, "--", "tests"], check=True)
        out = t.cli("run", t.folder, "before", "--at", old, "--", *UNIT, cwd=old).stdout
        self.assertIn("run before-2: exit 1", out)
        t.results["requirements"][0]["baseline_run"] = "before-2"
        self.assertEqual(t.problems(), "")

    def test_a_test_that_could_not_run_without_the_change_is_not_a_failure_of_the_behaviour(self):
        test = "import unittest\nfrom app.member import cut\n\n\nclass Cut(unittest.TestCase):\n    def test_cut(self):\n        self.assertEqual(cut(100), 90)\n"
        t = Ticket(self.root, before={"app/member.py": ""}, tests={"tests/test_price.py": GOOD, "tests/test_cut.py": test})
        # The change adds the function in a second commit, so that the suite passes on it.
        t.write({"app/member.py": "def cut(total):\n    return total * 0.9\n"})
        t.commit("cut")
        run = t.run("unit_tests", UNIT)
        proof = evidence._Proof(t.folder, t.task)
        entry = {"id": "REQ-01", "test": "tests/test_cut.py::Cut::test_cut", "run": run, "baseline_run": t.before}
        self.assertIn("stopped on an error without the change", proof.requirement(entry)[1])
        status, wrong = proof.requirement({**entry, "baseline_note": "the function is new, so it cannot be imported"})
        self.assertEqual((status, wrong), ("PASS, but the test could not run without the change", None))

    def test_a_test_of_the_same_name_in_another_class_is_another_test(self):
        mocked = GOOD[GOOD.index("        with mock"):]
        test = GOOD[:GOOD.index("class Price")] + "class A(unittest.TestCase):\n    def test_price(self):\n" + mocked + \
            "\n\nclass B(unittest.TestCase):\n    def test_price(self):\n        self.assertEqual(shop.checkout(100, True), 90)\n"
        t = Ticket(self.root, tests={"tests/test_price.py": test})
        for name, text in (("A", "also passes without the change"), ("B", "")):
            t.results["requirements"][0]["test"] = f"tests/test_price.py::{name}::test_price"
            self.assertIn(text, t.problems())
        self.assertEqual(t.problems(), "")

    def test_a_fix_comes_after_the_finding(self):
        t = Ticket(self.root)
        evidence.save_review(t.folder, {"head": t.head, "findings": [Findings.NEW]})
        fixed = {"id": "F-01", "disposition": "fixed", "commit": t.head, "no_test": "a comment, which no test can see"}
        evidence.save_review(t.folder, {"findings": [fixed]})
        self.assertIn("is not a commit of this change made after", t.problems())
        t.write({"app/shop.py": NEW + "# fixed\n"})
        evidence.save_review(t.folder, {"findings": [{**fixed, "commit": t.commit("fix")}]})
        self.assertNotIn("F-01", t.problems())

    def test_a_new_failure_does_not_hide_behind_old_ones(self):
        old = "import unittest\nfrom app import shop\n\n\nclass Old(unittest.TestCase):\n    def test_old(self):\n        self.fail()\n\n" \
              "    def test_nobody_pays_less_than_total(self):\n        self.assertEqual(shop.price(100, True), 100)\n"
        t = Ticket(self.root, before={"tests/test_old.py": old})
        unit = t.results["checks"][0]
        self.assertIn("check unit_tests says PASS", t.problems())
        known = "tests/test_old.py::Old::test_old"
        unit.update(failed_before=[known], baseline=t.base, baseline_run=t.before)
        self.assertIn("test_nobody_pays_less_than_total failed in unit_tests-1, which failed_before does not name", t.problems())
        unit["failed_before"].append("tests/test_old.py::Old::test_nobody_pays_less_than_total")
        self.assertIn("test_nobody_pays_less_than_total did not fail in baseline before-1", t.problems())

    def test_many_old_failures_are_compared_quickly(self):
        """The hook has 60 seconds, and listing the platform's files takes a while."""
        t = Ticket(self.root)
        proof, names = evidence._Proof(t.folder, t.task), [f"tests/test_price.py::Price::test_{n}" for n in range(40)]
        with mock.patch.object(evidence, "_git", wraps=evidence._git) as git:
            proof._new_failures({"failed_before": names}, {"id": "x", "exit": 1, "command": ["pytest"], "cwd": "/"}, "\n".join("FAILED " + n for n in names))
        self.assertLess(git.call_count, 5)

    def test_two_test_files_of_the_same_name(self):
        """The one that ran is the root's; the one that is claimed is the app's."""
        test = GOOD.replace("Price(", "Same(")
        t = Ticket(self.root, tests={"tests/test_price.py": test, "app/tests/__init__.py": "", "app/tests/test_price.py": test})
        t.results["requirements"][0].update(test="app/tests/test_price.py::Same::test_a_member_pays_less",
                                            run=t.run("part", [*UNIT, "tests.test_price"]))
        self.assertIn("is not in the log", t.problems())

    def test_a_failure_without_its_reason_is_no_proof(self):
        t = Ticket(self.root)
        t.git("stash", "-q") if t.git("status", "--porcelain") else None
        with open(os.path.join(t.folder, "runs", t.before + ".log"), "w") as f:
            f.write(f"$ pytest\nFAILED {MEMBER}\n")
        with open(os.path.join(t.folder, "runs", t.before + ".json")) as f:
            record = json.load(f)
        with open(os.path.join(t.folder, "runs", t.before + ".log")) as f:
            record["sha256"] = check_task.sha256(f.read())
        evidence._write(os.path.join(t.folder, "runs", t.before + ".json"), record)
        self.assertIn("does not say why", t.problems())

    def test_a_failure_whose_exit_code_was_lost(self):
        t = Ticket(self.root, code=NEW.replace("total * 0.9 if member else total", "total * 0.9"))
        t.results["checks"][0]["run"] = t.run("unit_tests", ["sh", "-c", f"'{sys.executable}' -B -m unittest -v; true"])
        with open(os.path.join(t.folder, "runs", "unit_tests-2.json")) as f:
            self.assertEqual(json.load(f)["exit"], 0)
        self.assertIn("check unit_tests says PASS, and unit_tests-2 failed", t.problems())

    def test_what_it_cannot_see(self):
        """A test that fails without the change and still proves nothing: it repeats the code. That is for the review and for people."""
        code = OLD.replace("return total\n", "return cut(total)\n", 1) + "\n\ndef cut(total):\n    return total * 9\n"
        test = "import unittest\nfrom unittest import mock\nfrom app import shop\n\n\nclass Price(unittest.TestCase):\n    def test_a_member_pays_less(self):\n" \
               "        with mock.patch.object(shop, 'cut', return_value=90, create=True):\n            self.assertEqual(shop.price(100, True), 90)\n"
        t = Ticket(self.root, code=code, tests={"tests/test_price.py": test})
        self.assertEqual(t.problems(), "")

    def test_a_command_that_would_test_other_files_is_not_recorded(self):
        t = Ticket(self.root)
        r = t.cli("run", t.folder, "unit_tests", "--", *UNIT, cwd=self.root)
        self.assertEqual(r.returncode, 1)
        self.assertIn("would test other files", r.stdout)
        r = t.cli("run", t.folder, "unit_tests", "--at", self.root, "--", *UNIT)
        self.assertIn("not a checkout of the ticket's repository", r.stdout)
        self.assertEqual(t.git("status", "--porcelain"), "")


class Findings(Case):
    NEW = {"source": "code review", "file": "app/shop.py:2", "severity": "major", "finding": "a member of another site pays less too"}

    def setUp(self):
        super().setUp()
        self.addCleanup(evidence._write, os.path.join(self.ticket.folder, "review.json"), evidence.load_review(self.ticket.folder))

    def keep(self, change):
        return self.ticket.cli("review", self.ticket.folder, text=json.dumps(change))

    def test_a_finding_stays_until_it_is_settled_and_after(self):
        self.assertIn("F-01 open", self.keep({"head": self.ticket.head, "findings": [self.NEW]}).stdout)
        self.keep({"head": self.ticket.head, "findings": []})  # a second review that does not mention it
        self.refused("finding F-01 (major, app/shop.py:2) is open")
        for change, text in (({"disposition": "fixed", "commit": self.ticket.base}, "is not a commit of this change made after"),
                             ({"disposition": "rejected", "reason": "no"}, "rejected without a reason"),
                             ({"disposition": "rejected", "reason": "membership is per site", "evidence": "I looked"}, "rejected without evidence"),
                             ({"disposition": "rejected", "evidence": "app/shop.py:900"}, "rejected without evidence"),
                             ({"disposition": "left"}, "unless the developer waives F-01")):
            self.assertEqual(self.keep({"findings": [{"id": "F-01", **change}]}).returncode, 0)
            self.refused(text)
        self.keep({"findings": [{"id": "F-01", "disposition": "rejected", "evidence": "app/shop.py:6 passes the site's member"}]})
        self.assertEqual(self.ticket.problems(self.results), "")
        out = self.ticket.cli("report", self.ticket.folder).stdout
        self.assertIn("| F-01 a member of another site pays less too | app/shop.py:2 | major | REJECTED | membership is per site; app/shop.py:6", out)

    def test_saying_what_became_of_a_finding_is_not_a_review(self):
        self.keep({"head": self.ticket.head, "findings": [self.NEW]})
        before = evidence.load_review(self.ticket.folder)
        r = self.keep({"head": "abc", "findings": [{"id": "F-01", "disposition": "fixed", "commit": "abc"}]})
        self.assertEqual((r.returncode, evidence.load_review(self.ticket.folder)), (1, before))
        self.assertIn("leave head out", r.stdout)
        self.assertEqual(self.keep({"head": "abc", "findings": [{"id": "F-01", "disposition": "left"}, self.NEW]}).returncode, 0)

    def test_a_duplicate_stands_for_the_one_that_stays(self):
        self.keep({"head": self.ticket.head, "findings": [self.NEW, self.NEW, self.NEW]})
        for name, of in (("F-02", "F-02"), ("F-02", "F-09"), ("F-02", None)):
            self.assertEqual(self.keep({"findings": [{"id": name, "disposition": "duplicate", "duplicate_of": of}]}).returncode, 1, of)
        self.assertEqual(self.keep({"findings": [{"id": "F-02", "disposition": "duplicate", "duplicate_of": "F-01"}]}).returncode, 0)
        for name, of in (("F-03", "F-02"), ("F-01", "F-03")):  # a chain, also from the other end
            self.assertEqual(self.keep({"findings": [{"id": name, "disposition": "duplicate", "duplicate_of": of}]}).returncode, 1, of)
        found = self.ticket.problems(self.results)
        self.assertIn("F-01", found)
        self.assertNotIn("F-02", found)

    def test_a_fix_that_an_older_version_saved_is_pushed_but_not_verified(self):
        old = {"id": "F-01", **self.NEW, "head": self.ticket.base, "disposition": "fixed", "commit": self.ticket.head}
        evidence._write(os.path.join(self.ticket.folder, "review.json"), {"reviews": [{"head": self.ticket.head}], "findings": [old]})
        self.assertEqual(self.ticket.problems(self.results), "")
        lines, settled = evidence.progress(self.ticket.folder, self.ticket.task)
        self.assertIn("F-01 FIXED", lines[0])
        self.assertFalse(settled)

    def test_a_finding_about_the_pull_requests_text_is_fixed_without_a_commit(self):
        self.keep({"head": self.ticket.head, "findings": [{**self.NEW, "file": "PR text, Not checked"}]})
        self.keep({"findings": [{"id": "F-01", "disposition": "fixed"}]})
        self.refused("is fixed without a reason")
        self.keep({"findings": [{"id": "F-01", "disposition": "fixed", "reason": "the section now names the migration"}]})
        self.assertEqual(self.ticket.problems(self.results), "")

    def test_a_code_file_that_is_called_pr_is_not_the_text(self):
        for n, name in enumerate(("pr/views.py:10", "pr.py", "pr-tools/a.py:3"), 1):
            self.keep({"head": self.ticket.head, "findings": [{**self.NEW, "file": name}]})
            self.keep({"findings": [{"id": f"F-{n:02}", "disposition": "fixed", "reason": "corrected the check there"}]})
            self.refused(f"F-{n:02} (major, {name}) is fixed, and None is not a commit")

    def test_a_finding_is_rejected_with_the_platforms_code_or_the_developers_yes(self):
        self.keep({"head": self.ticket.head, "findings": [self.NEW]})
        platform = os.path.join(self.temp, "views.py")
        with open(platform, "w") as f:
            f.write("a\nb\n")
        reject = {"id": "F-01", "disposition": "rejected", "reason": "the platform asks for a login"}
        for line, problem in ((2, ""), (3, "rejected without evidence")):
            self.keep({"findings": [{**reject, "evidence": f"{platform}:{line}"}]})
            self.assertIn(problem, self.ticket.problems(self.results))
        self.refused("rejected without evidence", waivers=[])
        waiver = {"check": "F-01", "plan_version": 1, "reason": "developer: the platform's decorator stops it"}
        self.assertEqual(self.ticket.problems(self.results, waivers=[waiver]), "")

    def test_what_was_found_cannot_be_rewritten(self):
        self.keep({"head": self.ticket.head, "findings": [self.NEW]})
        for change in ({"id": "F-01", "severity": "minor"}, {"id": "F-01", "finding": "nothing"}, {"id": "F-09", "disposition": "fixed"},
                       {"id": "F-01", "disposition": "ignored"}, {"finding": "no file"}):
            self.assertEqual(self.keep({"head": self.ticket.head, "findings": [change]}).returncode, 1, change)
        self.assertEqual([(f["severity"], f["disposition"]) for f in evidence.load_review(self.ticket.folder)["findings"]], [("major", "open")])

    def test_a_minor_one_may_be_left_with_a_reason(self):
        self.keep({"head": self.ticket.head, "findings": [{**self.NEW, "severity": "minor"}]})
        self.keep({"findings": [{"id": "F-01", "disposition": "left", "reason": "a name, for another change"}]})
        self.assertEqual(self.ticket.problems(self.results), "")


class Logs(unittest.TestCase):
    TEST = "tests/a/test_x.py::C::test_y"

    def test_one_test_in_each_kind_of_log(self):
        for log, expected in (("PASSED ../../mnt/app/tests/a/test_x.py::C::test_y", "passed"),
                              ("tests/a/test_x.py::C::test_y PASSED        [ 50%]", "passed"),
                              ("\x1b[32mPASSED\x1b[0m tests/a/test_x.py::C::test_y", "passed"),
                              ("PASSED tests/a/test_x.py::C::test_y[1]\nFAILED tests/a/test_x.py::C::test_y[2] - assert 1 == 2", "failed"),
                              ("FAILED tests/a/test_x.py::C::test_y - ImportError: cannot import name 'z'", "error"),
                              ("tests/a/test_x.py::C::test_y FAILED [ 9%]\n1 failed in 0.1s\nFAILED tests/a/test_x.py::C::test_y - ImportError: z", "error"),
                              ("ERROR ../mnt/app/tests/a/test_x.py", "error"), ("ERROR tests/a/test_x.py - ImportError: z", "error"),
                              ("SKIPPED tests/a/test_x.py::C::test_y", "skipped"), ("PASSED tests/a/test_x.py::C::test_yes", None),
                              ("PASSED tests/a/test_other.py::C::test_y", None), ("1 passed in 0.1s", None),
                              ("test_y (a.test_x.C.test_y) ... ok", "passed"), ("test_y (a.test_x.C)\nWhat it does. ... FAIL", "failed"),
                              ("test_y (a.test_other.C.test_y) ... ok", None), ("test_y (a.test_x.D.test_y) ... ok", None),
                              ("test_y (tests.b.test_x.C.test_y) ... ok", None), ("PASSED tests/b/test_x.py::C::test_y", None),
                              ("PASSED a/test_x.py::C::test_y", "passed")):
            self.assertEqual(evidence.outcome(log, self.TEST), expected, log)
        title = "src/Page.test.jsx::Page::shows the date (UTC)"
        for mark, expected in (("✓", "passed"), ("✕", "failed"), ("○", "skipped")):
            self.assertEqual(evidence.outcome(f"PASS src/Page.test.jsx\n  Page\n    {mark} shows the date (UTC) (12 ms)", title), expected)

    def test_a_failure_whose_reason_was_cut_off(self):
        """pytest leaves the reason out of a line that is wider than the terminal."""
        cut = "FAILED tests/a/test_x.py::C::test_y"
        section = "=== FAILURES ===\n____ C.test_y ____\n\n    def test_y(self):\n>       {0}\nE       {1}: z\n\ntests/a/test_x.py:3: {1}\n=== short test summary info ===\n"
        for log, expected in ((section.format("from a import z", "ImportError") + cut, "error"), (section.format("a.z()", "KeyError") + cut, "failed"),
                              ("____ C.test_y ____\ntests/a/test_x.py:3: in test_y\nE   assert 1 == 2\n=== short ===\n" + cut, "failed"),
                              ("____ C.test_y ____\ntests/a/test_x.py:3: in test_y\nE   NameError: z\n=== short ===\n" + cut + " - NameErr...", "error"),
                              (section.format("z", "NameError").replace("C.test_y", "C.test_other") + cut, "unclear"), (cut, "unclear"), (cut + " - Imp...", "unclear"),
                              (cut + " - AssertionError: a long...", "failed"), ("tests/a/test_x.py::C::test_y FAILED [ 9%]", "unclear")):
            self.assertEqual(evidence.outcome(log, self.TEST), expected, log)

    def test_long_names_with_short_dividers(self):
        """pytest prints `_ name _` when the name fills the line, and `_ _ _ _` between the frames of one traceback."""
        log = "=== FAILURES ===\n_ C.test_y _\n\n>       load()\n\ntests/a/test_x.py:9: \n_ _ _ _ _ _ _ _\n\n>       import z\nE       ImportError: no z\n\n" \
              "app/z.py:3: ImportError\n_ C.test_other _\nE       assert 1 == 2\n\ntests/a/test_x.py:5: AssertionError\n=== short test summary info ===\n" \
              "FAILED tests/a/test_x.py::C::test_y\nFAILED tests/a/test_x.py::C::test_other"
        self.assertEqual(evidence.outcome(log, self.TEST), "error")
        self.assertEqual(evidence.outcome(log, "tests/a/test_x.py::C::test_other"), "failed")

    def test_two_tests_of_one_name_in_two_files(self):
        def section(folder, line, kind):
            return f"___ C.test_y ___\n>   x\nE   {line}\n\ntests/{folder}/test_x.py:3: {kind}\n"
        log = "=== FAILURES ===\n" + section("b", "assert 1 == 2", "AssertionError") + section("a", "ImportError: z", "ImportError") + \
            "=== short ===\nFAILED tests/b/test_x.py::C::test_y\nFAILED tests/a/test_x.py::C::test_y"
        self.assertEqual([evidence.outcome(log, f"tests/{folder}/test_x.py::C::test_y") for folder in "ab"], ["error", "failed"])

    def test_a_path_that_fits_two_files_shows_neither_without_its_folder(self):
        log, known = "PASS src/App.test.jsx\n  App\n    ✓ renders (3 ms)\n", {"web/src/App.test.jsx", "admin/src/App.test.jsx"}
        for folder, expected in (("", (None, None)), ("/w/admin", (None, "passed")), ("/w/app", (None, None))):
            self.assertEqual(tuple(evidence.outcome(log, f"{one}/src/App.test.jsx::App::renders", known, folder) for one in ("web", "admin")), expected)

    def test_what_is_logged_after_a_result_is_not_the_result(self):
        log = "test_a (t.C.test_a) ... ok\nERROR:root:cannot reach cache\ntest_b (t.C.test_b) ... ok\n"
        self.assertEqual(evidence.outcome(log, "t.py::C::test_a"), "passed")

    def test_a_crash_in_an_async_set_up(self):
        log = "ERROR: test_a (t.C.test_a)\n-----\nTraceback (most recent call last):\n  File \"t.py\", line 3, in asyncSetUp\n    {}['x']\nKeyError: 'x'\n\n----------\nRan 1 test in 0.1s\n"
        self.assertEqual(evidence.outcome(log, "t.py::C::test_a"), "error")

    def test_unittest_as_it_really_prints(self):
        code = "import sys, unittest\n\n\nclass C(unittest.TestCase):\n" + "".join(f"    def test_{name}(self):\n{body}\n" for name, body in (
            ("prints", "        print('a warning', file=sys.stderr)"), ("prints_and_fails", "        print('ok', file=sys.stderr)\n        self.fail()"),
            ("sub", "        for i in range(2):\n            with self.subTest(i=i):\n                self.assertEqual(i, 0)"), ("key", "        {}['price']"),
            ("gone", "        from os import nothing_here"), ("fine", "        pass"), ("skips", "        self.skipTest('no')")))
        code += "\n\nclass D(unittest.TestCase):\n    def setUp(self):\n        {}['x']\n\n    def test_key(self):\n        pass\n"
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "test_x.py"), "w") as f:
                f.write(code)
            log = subprocess.run(UNIT, cwd=d, capture_output=True, text=True).stderr
        for name, expected in (("C::test_prints", "passed"), ("C::test_prints_and_fails", "failed"), ("C::test_sub", "failed"), ("C::test_key", "failed"),
                               ("C::test_gone", "error"), ("C::test_fine", "passed"), ("C::test_skips", "skipped"), ("D::test_key", "error"), ("D::test_fine", None)):
            self.assertEqual(evidence.outcome(log, "test_x.py::" + name), expected, name + log)

    JEST = """FAIL src/Price.test.jsx
  ● Test suite failed to run

    Cannot find module './Price' from 'src/Price.test.jsx'

PASS src/Other.test.jsx
  Other
    ✓ saves (3 ms)
FAIL src/Page.test.jsx (5.1 s)
  ● Console

    console.error
  Page
    ✕ saves (3 ms)
    ✓ loads (1 ms)

  ● Page › saves

    expect(received).toBe(expected)

Summary of all failing tests
FAIL src/Page.test.jsx (5.1 s)
  ● Page › saves

Tests:       1 failed, 2 passed, 3 total
"""

    def test_jest(self):
        for test, expected in (("src/Price.test.jsx::Price::saves", "error"), ("src/Other.test.jsx::Other::saves", "passed"),
                               ("src/Page.test.jsx::Page::saves", "failed"), ("src/Page.test.jsx::Page::loads", "passed"), ("src/Gone.test.jsx::Page::loads", None)):
            self.assertEqual(evidence.outcome(self.JEST, test), expected, test)
        self.assertEqual(evidence.failures(self.JEST), ["src/Price.test.jsx::Test suite failed to run", "src/Page.test.jsx::Page::saves"])

    def test_the_same_name_in_another_folder_is_another_file(self):
        name = "app/tests/test_api.py"
        for seen, known, expected in ((name, (), True), ("/mnt/x/app/tests/test_api.py", (), True), ("../../mnt/x/" + name, (), True), ("./" + name, (), True),
                                      ("tests/test_api.py", (), True), ("tests/test_api.py", {"tests/test_api.py", name}, False),
                                      ("plugins/app/tests/test_api.py", (), False), ("test_apis.py", (), False), ("", (), False)):
            self.assertEqual(evidence._same_file(seen, name, known), expected, seen)
        log = "PASSED tests/test_api.py::test_y"
        self.assertIsNone(evidence.outcome(log, name + "::test_y", {"tests/test_api.py"}))
        self.assertEqual(evidence.outcome(log, name + "::test_y"), "passed")

    def test_a_title_that_two_tests_share_shows_neither(self):
        self.assertIsNone(evidence.outcome("FAIL src/P.test.jsx\n A\n  ✓ saves\n B\n  ✕ saves", "src/P.test.jsx::A::saves"))

    def test_the_names_of_what_failed(self):
        log = "FAIL: test_y (tests.a.test_x.C.test_y)\nERROR: test_y (tests.a.test_x.D)\nFAILED tests/a/test_x.py::E::test_y - assert"
        self.assertEqual([[evidence._same_test(one, f"tests/a/test_x.py::{c}::test_y") for one in evidence.failures(log)] for c in "CDE"],
                         [[False, True, False], [False, False, True], [True, False, False]])

    def test_which_files_are_tests(self):
        for name in ("tests/a.py", "app/tests/data.json", "app/test_x.py", "app/tests.py", "conftest.py", "src/A.test.jsx", "src/__snapshots__/A.test.jsx.snap"):
            self.assertTrue(evidence.TEST_FILE.search(name), name)
        for name in ("app/shop.py", "app/latest/x.py", "app/contest.py", "src/A.jsx", "app/testing.py", "setup.cfg"):
            self.assertFalse(evidence.TEST_FILE.search(name), name)

    def test_a_summary_with_a_failure(self):
        for log in ("1 failed, 929 passed in 60.1s", "===== 2 passed, 1 error in 3.10s =====", "FAILED (failures=1)", "Tests:       1 failed, 3 passed, 4 total",
                    "ℹ fail 1", "3 passed, 1 failed, 2 warnings in 61.00s (0:01:01)"):
            self.assertTrue(evidence.SOME_FAILED.search(log), log)
        for log in ("930 passed, 2 xfailed in 60.1s", "OK", "Tests:       3 passed, 3 total", "ℹ fail 0", "0 failed", "ERROR    root:shop.py:3 expected"):
            self.assertFalse(evidence.SOME_FAILED.search(log), log)


if __name__ == "__main__":
    unittest.main()
