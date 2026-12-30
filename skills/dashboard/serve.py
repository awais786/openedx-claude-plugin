"""A small local page of the Claude Code sessions and agents of one workspace, refreshed every 5 seconds.

Reads the files Claude Code already writes (~/.claude/projects/<workspace>/), changes nothing, and listens on
127.0.0.1 only. Standard library only.

    python3 serve.py [--workspace DIR] [--port 8765] [--hours 24]
"""

import argparse
import html
import json
import os
import re
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

RUNNING_SECONDS = 90  # a file written to this recently is a session or agent still at work
LOCAL = re.compile(r"(127\.0\.0\.1|localhost)(:\d+)?", re.I)


def project_dir(workspace):
    """Claude Code keeps a workspace's sessions in a folder named after its path, with every other character than letters and digits as -."""
    config = os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude"
    return Path(config) / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(Path(workspace).resolve()))


def read(path):
    """Summarise one session or agent file: models, turns, tokens, last tool, first prompt, times."""
    out = {"models": set(), "turns": 0, "input": 0, "output": 0, "cache": 0, "tool": "", "prompt": "", "start": None}
    try:
        lines = path.open(encoding="utf-8", errors="replace")
    except OSError:
        return out
    usages = {}  # one message is written once for each of its parts, with the same usage: count it once
    with lines:
        for line in lines:
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            kind, message = entry.get("type"), entry.get("message") or {}
            if entry.get("timestamp") and out["start"] is None:
                out["start"] = entry["timestamp"]
            if kind == "user" and not out["prompt"] and not entry.get("isMeta"):
                content = message.get("content")
                text = content if isinstance(content, str) else " ".join(
                    part.get("text", "") for part in content or [] if isinstance(part, dict)
                )
                out["prompt"] = " ".join(text.split())[:140]
            if kind == "assistant":
                if message.get("model"):
                    out["models"].add(message["model"].replace("claude-", ""))
                usages[message.get("id") or len(usages)] = message.get("usage") or {}
                for part in message.get("content") or []:
                    if isinstance(part, dict) and part.get("type") == "tool_use":
                        detail = (part.get("input") or {}).get("skill") or (part.get("input") or {}).get("description")
                        out["tool"] = part["name"] + (f": {detail}" if detail else "")
    out["turns"] = len(usages)
    for usage in usages.values():
        out["input"] += usage.get("input_tokens", 0) or 0
        out["output"] += usage.get("output_tokens", 0) or 0
        out["cache"] += (usage.get("cache_read_input_tokens", 0) or 0) + (usage.get("cache_creation_input_tokens", 0) or 0)
    return out


def sessions(folder, hours):
    found = []
    cutoff = time.time() - hours * 3600
    for path in folder.glob("*.jsonl"):
        mtime = path.stat().st_mtime
        if mtime < cutoff:
            continue
        agents = []
        for agent in sorted((folder / path.stem / "subagents").glob("*.jsonl")):
            meta_path = agent.with_suffix(".meta.json")
            meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}
            agents.append((agent.stat().st_mtime, meta.get("agentType", "agent"), read(agent)))
        found.append((mtime, path.stem, read(path), agents))
    return sorted(found, reverse=True)


def ago(mtime):
    seconds = int(time.time() - mtime)
    if seconds < 60:
        return f"{seconds}s ago"
    if seconds < 3600:
        return f"{seconds // 60}m ago"
    return f"{seconds // 3600}h ago"


def status(mtime):
    running = time.time() - mtime < RUNNING_SECONDS
    return f'<span class="{"run" if running else "idle"}">{"running" if running else "idle"}</span>'


def tokens(info):
    return f'{info["input"] + info["cache"]:,} in / {info["output"]:,} out'


def row(cls, mtime, name, info):
    cells = [status(mtime), html.escape(name), ago(mtime), html.escape(", ".join(sorted(info["models"]))),
             str(info["turns"]), tokens(info), html.escape(info["tool"]), html.escape(info["prompt"])]
    return f'<tr class="{cls}">' + "".join(f"<td>{cell}</td>" for cell in cells) + "</tr>"


def page(workspace, hours):
    folder = project_dir(workspace)
    rows, running = [], 0
    for mtime, session_id, info, agents in sessions(folder, hours):
        running += time.time() - mtime < RUNNING_SECONDS
        rows.append(row("session", mtime, f"session {session_id[:8]}", info))
        for agent_mtime, agent_type, agent_info in agents:
            running += time.time() - agent_mtime < RUNNING_SECONDS
            rows.append(row("agent", agent_mtime, f"↳ {agent_type}", agent_info))
    body = "".join(rows) or f'<tr><td colspan="8">No sessions in the last {hours} hours in {html.escape(str(folder))}</td></tr>'
    now = datetime.now(timezone.utc).astimezone().strftime("%H:%M:%S")
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><meta http-equiv="refresh" content="5">
<title>Agents · {html.escape(Path(workspace).name)}</title><style>
body{{font:14px -apple-system,system-ui,sans-serif;margin:24px;color:#1d1d1f}} h1{{font-size:20px;margin:0 0 4px}}
p{{color:#6e6e73;margin:0 0 16px}} table{{border-collapse:collapse;width:100%}}
th,td{{text-align:left;padding:6px 10px;border-bottom:1px solid #e5e5ea;vertical-align:top}}
th{{font-weight:600;color:#6e6e73;font-size:12px}} tr.agent td{{background:#fafafa}} tr.agent td:nth-child(2){{padding-left:24px}}
td:last-child{{color:#6e6e73;max-width:420px}} .run{{color:#fff;background:#1a7f37;border-radius:4px;padding:1px 6px}}
.idle{{color:#6e6e73}}</style></head><body>
<h1>Claude Code agents · {html.escape(Path(workspace).name)}</h1>
<p>{running} running · last {hours} hours · updated {now} · reads {html.escape(str(folder))}</p>
<table><tr><th>Status</th><th>Session or agent</th><th>Last activity</th><th>Model</th><th>Turns</th>
<th>Tokens</th><th>Last tool</th><th>First prompt</th></tr>{body}</table></body></html>"""


def handler(workspace, hours):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802  the name http.server calls
            # Another website can point a name of its own at 127.0.0.1, and would then read this page.
            if not LOCAL.fullmatch(self.headers.get("Host") or ""):
                self.send_error(403, "Open it as 127.0.0.1 or localhost")
                return
            data = page(workspace, hours).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *_):
            pass

    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--workspace", default=os.getcwd())
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--hours", type=int, default=24)
    args = parser.parse_args()

    server = ThreadingHTTPServer(("127.0.0.1", args.port), handler(args.workspace, args.hours))
    print(f"Agents page: http://127.0.0.1:{args.port}  (workspace {args.workspace}; Ctrl+C to stop)", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
