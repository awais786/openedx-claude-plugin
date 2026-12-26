# Move from `code@code-agent`

[← Back to the README](../README.md)

In 0.11 the plugin was called `code`, its marketplace `code-agent`, and the command `/openedx:ticket` was `/code:openedx`. An update does not rename them. In a
terminal:

```bash
claude plugin uninstall code@code-agent
claude plugin marketplace remove code-agent
claude plugin marketplace add awais786/openedx-claude-plugin
claude plugin install openedx@openedx-claude-plugin
```

Then restart Claude Code. An older `openedx@openedx-claude-plugin`, from before 0.11, needs only the [update](../README.md#install).

- **Unfinished tickets go on:** run `/openedx:ticket` on the same issue, in the same workspace. The task folders and worktrees stay as they are.
- **The status line,** if you use it: change `skills/openedx/ladder.py` to `skills/ticket/ladder.py` in `~/.claude/settings.json`.
- **Removed in 0.12.0:** the workflow for open source projects outside Open edX; finish its open issues with 0.11 first.
