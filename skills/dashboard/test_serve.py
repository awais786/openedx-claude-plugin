"""Tests for serve.py. Run: python3 -m unittest skills/dashboard/test_serve.py"""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import serve  # noqa: E402


class Serve(unittest.TestCase):
    def test_the_session_folder_of_a_path_with_other_characters(self):
        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": "/config"}):
            self.assertEqual(serve.project_dir("/no such/my_work.space"), Path("/config/projects/-no-such-my-work-space"))

    def test_a_message_written_in_parts_is_counted_once(self):
        usage = {"input_tokens": 10, "output_tokens": 5, "cache_read_input_tokens": 100}
        lines = [("m1", "text"), ("m1", "tool_use"), ("m2", "text")]
        with tempfile.TemporaryDirectory() as d:
            path = Path(d, "s.jsonl")
            path.write_text("".join(
                json.dumps({"type": "assistant", "message": {"id": mid, "usage": usage, "content": [
                    {"type": kind, "name": "Bash"}]}}) + "\n" for mid, kind in lines))
            info = serve.read(path)
        self.assertEqual((info["turns"], info["input"], info["output"], info["cache"], info["tool"]), (2, 20, 10, 200, "Bash"))


if __name__ == "__main__":
    unittest.main()
