# Docs

Nothing here is loaded by Claude Code: the plugin itself is in `skills/` and `agents/`.

## Workflows

| Page | What it covers |
|---|---|
| [`workflows/ticket.md`](workflows/ticket.md) | `/openedx:ticket`: the eight steps, where it stops for you, the task folder and checker, cost |
| [`workflows/opensource.md`](workflows/opensource.md) | `/openedx:opensource`: an issue in an open source project that is not Open edX, and how it differs from a ticket |
| [`workflows/research.md`](workflows/research.md) | `/openedx:research` and the read-only research agent |
| [`workflows/review.md`](workflows/review.md) | `/openedx:review`: the built-in code review, and why it alone |
| [`workflows/e2e.md`](workflows/e2e.md) | `/openedx:e2e`: the PR's code on a throwaway LMS and Studio |
| [`workflows/dashboard.md`](workflows/dashboard.md) | `/openedx:dashboard`: a local page of the running sessions and agents |

## Architecture

| Page | What it covers |
|---|---|
| [`architecture/workflow-v2.md`](architecture/workflow-v2.md) | Spec v2.1: the decisions (section 0), and what is built (the first release) or still proposed |

## History

Earlier designs, kept for the record. They are not followed.

| File | What it was |
|---|---|
| [`history/team-workflow.md`](history/team-workflow.md) | The first six-step team workflow, before the plugin's eight steps |
| [`history/2026-12-20-robust-ticket-agent-design.md`](history/2026-12-20-robust-ticket-agent-design.md) | A design for a more robust `/openedx:ticket` |
| [`history/2026-12-20-robust-ticket-agent.md`](history/2026-12-20-robust-ticket-agent.md) | Its plan, with a guard hook; the plugin has no hooks |
