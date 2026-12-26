"""Tokens and estimated cost of a Claude Code session and its agents. Standard library only.

    python3 task_cost.py <session.jsonl> [--since <ISO time>]
    python3 task_cost.py --session <id> --workspace <folder> [--since <ISO time>]

Prints JSON: {"main": {...}, "<agent type>": {...}}, each {"tokens": N, "usd": X or null, "unpriced_models": [...]}.
`--since` counts only messages after that time, so a step's cost is the run with the time the step started.

The dollar figure is an estimate at the Claude API list prices below (platform.claude.com/docs/en/about-claude/pricing,
read 2026-12-23). On a subscription plan it is what the same work would cost on the API, not a bill.
"""

import argparse
import datetime
import glob
import json
import os
import re
import sys

# USD per million tokens: input, 5-minute cache write, 1-hour cache write, cache read, output.
PRICES = {
    "claude-fable-5-2": (8, 10, 16, 0.20, 40),
    "claude-opus-5-6": (4, 5, 8, 0.20, 20),
    "claude-opus-5-5": (4, 5, 8, 0.20, 20),
    "claude-opus-5": (5, 6.25, 10, 0.50, 25),
    "claude-sonnet-5-6": (2, 2.5, 4, 0.10, 10),
    "claude-sonnet-5-5": (2, 2.5, 4, 0.10, 10),
    "claude-sonnet-5": (2, 2.5, 4, 0.20, 10),
    "claude-haiku-5-5": (0.10, 0.125, 0.20, 0.01, 0.50),
}
HAIKU_LONG = (0.50, 0.625, 1, 0.05, 2.50)  # Haiku 5.5 when the prompt is over 100,000 tokens
HAIKU_LONG_FROM = 100_000


def _time(value):
    """An ISO time; one without a time zone is UTC. None if it cannot be read."""
    try:
        at = datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return None
    return at if at.tzinfo else at.replace(tzinfo=datetime.timezone.utc)


def _price(model, prompt):
    base = model.split("[")[0]
    for name in sorted(PRICES, key=len, reverse=True):
        if base == name or base.startswith(name + "-"):
            if name == "claude-haiku-5-5" and prompt > HAIKU_LONG_FROM:
                return HAIKU_LONG
            return PRICES[name]
    return None


def _messages(path, since):
    """The last line of each assistant message id, after `since`."""
    seen = {}
    with open(path, errors="replace") as f:
        for raw in f:
            try:
                e = json.loads(raw)
            except ValueError:
                continue
            if e.get("type") != "assistant":
                continue
            m = e.get("message") or {}
            if not m.get("usage"):
                continue
            if since is not None:
                at = _time(e.get("timestamp"))
                if at is None or at <= since:
                    continue
            seen[m.get("id") or id(e)] = m
    return seen.values()


def _add(total, message):
    u = message["usage"]
    created = u.get("cache_creation") or {}
    w1 = created.get("ephemeral_1h_input_tokens", 0) or 0
    w5 = created.get("ephemeral_5m_input_tokens")
    if w5 is None:
        w5 = (u.get("cache_creation_input_tokens", 0) or 0) - w1
    inp, read, out = (u.get("input_tokens", 0) or 0), (u.get("cache_read_input_tokens", 0) or 0), (u.get("output_tokens", 0) or 0)
    if not inp + read + w5 + w1 + out:
        return  # Claude Code's own "<synthetic>" messages carry no tokens
    total["tokens"] += inp + read + w5 + w1 + out
    model = message.get("model") or "unknown"
    price = _price(model, inp + read + w5 + w1)
    if price is None:
        if model not in total["unpriced_models"]:
            total["unpriced_models"].append(model)
        return
    p_in, p_w5, p_w1, p_read, p_out = price
    total["usd_known"] += (inp * p_in + w5 * p_w5 + w1 * p_w1 + read * p_read + out * p_out) / 1_000_000


def cost(session_file, since=None):
    """Tokens and estimated USD for the session and each agent type it started."""
    since_at = _time(since) if since else None
    if since and since_at is None:
        raise ValueError(f"--since {since!r} is not an ISO time such as 2026-12-23T10:00:00Z")
    groups = {"main": [session_file]}
    for meta_free in sorted(glob.glob(os.path.join(session_file[: -len(".jsonl")], "subagents", "agent-*.jsonl"))):
        kind = "agent"
        try:
            with open(meta_free[: -len(".jsonl")] + ".meta.json") as f:
                kind = json.load(f).get("agentType") or kind
        except (OSError, ValueError):
            pass
        groups.setdefault(kind, []).append(meta_free)
    out = {}
    for kind, files in groups.items():
        total = {"tokens": 0, "usd_known": 0.0, "unpriced_models": []}
        for path in files:
            for m in _messages(path, since_at):
                _add(total, m)
        if kind != "main" and total["tokens"] == 0:
            continue
        usd = None if total["unpriced_models"] else round(total["usd_known"], 6)
        out[kind] = {"tokens": total["tokens"], "usd": usd, "unpriced_models": total["unpriced_models"]}
    return out


def session_path(session_id, workspace, config_dir=None):
    """Where Claude Code keeps a session's file: <config>/projects/<workspace with / and . as ->/<id>.jsonl."""
    config_dir = config_dir or os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")
    folder = re.sub(r"[^A-Za-z0-9]", "-", os.path.abspath(workspace))
    path = os.path.join(config_dir, "projects", folder, session_id + ".jsonl")
    if not os.path.exists(path):
        found = glob.glob(os.path.join(config_dir, "projects", "*", glob.escape(session_id) + ".jsonl"))
        if found:
            return found[0]
    return path


def asked_at(path):
    """When the developer last typed /openedx:ticket in this session, or None."""
    at = None
    with open(path, errors="replace") as f:
        for raw in f:
            if "<command-name>/openedx:ticket</command-name>" not in raw:
                continue
            try:
                e = json.loads(raw)
            except ValueError:
                continue
            content = (e.get("message") or {}).get("content") if e.get("type") == "user" else None
            if isinstance(content, str) and content.startswith("<command-") and _time(e.get("timestamp")):
                at = e["timestamp"]
    return at


def main(argv):
    ap = argparse.ArgumentParser(description="Tokens and estimated cost of a Claude Code session")
    ap.add_argument("file", nargs="?")
    ap.add_argument("--session")
    ap.add_argument("--workspace", default=".")
    ap.add_argument("--since")
    a = ap.parse_args(argv[1:])
    path = a.file or (session_path(a.session, a.workspace) if a.session else None)
    if not path or not os.path.exists(path):
        print(f"session file not found: {path}")
        return 1
    try:
        result = cost(path, a.since)
    except ValueError as e:
        print(e)
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
