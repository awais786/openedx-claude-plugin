# Changing the plugin

[← Back to the README](../README.md)

```bash
claude --plugin-dir /path/to/this/folder                 # run your copy
claude plugin validate .
(cd skills/ticket && python3 -m unittest)                # the checkers, the hook and the ticket skill's pages
python3 skills/dashboard/test_serve.py
python3 evals/test_score.py                              # the practice cases and their scorer, without a model
node --test skills/e2e/test_browser.cjs
node --test skills/e2e/test_browser_chrome.cjs           # needs Chrome and playwright, and is skipped without them
```

GitHub runs all but the first two and the last on every pull request. To release, raise `version` in both files under `.claude-plugin/`: without it,
installed copies may not update.

| Folder | What is in it |
|---|---|
| `skills/` | The workflow and its helpers, one folder each. The scripts are in `skills/ticket/` |
| `agents/` | The research and test agents |
| `hooks/` | The check before a push |
| [`evals/`](../evals/README.md) | Practice cases for the memory, and their scorer. Running the cases costs money, scoring them does not |
| `docs/` | One page for each workflow, and the memory |

Add a skill only when a real run shows a miss that a step in `ticket` did not fix, or when people need that part on its own. Add its row to the
root README, and to the components in [the ticket workflow](workflows/ticket.md) when a ticket uses it.
