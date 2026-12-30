"""Tests for serve.py. Run: python3 -m unittest skills/dashboard/test_serve.py"""

import json
import os
import sys
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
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

    def test_only_a_local_address_gets_the_page(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": d}), \
                ThreadingHTTPServer(("127.0.0.1", 0), serve.handler(d, 24)) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(server.shutdown)
            port = server.server_address[1]
            for host, status in ((f"127.0.0.1:{port}", 200), (f"localhost:{port}", 200), ("evil.example", 403), (f"127.0.0.1.evil.example:{port}", 403)):
                connection = HTTPConnection("127.0.0.1", port, timeout=5)
                connection.request("GET", "/", headers={"Host": host})
                self.assertEqual(connection.getresponse().status, status, host)
                connection.close()
            server.shutdown()


if __name__ == "__main__":
    unittest.main()
