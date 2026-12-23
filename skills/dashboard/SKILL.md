---
name: dashboard
description: Open a small local page of this workspace's Claude Code sessions and agents - which are running, their model, turns, tokens and last tool - refreshed every 5 seconds. Reads Claude Code's own session files and changes nothing.
disable-model-invocation: true
model: haiku
argument-hint: "[port] (default: 8765)"
---

# Dashboard

1. If something already listens on the port (`lsof -iTCP:<port> -sTCP:LISTEN`), the page is probably already running:
   give its address and stop.
2. Otherwise start it in the background, from the workspace folder, with the Bash tool's background option:

   ```bash
   python3 "${CLAUDE_SKILL_DIR}/serve.py" --workspace "$PWD" --port <port>
   ```

3. Wait two seconds, check that `curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:<port>/` gives 200, and reply
   with the address `http://127.0.0.1:<port>`. It stops when this session ends, or with Ctrl+C in its terminal when
   started by hand.

It listens on 127.0.0.1 only, so only this computer can open it. It shows the first prompt of each session: do not
expose the port to other machines.
