"""Run: python3 test_sandbox.py"""

import contextlib
import io
import os
import subprocess
import tempfile
import unittest
from unittest import mock

import sandbox


class TestCommand(unittest.TestCase):
    def command(self, network=False):
        return sandbox.docker_command("/w/tree", "/w/repo/.git", "python:3.12", network, "pytest -q")

    def test_only_the_worktree_and_its_own_home_can_be_written(self):
        args = self.command()
        mounts = [args[i + 1] for i, arg in enumerate(args) if arg == "-v"]
        writable = [m for m in mounts if not m.endswith(":ro")]
        self.assertEqual(len(writable), 2)
        self.assertEqual(writable[0], "/w/tree:/w/tree")
        self.assertRegex(writable[1], r"^ticket-sandbox-\w+-python-3.12:/sandbox$")
        self.assertEqual([m for m in mounts if m.endswith(":ro")],
                         ["/w/tree/.git:/w/tree/.git:ro", "/w/repo/.git:/w/repo/.git:ro"])

    def test_the_network_is_off_unless_asked(self):
        args = self.command()
        self.assertEqual(args[args.index("--network") + 1], "none")
        self.assertNotIn("--network", self.command(network=True))

    def test_an_image_is_never_downloaded(self):
        args = self.command()
        self.assertEqual(args[args.index("--pull") + 1], "never")

    def test_the_container_has_no_extra_rights(self):
        args = self.command()
        self.assertEqual(args[args.index("--cap-drop") + 1], "ALL")
        self.assertEqual(args[args.index("--security-opt") + 1], "no-new-privileges")
        for option in ("--privileged", "--cap-add", "--mount", "--device", "--env-file", "--pid", "--ipc"):
            self.assertNotIn(option, args)

    def test_no_variable_of_this_machine_is_passed_on(self):
        args = self.command()
        self.assertTrue(all("=" in args[i + 1] for i, arg in enumerate(args) if arg == "-e"))


class TestMain(unittest.TestCase):
    """The whole script with a real checkout, and everything it would give to Docker caught."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.top = os.path.realpath(temp.name)
        self.repo, self.tree = os.path.join(self.top, "repo"), os.path.join(self.top, "tree")
        os.makedirs(self.repo)
        self.git(self.repo, "init", "-q")
        self.git(self.repo, "commit", "-q", "--allow-empty", "-m", "x")
        self.git(self.repo, "worktree", "add", "-q", self.tree)
        self.started, self.during, self.code, self.real = [], lambda: None, 0, subprocess.run

    def git(self, path, *args):
        subprocess.run(["git", "-C", path, "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args], check=True, capture_output=True)

    def fake(self, args, **options):
        if args[0] != "docker":
            return self.real(args, **options)
        if args[1] == "run":
            self.started.append(args)
            self.during()
            return subprocess.CompletedProcess(args, self.code)
        return subprocess.CompletedProcess(args, 0, "", "")

    def main(self, *args):
        out = io.StringIO()
        with mock.patch.object(sandbox.subprocess, "run", self.fake), contextlib.redirect_stdout(out):
            code = sandbox.main(list(args))
        return code, out.getvalue()

    def test_the_command_runs_without_a_network_and_gives_its_exit_code(self):
        self.code = 7
        self.assertEqual(self.main(self.tree, "--image", "x", "--", "make", "test")[0], 7)
        args = self.started[0]
        self.assertEqual(args[args.index("--network") + 1], "none")
        self.assertTrue(args[-1].endswith("make test"))
        self.assertIn(f"{self.repo}/.git:{self.repo}/.git:ro", args)
        self.main(self.tree, "--image", "x", "--network", "--", "make")
        self.assertNotIn("--network", self.started[1])

    def test_what_is_not_the_top_of_a_checkout_is_refused(self):
        inside = os.path.join(self.tree, "src")
        os.makedirs(inside)
        for folder in (self.top, inside):
            code, out = self.main(folder, "--image", "x", "--", "true")
            self.assertEqual(code, 2)
            self.assertIn("is not the top folder", out)
        self.assertEqual(self.main(self.tree, "--", "true")[0], 2)
        self.assertEqual(self.main(self.tree)[0], 2)
        self.assertEqual(self.started, [])

    def test_a_repository_left_in_the_worktree_stops_the_run(self):
        inside = os.path.join(self.tree, "vendor", "lib")

        def plant():
            os.makedirs(inside)
            self.git(inside, "init", "-q")
        self.during = plant
        code, out = self.main(self.tree, "--image", "x", "--", "true")
        self.assertEqual(code, 3)
        self.assertIn(os.path.join(inside, ".git"), out)
        # It is still there: nothing runs until somebody dealt with it.
        self.assertEqual(self.main(self.tree, "--image", "x", "--", "true")[0], 3)
        self.assertEqual(len(self.started), 1)

    def test_a_link_to_a_file_of_the_developer_stops_the_run(self):
        home, path = os.path.join(self.top, "home"), os.path.join(self.tree, "src", "setup.cfg")
        os.makedirs(home)
        os.makedirs(os.path.dirname(path))
        with open(os.path.join(self.top, "file"), "w") as f:
            f.write("mine")
        cases = ((os.path.join(self.top, "file"), 3), (os.path.join(home, "not-there-yet"), 3), ("../../file", 3), (home, 3),
                 (self.tree, 0), ("../README", 0), ("/sandbox/venv/bin/python", 0), ("/bin/sh", 0), ("/dev/null", 0))
        with mock.patch.dict(os.environ, {"HOME": home}):
            for target, wanted in cases:
                self.during = lambda to=target: os.symlink(to, path)
                code, out = self.main(self.tree, "--image", "x", "--", "true")
                self.assertEqual(code, wanted, target)
                self.assertEqual(path in out, wanted == 3, target)
                os.unlink(path)

    def test_a_submodules_file_is_allowed_only_when_it_points_into_the_read_only_folder(self):
        inside = os.path.join(self.tree, "lib")
        os.makedirs(inside)
        for target, ok in ((f"{self.repo}/.git/modules/lib", True), (f"{self.tree}/evil", False), (f"{self.repo}/.git/../../tree/evil", False)):
            with open(os.path.join(inside, ".git"), "w") as f:
                f.write(f"gitdir: {target}\n")
            self.assertEqual(self.main(self.tree, "--image", "x", "--", "true")[0], 0 if ok else 3, target)

    def test_a_checkout_with_a_password_in_its_settings_is_refused(self):
        self.git(self.repo, "remote", "add", "origin", "https://github.com/o/r.git")
        self.git(self.repo, "remote", "add", "mine", "git@github.com:me/r.git")
        self.assertEqual(self.main(self.tree, "--image", "x", "--", "true")[0], 0)
        for name, value in (("remote.origin.url", "https://me:secret@github.com/o/r.git"), ("remote.origin.url", "https://ghp_x@github.com/o/r"),
                            ("http.https://github.com/.extraheader", "AUTHORIZATION: basic eA==")):
            self.git(self.repo, "config", name, value)
            code, out = self.main(self.tree, "--image", "x", "--", "true")
            self.assertEqual(code, 2, name)
            self.assertNotIn("secret", out)
            self.git(self.repo, "config", name, "https://github.com/o/r.git")
            self.git(self.repo, "config", "--unset", name) if "http." in name else None


if __name__ == "__main__":
    unittest.main()
