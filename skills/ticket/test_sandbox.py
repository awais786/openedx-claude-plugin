"""Run: python3 test_sandbox.py"""

import contextlib
import io
import tempfile
import unittest

import sandbox


class TestSandbox(unittest.TestCase):
    def command(self, network=False):
        return sandbox.docker_command("/w/tree", "/w/repo/.git", "python:3.12", network, "pytest -q")

    def test_only_the_worktree_and_its_own_home_can_be_written(self):
        args = self.command()
        mounts = [args[i + 1] for i, arg in enumerate(args) if arg == "-v"]
        writable = [m for m in mounts if not m.endswith(":ro")]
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

    def test_no_variable_of_this_machine_is_passed_on(self):
        args = self.command()
        self.assertTrue(all("=" in args[i + 1] for i, arg in enumerate(args) if arg == "-e"))
        self.assertNotIn("--env-file", args)

    def test_a_folder_that_is_not_a_checkout_is_refused(self):
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(sandbox.main([folder, "--image", "x", "--", "true"]), 2)
            self.assertEqual(sandbox.main([folder, "--", "true"]), 2)
            self.assertEqual(sandbox.main([folder]), 2)


if __name__ == "__main__":
    unittest.main()
