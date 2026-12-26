# Changing the plugin

[← Back to the README](../README.md)

```bash
claude --plugin-dir /path/to/this/folder                 # run your copy
claude plugin validate .
(cd skills/ticket && python3 -m unittest)                # the checkers, the hook and the ticket skill's pages
python3 skills/dashboard/test_serve.py
node --test skills/e2e/test_browser.cjs
```

GitHub runs all but the first two on every pull request. To release, raise `version` in both files under `.claude-plugin/`: without it,
installed copies may not update.

| Folder | What is in it |
|---|---|
| [`skills/`](../skills/README.md) | The workflow and its helpers, one folder each. The scripts are in `skills/ticket/` |
| `agents/` | The research and test agents |
| `hooks/` | The check before a push |
| [`evals/`](../evals/README.md) | Practice cases for the memory; running them costs money |
| [`docs/`](README.md) | One page for each workflow |
