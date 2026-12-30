"""python3 skills/e2e/test_run.py   (no Docker, Tutor or browser needed: their commands are faked)"""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import run

CLEAN = {"cms": "LEFT in Studio: libraries 0\n", "lms": "LEFT courses 0 users 0\n"}


class Fake:
    """Answers the commands of a run, and remembers them."""

    def __init__(self, **answers):
        self.calls, self.up = [], set(answers.pop("up", ()))
        self.answers = {"checks": (0, "E2E PASS REQ-01 x\nnoise\nE2E RESULT 1 passed"), "sha": None, "cleanup": CLEAN, "user": "USER 1", **answers}

    def sh(self, *command, **kwargs):
        command = [str(c) for c in command]
        self.calls.append((command, kwargs))
        text, code = "", 0
        if command[:2] == ["docker", "ps"]:
            text = "\n".join(self.up)
        elif command[:3] == ["tutor", "config", "printvalue"]:
            text = "host.test"
        elif command[:3] == ["tutor", "dev", "run"]:
            self.up.add(command[command.index("--name") + 1])
        elif command[:2] == ["docker", "stop"]:
            self.up -= set(command[4:])
        elif command[0] == "node":
            if isinstance(self.answers["checks"], BaseException):
                raise self.answers["checks"]
            code, text = self.answers["checks"]
        elif "-w" in command:
            text = self.answers["sha"] or run.hashlib.sha256(b"code").hexdigest()
        elif "manage.py" in command[-1]:
            service = command[-1].split()[-2]
            text = self.answers["cleanup"][service] if "Deletes only what one run made" in kwargs["input"] else self.answers["user"]
        return SimpleNamespace(returncode=code, stdout=text)

    def ran(self, *start):
        return [c for c, _ in self.calls if c[: len(start)] == list(start)]


class TestRun(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()
        self.tree = self.folder / "plugin"
        (self.tree / "app/core").mkdir(parents=True)
        for file in ("app/__init__.py", "app/core/__init__.py"):
            (self.tree / file).touch()
        (self.tree / "app/core/x.py").write_text("code")
        self.checks = self.folder / "e2e-checks.cjs"
        self.checks.touch()

    def go(self, fake, *extra):
        out = io.StringIO()
        with mock.patch.multiple(run, sh=fake.sh, answers=lambda url: True, port_used=lambda port: False), \
             mock.patch.object(run.subprocess, "Popen"), mock.patch.object(run.time, "sleep"), \
             mock.patch.object(run.secrets, "token_hex", return_value="thepassword"), contextlib.redirect_stdout(out):
            code = run.main([str(self.tree), str(self.checks), "--proof", "app/core/x.py", "--staff", "staff", "--user", "learner", *extra])
        return code, out.getvalue()

    def test_a_run_that_passes_prints_only_results_and_leaves_nothing(self):
        fake = Fake()
        code, out = self.go(fake)
        self.assertEqual(code, 0, out)
        self.assertIn("E2E PASS REQ-01", out)
        self.assertNotIn("noise", out)
        self.assertIn("noise", (self.folder / "e2e-run.log").read_text())
        self.assertEqual(fake.up, set())

    def test_the_servers_and_the_checks_get_the_same_run_and_organization(self):
        fake = Fake()
        self.go(fake)
        for start in fake.ran("tutor", "dev", "run"):
            org = next(x for x in start if x.startswith("E2E_ORG="))[8:]
            users = next(x for x in start if x.startswith("E2E_USERS="))[10:]
            self.assertEqual(users, f"e2e-staff-{org[3:]},e2e-learner-{org[3:]}")
        env = next(k["env"] for c, k in fake.calls if c[0] == "node")
        self.assertEqual((env["E2E_ORG"], env["E2E_RUN"], env["E2E_SHOW"]), (org, org[3:], "1"))

    def test_a_failed_check_fails_the_run_and_still_cleans_up(self):
        fake = Fake(checks=(1, "E2E FAIL REQ-01 x"))
        self.assertEqual(self.go(fake)[0], 1)
        self.assertEqual(fake.up, set())

    def test_whatever_stops_the_run_it_cleans_up(self):
        fake = Fake(checks=run.subprocess.TimeoutExpired("node", 900))
        self.assertEqual(self.go(fake)[0], 2)
        self.assertEqual(fake.up, set())
        fake = Fake(checks=KeyboardInterrupt())
        with self.assertRaises(KeyboardInterrupt):
            self.go(fake)
        self.assertEqual(fake.up, set())

    def test_servers_that_run_other_code_are_never_checked(self):
        fake = Fake(sha="0" * 64)
        code, out = self.go(fake)
        self.assertEqual(code, 2)
        self.assertIn("does not run the worktree's app/core/x.py", out)
        self.assertEqual((fake.ran("node"), fake.up), ([], set()))

    def test_code_under_src_is_imported_by_its_own_name(self):
        (self.tree / "src").mkdir()
        (self.tree / "app").rename(self.tree / "src/app")
        fake = Fake()
        self.assertEqual(self.go(fake, "--proof", "src/app/core/x.py")[0], 0)
        self.assertEqual([c[-2:] for c in fake.ran("docker", "exec", "-w")], [["app", "core/x.py"]] * 2)

    def test_another_run_is_left_alone(self):
        fake = Fake(up={"e2e-lms"})
        code, out = self.go(fake)
        self.assertEqual(code, 2)
        self.assertIn("another run", out)
        self.assertEqual((fake.up, fake.ran("tutor"), fake.ran("docker", "exec")), ({"e2e-lms"}, [], []))

    def test_what_is_left_behind_fails_a_run_that_passed(self):
        for lms in ("LEFT courses 1 users 0", "FAILED users X\nLEFT courses 0", "Traceback: no counts"):
            code, out = self.go(Fake(cleanup={**CLEAN, "lms": lms}))
            self.assertEqual(code, 1, lms)
            self.assertIn(lms.split("\n", maxsplit=1)[0][:20], out)

    def test_the_password_is_in_no_command_and_no_output(self):
        fake = Fake(checks=(1, "E2E FAIL thepassword"))
        _, out = self.go(fake)
        self.assertNotIn("thepassword", out + (self.folder / "e2e-run.log").read_text() + str([c for c, _ in fake.calls]))

    def test_keep_leaves_all_of_it_and_clean_removes_it(self):
        fake = Fake()
        code, out = self.go(fake, "--keep")
        self.assertEqual((code, fake.up), (0, {"e2e-lms", "e2e-cms"}))
        self.assertIn("--clean", out)
        with mock.patch.multiple(run, sh=fake.sh), mock.patch.object(run.time, "sleep"), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(run.main(["--clean"]), 0)
        self.assertEqual(fake.up, set())


if __name__ == "__main__":
    unittest.main()
