"""Tests for task_cost.py. Run: python3 -m unittest skills/ticket/test_task_cost.py"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import task_cost  # noqa: E402

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "task_cost.py")


def line(mid, model, at, inp=0, out=0, read=0, w5=0, w1=0):
    usage = {"input_tokens": inp, "output_tokens": out, "cache_read_input_tokens": read,
             "cache_creation_input_tokens": w5 + w1,
             "cache_creation": {"ephemeral_5m_input_tokens": w5, "ephemeral_1h_input_tokens": w1}}
    return json.dumps({"type": "assistant", "timestamp": at,
                       "message": {"id": mid, "model": model, "usage": usage}}) + "\n"


class Cost(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.session = os.path.join(self.dir.name, "s1.jsonl")
        with open(self.session, "w") as f:
            # The same message written twice (two content blocks) is counted once.
            f.write(line("m1", "claude-opus-5-5", "2026-12-23T10:00:00Z", inp=1_000_000, out=100_000))
            f.write(line("m1", "claude-opus-5-5", "2026-12-23T10:00:00Z", inp=1_000_000, out=100_000))
            f.write(line("m2", "claude-opus-5-5", "2026-12-23T11:00:00Z", read=1_000_000, w1=1_000_000))
            f.write(json.dumps({"type": "user", "timestamp": "2026-12-23T11:00:01Z", "message": {}}) + "\n")
            f.write("not json\n")
        sub = os.path.join(self.dir.name, "s1", "subagents")
        os.makedirs(sub)
        with open(os.path.join(sub, "agent-a1.jsonl"), "w") as f:
            f.write(line("r1", "claude-sonnet-5-5", "2026-12-23T11:30:00Z", inp=1_000_000, out=1_000_000))
        json.dump({"agentType": "openedx:tutor-research-agent"}, open(os.path.join(sub, "agent-a1.meta.json"), "w"))

    def tearDown(self):
        self.dir.cleanup()

    def test_main_session_counts_each_message_once_at_docs_prices(self):
        c = task_cost.cost(self.session)
        # m1: 1M input x $4 + 0.1M output x $20 = $6; m2: 1M cache read x $0.20 + 1M 1h write x $8 = $8.20
        self.assertEqual(c["main"]["tokens"], 1_000_000 + 100_000 + 2_000_000)
        self.assertAlmostEqual(c["main"]["usd"], 14.20, places=6)

    def test_agents_are_grouped_by_type(self):
        c = task_cost.cost(self.session)
        # 1M input x $2 + 1M output x $10 on Sonnet 5.5
        self.assertAlmostEqual(c["openedx:tutor-research-agent"]["usd"], 12.0, places=6)

    def test_since_counts_only_later_messages(self):
        c = task_cost.cost(self.session, since="2026-12-23T10:30:00Z")
        self.assertAlmostEqual(c["main"]["usd"], 8.20, places=6)
        self.assertIn("openedx:tutor-research-agent", c)

    def test_unknown_model_keeps_tokens_and_has_no_price(self):
        with open(self.session, "a") as f:
            f.write(line("m3", "claude-future-9", "2026-12-23T12:00:00Z", inp=10, out=10))
        c = task_cost.cost(self.session, since="2026-12-23T11:45:00Z")
        self.assertEqual(c["main"]["tokens"], 20)
        self.assertIsNone(c["main"]["usd"])
        self.assertEqual(c["main"]["unpriced_models"], ["claude-future-9"])

    def test_haiku_long_prompt_uses_the_higher_price(self):
        with open(self.session, "w") as f:
            f.write(line("h1", "claude-haiku-5-5", "2026-12-23T10:00:00Z", inp=50_000, out=0))
            f.write(line("h2", "claude-haiku-5-5", "2026-12-23T10:00:01Z", inp=200_000, out=0))
        # 50k x $0.10/M = $0.005; 200k is over 100k, so x $0.50/M = $0.10
        self.assertAlmostEqual(task_cost.cost(self.session)["main"]["usd"], 0.105, places=6)

    def test_session_path_from_id_and_workspace(self):
        p = task_cost.session_path("abc", "/Users/x/dev.stack/ws", config_dir="/c")
        self.assertEqual(p, "/c/projects/-Users-x-dev-stack-ws/abc.jsonl")

    def test_session_path_replaces_every_other_character(self):
        p = task_cost.session_path("abc", "/Users/x/ai_lab space", config_dir="/nowhere")
        self.assertEqual(p, "/nowhere/projects/-Users-x-ai-lab-space/abc.jsonl")

    def test_session_path_falls_back_to_any_project_folder(self):
        with tempfile.TemporaryDirectory() as c:
            os.makedirs(os.path.join(c, "projects", "odd-name"))
            open(os.path.join(c, "projects", "odd-name", "abc.jsonl"), "w").close()
            self.assertEqual(task_cost.session_path("abc", "/somewhere/else", config_dir=c),
                             os.path.join(c, "projects", "odd-name", "abc.jsonl"))

    def test_since_without_a_time_zone_is_utc(self):
        c = task_cost.cost(self.session, since="2026-12-23T10:30:00")
        self.assertAlmostEqual(c["main"]["usd"], 8.20, places=6)

    def test_unreadable_since_is_an_error(self):
        with self.assertRaises(ValueError):
            task_cost.cost(self.session, since="yesterday")
        r = subprocess.run([sys.executable, "-I", SCRIPT, self.session, "--since", "yesterday"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 1)
        self.assertIn("--since", r.stdout + r.stderr)
        self.assertNotIn("Traceback", r.stdout + r.stderr)

    def test_synthetic_messages_with_no_tokens_keep_the_price(self):
        with open(self.session, "a") as f:
            f.write(line("s1", "<synthetic>", "2026-12-23T12:00:00Z"))
        c = task_cost.cost(self.session)
        self.assertAlmostEqual(c["main"]["usd"], 14.20, places=6)
        self.assertEqual(c["main"]["unpriced_models"], [])

    def test_cli_prints_json_and_missing_session_fails_cleanly(self):
        r = subprocess.run([sys.executable, "-I", SCRIPT, self.session], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)
        self.assertIn("main", json.loads(r.stdout))
        r = subprocess.run([sys.executable, "-I", SCRIPT, "/nope.jsonl"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 1)
        self.assertIn("session file not found", r.stdout + r.stderr)
        self.assertNotIn("Traceback", r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
