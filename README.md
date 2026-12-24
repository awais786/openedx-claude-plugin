# Code: from an issue to a tested pull request, with Claude Code

Two workflows, for two kinds of project:

- **`/code:openedx <ticket>`** for Open edX with Tutor.
- **`/code:opensource <owner/repo or issue>`** for any other open source project.

**Understand → Research → Plan (low risk goes on; high risk asks the reporter on the ticket) → Build → Check → Review → End to end → Pull request**

> [!TIP]
> Need only one thing? Install, then type one of the two commands above. The rest of this page is for when you want to know more.

## Commands

| Command | What it does | Changes anything? | Details |
|---|---|---|---|
| `/code:openedx <issue link>` | Takes the ticket to a draft pull request | A new branch and a draft PR | [Ticket workflow](docs/workflows/ticket.md) |
| `/code:opensource <issue link or owner/repo>` | Takes an issue of an open source project that is not Open edX to a draft pull request from your fork | A branch; a fork and a draft PR only after your yes | [Open source](docs/workflows/opensource.md) |
| `/code:issues <owner/repo>` | Looks through an open source project's issues and recommends up to three that are free and worth doing | No | [Skill](skills/issues/SKILL.md) |
| `/code:research <question>` | Answers a question about the code, with `path:line` references | No | [Research](docs/workflows/research.md) |
| `/code:review <PR link>` | Reviews a PR with the built-in `/code-review` (high), and checks it against the plugin's coding and PR guidelines | Posts only the findings you pick | [Review](docs/workflows/review.md) |
| `/code:e2e <worktree>` | Starts a throwaway LMS and Studio from the worktree's code, checks the requirements against them over HTTP, deletes its test data | Test data in your dev database (`E2E` courses, `e2e-` users), deleted at the end; your running site's code and services are left alone | [End to end](docs/workflows/e2e.md) |
| `/code:dashboard` | A local page of this workspace's sessions and agents: running or idle, model, turns, tokens, last tool | No: it only reads Claude Code's session files | [Dashboard](docs/workflows/dashboard.md) |

## How it fits together

```
  /code:openedx ─┬─ step 3 ─► /code:research ─► tutor-research-agent (read-only, Sonnet)
                   │
                   ├─ steps 5, 6 ─► test-run ─► tutor-test-agent (Sonnet): runs tests, lint
                   │
                   ├─ step 6 ─► /code:review ─► built-in /code-review (high)
                   │
                   └─ step 6 ─► /code:e2e ─► throwaway LMS :8100 and Studio :8101 from the worktree
```

The ticket workflow writes and fixes code in your session, under your permission prompts. Research and test runs go to
separate agents on Sonnet with a fresh context. `/code:research` and `/code:review` also work on their own.

## Components

| Component | Type | File | Started by |
|---|---|---|---|
| `openedx` | Skill, plus `stage.py`, `check_task.py`, `save_task.py`, `task_cost.py` and `ladder.py` | [`skills/openedx/SKILL.md`](skills/openedx/SKILL.md) | You only |
| `opensource` | Skill, plus `sandbox.py` | [`skills/opensource/SKILL.md`](skills/opensource/SKILL.md) | You only |
| `issues` | Skill | [`skills/issues/SKILL.md`](skills/issues/SKILL.md) | You, or `opensource` step 1 |
| `research` | Skill, forked | [`skills/research/SKILL.md`](skills/research/SKILL.md) | You, or ticket step 3 |
| `review` | Skill | [`skills/review/SKILL.md`](skills/review/SKILL.md) | You, or ticket step 6 |
| `project-intelligence` | Skill, hidden | [`skills/project-intelligence/SKILL.md`](skills/project-intelligence/SKILL.md) | Ticket step 2, first run |
| `dashboard` | Skill, Haiku, plus `serve.py` | [`skills/dashboard/SKILL.md`](skills/dashboard/SKILL.md) | You |
| `e2e` | Skill, Sonnet | [`skills/e2e/SKILL.md`](skills/e2e/SKILL.md) | You, or ticket step 6 |
| `guidelines` | Skill, hidden | [`skills/guidelines/SKILL.md`](skills/guidelines/SKILL.md) | Ticket steps 5 and 7, and `review` |
| `knowledge` | Skill, hidden | [`skills/knowledge/SKILL.md`](skills/knowledge/SKILL.md) | Ticket steps 2 and 8 |
| `tutor-research-agent` | Agent: Read, Grep, Glob | [`agents/tutor-research-agent.md`](agents/tutor-research-agent.md) | `research` |
| `test-run` | Skill, forked, hidden | [`skills/test-run/SKILL.md`](skills/test-run/SKILL.md) | Ticket steps 5 and 6 |
| `tutor-test-agent` | Agent: Bash, Read, Grep, Glob, on Sonnet; changes no files (instructions) | [`agents/tutor-test-agent.md`](agents/tutor-test-agent.md) | `test-run` |
| `pr_guard.py` | Hook, before Bash commands | [`hooks/hooks.json`](hooks/hooks.json) | Claude Code, before every Bash command (about 0.04 s) |

Each skill is described in [`skills/README.md`](skills/README.md). There is no README in `agents/`: Claude Code would load it
as an agent.

## Install

1. Have `gh` logged in, Docker running and your Tutor environment active.
2. Have an `edx-platform` checkout at the release your site runs, for Claude to read; it never changes the site. The first run
   finds it, or asks, and records every path in your `CLAUDE.md`, so you never give paths again:

   ```bash
   git clone --depth 1 --branch "$(tutor config printvalue EDX_PLATFORM_VERSION)" \
     "$(tutor config printvalue EDX_PLATFORM_REPOSITORY)" ../edx-platform
   ```

3. Install the plugin. In Claude Code:

   ```text
   /plugin install code --marketplace awais786/code-agent
   ```

   On an older Claude Code: `claude plugin marketplace add awais786/code-agent`, then
   `claude plugin install code@code-agent`.

   Before version 0.11 this was `openedx@openedx-claude-plugin`, with the command `/openedx:ticket`. Remove it first:
   `claude plugin uninstall openedx@openedx-claude-plugin`, then `claude plugin marketplace remove openedx-claude-plugin`.

   To get a newer version later: `claude plugin marketplace update code-agent`, then
   `claude plugin update code@code-agent`, and restart Claude Code.

4. Start Claude Code from your workspace, the folder that holds your repositories: `cd <your workspace> && claude`
5. For tickets that change an MFE: Google Chrome, and the `playwright` package (`npm install -g playwright`, then set
   `E2E_PLAYWRIGHT` to its folder, `$(npm root -g)/playwright`). The end-to-end step opens the page with them.

**No code index:** in a small trial it made research no cheaper and no clearly better than text search, so the plugin does not
use one ([experiment 11](experiments/11-research-cost/README.md)).

## Safety

| Limit | Enforced by |
|---|---|
| The research agent cannot edit, run anything or post | Its tools list, checked by Claude Code |
| The test agent runs only the commands it is given and changes no files | Its instructions only (it needs Bash); your permission prompts still apply |
| In somebody else's project, only the approved commit goes to your fork, and the PR to the approved repository | The same hook (see below). Claude records your yes, so the hook checks the record, not that you gave it |
| An open source project's code sees only its own worktree and clone. While it installs, it can reach the internet and your network | `sandbox.py`; that it is always used, on a clean clone, is an instruction |
| Only you can start `/code:openedx` and `/code:opensource` | `disable-model-invocation: true` |
| No merge, deploy, force push or running-site changes; the stops for your approval | The instructions only: keep Claude Code's permission prompts on |
| No code before a high-risk plan, or any plan for a ticket from outside the project, is approved | `check_task.py`, which the instructions run before step 4 |
| No push or PR from a ticket's worktree with a failed check, or with tests, lint, review, end to end or a requirement not passed, unless you waive it | `check_task.py`, run by a hook on `git push`, `gh pr create` and `gh api` calls that do the same. Claude writes the results it reads, so check the evidence |

The hook catches a skipped step, not every way out: it does not see a push inside a script or a saved Git alias, a tool other than Bash
(a GitHub MCP server, for example), or a worktree whose task folder was deleted. Keep the permission prompts on.

## Cost

About **$7 and 25 minutes a ticket**: an estimate from parts measured on example/campus-plugin#25, not one whole run
(planning and building $5.11, 18 minutes; review $1.46; end to end $0.33). A review alone is about $1.50. Each
ticket's `task.json` records what every step cost
([the task folder](docs/workflows/ticket.md#the-task-folder)). All
trials and their numbers are in [`experiments/`](experiments/).

## Changing the plugin

Run your copy instead of the installed one: `claude --plugin-dir /path/to/this/folder`. Check it with
`claude plugin validate .`, and raise `version` in both files under `.claude-plugin/` when you release a change.

```text
.claude-plugin/   plugin.json (name, version), marketplace.json (install from this repository)
hooks/            runs the ticket checks before a push or a new PR
skills/           one folder per skill, see skills/README.md
                  skills/openedx/profiles/: what is particular to one type of project
agents/           the research and test agents
docs/workflows/   one page per workflow: ticket, open source, research, review, end to end, dashboard
docs/history/     earlier designs, kept for the record
experiments/      trials of the workflow and their results
LICENSE           MIT
```
