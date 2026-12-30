"""Tests for save_task.py. Run: python3 -m unittest skills/ticket/test_save_task.py"""

import concurrent.futures
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import save_task  # noqa: E402

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "save_task.py")


class Save(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = os.path.join(temp.name, "tasks", "app-1")
        self.path = os.path.join(self.folder, "task.json")

    def read(self):
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)

    def test_it_creates_the_folder_and_merges_later_changes(self):
        self.assertEqual(save_task.save(self.folder, {"state": "NEW", "stages": {"define": {"status": "done"}}}), [])
        self.assertEqual(save_task.save(self.folder, {"state": "PLANNING", "stages": {"plan": {"status": "pending"}}}), [])
        self.assertEqual(self.read(), {"state": "PLANNING", "stages": {"define": {"status": "done"}, "plan": {"status": "pending"}}})
        self.assertEqual(os.listdir(self.folder), ["task.json"])

    def test_null_removes_lists_replace_and_add_appends_once(self):
        save_task.save(self.folder, {"cost": {"plan": {}}, "worktree": {"commits": ["a"]}, "requirements": ["REQ-01"]})
        save_task.save(self.folder, {"cost": None, "requirements": ["REQ-02"]})
        save_task.save(self.folder, {"worktree": {"commits": ["a", "b"], "head": "b"}}, add=True)
        self.assertEqual(self.read(), {"worktree": {"commits": ["a", "b"], "head": "b"}, "requirements": ["REQ-02"]})

    def test_a_broken_file_or_a_wrong_change_leaves_the_file_as_it_was(self):
        save_task.save(self.folder, {"state": "NEW"})
        for change in (["x"], {"stages": ["x"]}, {"state": 1}):
            self.assertTrue(save_task.save(self.folder, change), change)
            self.assertEqual(self.read(), {"state": "NEW"})
        with open(self.path, "w") as f:
            f.write('{"state": ')
        self.assertIn("not valid JSON", save_task.save(self.folder, {"state": "NEW"})[0])
        with open(self.path) as f:
            self.assertEqual(f.read(), '{"state": ')

    def test_a_write_that_is_cut_off_leaves_the_old_file(self):
        save_task.save(self.folder, {"state": "NEW"})
        with mock.patch.object(save_task.os, "fsync", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                save_task.save(self.folder, {"state": "PLANNING"})
        self.assertEqual(self.read(), {"state": "NEW"})
        self.assertEqual(os.listdir(self.folder), ["task.json"])

    def test_the_highest_risk_is_kept(self):
        for risk, highest in (("low", "low"), ("high", "high"), ("medium", "high"), ("critical", "critical"), ("low", "critical")):
            self.assertEqual(save_task.save(self.folder, {"risk": risk}), [])
            self.assertEqual((self.read()["risk"], self.read()["highest_risk"]), (risk, highest))
        for change in ({"highest_risk": "low"}, {"highest_risk": None}, {"risk": None, "highest_risk": None}):
            save_task.save(self.folder, change)
            self.assertEqual(self.read()["highest_risk"], "critical", change)

    def test_changes_saved_at_the_same_time_are_all_kept(self):
        save_task.save(self.folder, {"state": "NEW"})
        merge = save_task.merge

        def slowly(old, new, add=False):
            merged = merge(old, new, add)
            if "commits" in new:  # the file was read, and is not written yet: time for the others to read it too
                time.sleep(0.1)
            return merged
        with mock.patch.object(save_task, "merge", slowly), concurrent.futures.ThreadPoolExecutor(4) as pool:
            saved = list(pool.map(lambda name: save_task.save(self.folder, {"commits": [name]}, add=True), "abcd"))
        self.assertEqual(saved, [[]] * 4)
        self.assertEqual(sorted(self.read()["commits"]), list("abcd"))
        self.assertEqual(os.listdir(self.folder), ["task.json"])

    def test_command_line(self):
        for text, code, out in (('{"state": "NEW"}', 0, "saved"), ("{", 1, "not valid JSON")):
            r = subprocess.run([sys.executable, "-B", SCRIPT, self.folder], input=text, capture_output=True, text=True)
            self.assertEqual(r.returncode, code)
            self.assertIn(out, r.stdout)


if __name__ == "__main__":
    unittest.main()
