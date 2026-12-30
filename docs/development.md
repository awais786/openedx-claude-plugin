# Changing the plugin

[← Back to the README](../README.md)

```bash
claude --plugin-dir /path/to/this/folder                 # run your copy
claude plugin validate .
(cd skills/ticket && python3 -m unittest)                # the checkers, the hook and the ticket skill's pages
python3 skills/dashboard/test_serve.py
python3 skills/e2e/test_run.py
node --test skills/e2e/test_browser.cjs
node --test skills/e2e/test_browser_chrome.cjs           # needs Chrome and playwright, and is skipped without them
node --test skills/e2e/test_site_chrome.cjs              # the same; not at the same time, both use ports 8100 and 8101
```

`test_review_replay.py` replays what a real review found, and small cases: a fix that does not work, a false positive, a duplicate, and a session that stops
halfway. It tests the record of a review, not Claude's judgement: only a live run shows that.

GitHub runs all but the first two and the last two on every pull request. To release, raise `version` in both files under `.claude-plugin/`: without it,
installed copies may not update.

| Folder | What is in it |
|---|---|
| `skills/` | The workflow and its helpers, one folder each. The scripts are in `skills/ticket/` |
| `agents/` | The research and test agents |
| `hooks/` | The check before a push, and the start of watching for review comments |
| `docs/` | One page for each workflow, and the memory |

Add a skill only when a real run shows a miss that a step in `ticket` did not fix, or when people need that part on its own. Add its row to the
root README, and to the components in [the ticket workflow](workflows/ticket.md) when a ticket uses it.

## OpenAI review of a pull request

`.github/workflows/openai-review.yml` has OpenAI's Codex review a pull request of this repository and post one comment. It runs when a pull request
is opened (not as a draft) or marked ready. For another review, or one of a draft, add the label `openai-review`; to repeat it, remove the label and
add it again. It never runs for a fork, and it never blocks a merge.

It needs an OpenAI API key as a repository secret, set once with `gh secret set OPENAI_API_KEY`, which asks for the key. Each run is billed to that key.
OpenAI receives the pull request and the code that Codex reads. Its comments are claims to check, like any reviewer's.
