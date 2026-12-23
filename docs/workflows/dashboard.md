# Dashboard

[← Back to the README](../../README.md)

`/openedx:dashboard` opens `http://127.0.0.1:8765`, a page of this workspace's Claude Code sessions and the agents they
started, refreshed every 5 seconds. Or run it by hand: `python3 skills/dashboard/serve.py --workspace <workspace>`.

| Column | From |
|---|---|
| Status | running if its file changed in the last 90 seconds, else idle |
| Session or agent | the session id; under it each agent, by type (`openedx:tutor-research-agent`, ...) |
| Last activity, Model, Turns | the session file |
| Tokens | input (cached included) and output, summed over its turns |
| Last tool | the last tool it called, with its skill or description |
| First prompt | the first thing it was asked |

It reads the files Claude Code already writes in `~/.claude/projects/<workspace>/`, changes nothing, needs only Python's
standard library, and listens on 127.0.0.1 only. It shows tokens, not money: prices differ by model and plan.
