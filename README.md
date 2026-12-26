# Open edX: from a ticket to a tested pull request, with Claude Code

A Claude Code plugin for people who develop Open edX with Tutor. Give it a ticket: it researches the code, writes a plan, builds the
change with tests, checks it on a throwaway LMS and Studio, and opens a **draft** pull request that says what was proved and what was not.
You review it, mark it ready and merge it: the plugin never merges or deploys.

```text
/openedx:ticket <issue link>
```

It works for the platform, an MFE, an XBlock, Tutor or a Tutor plugin: in your team's repositories, and in the public Open edX ones,
where it goes through your fork.

## What you need

| You need | For |
|---|---|
| Claude Code, Git, and `gh`, logged in | Every run |
| Python 3.9 or later, as `python3` | Every Bash command: the plugin checks each one with a small script before it runs |
| Docker and Tutor, with your development site running | Tests and end-to-end checks. They use its databases |
| An `edx-platform` checkout at your site's release | Research, which only reads it. The first run finds it, or asks |
| Google Chrome, Node.js and `playwright` | Only when an MFE changes |

<details>
<summary>Get the platform checkout, and Playwright</summary>

```bash
git clone --depth 1 --branch "$(tutor config printvalue EDX_PLATFORM_VERSION)" \
  "$(tutor config printvalue EDX_PLATFORM_REPOSITORY)" ../edx-platform

npm install -g playwright
export E2E_PLAYWRIGHT="$(npm root -g)/playwright"
```

</details>

## Install

In Claude Code:

```text
/plugin install openedx --marketplace awais786/openedx-claude-plugin
```

On an older Claude Code, in a terminal: `claude plugin marketplace add awais786/openedx-claude-plugin`, then
`claude plugin install openedx@openedx-claude-plugin`. Restart Claude Code, type `/openedx:`, and you should see the commands.

- **Update:** `claude plugin marketplace update openedx-claude-plugin`, then `claude plugin update openedx@openedx-claude-plugin`, and restart.
- **Remove:** `claude plugin uninstall openedx@openedx-claude-plugin`.

### Move from `code@code-agent`

In 0.11 the plugin was called `code`, its marketplace `code-agent`, and this command `/code:openedx`. An update does not rename them. In a
terminal:

```bash
claude plugin uninstall code@code-agent
claude plugin marketplace remove code-agent
claude plugin marketplace add awais786/openedx-claude-plugin
claude plugin install openedx@openedx-claude-plugin
```

Then restart Claude Code. An older `openedx@openedx-claude-plugin`, from before 0.11, needs only the update above.

- **Unfinished tickets go on:** run `/openedx:ticket` on the same issue, in the same workspace. The task folders and worktrees stay as they are.
- **The status line,** if you use it: change `skills/openedx/ladder.py` to `skills/ticket/ladder.py` in `~/.claude/settings.json`.
- **Removed in 0.12.0:** the workflow for open source projects outside Open edX; finish its open issues with 0.11 first.

## Your first run

Start in your workspace, the folder that holds your repositories, with your Tutor environment active:

```bash
cd <your workspace> && claude
```

```text
/openedx:ticket https://github.com/<owner>/<repo>/issues/<number>
```

You can also type the ticket's text instead of a link. Keep Claude Code's permission prompts on, and watch the first runs.
The first run maps your installation and offers, at the end, to save the map in your `CLAUDE.md`.

**To go on later,** run the same command on the same issue: after your answer, a closed session, or a review of the pull request.
It continues where it stopped, and posts no answer without your yes.

## The steps

| Step | What happens |
|---|---|
| 1. Understand | Requirements, gaps, and the risk: low, medium, high or critical |
| 2. Learn | Your installation, and your team's notes |
| 3. Research and plan | A read-only agent traces the code; then the plan, with the tests for each requirement |
| 4. Worktree | A separate copy to work in: your own checkouts are left alone |
| 5. Build | Failing tests first, then the code |
| 6. Check | Tests, lint and a code review, then end to end on a throwaway LMS and Studio |
| 7. Draft pull request | With the proof, and what was not checked |
| 8. Remember | Offers a lesson for the team, when there is one |

All the details: [the ticket workflow](docs/workflows/ticket.md).

## Where it stops for you

It goes on without asking, except:

| It stops | When |
|---|---|
| To approve the plan | High risk, a ticket from outside the project, or a repository you cannot push to |
| To answer a question | The answer changes what is built, and neither the code, the ticket nor the notes give it |
| Before anything is public | The repository is one you cannot push to: you approve that exact commit |
| For a waiver | A check could not run. A failed check cannot be waived |
| When it is blocked | Something is missing or down, a command was refused, or a check failed three times |
| When someone else's work is in the way | Commits it did not make, or a branch or pull request that already covers the ticket |
| Always, at critical risk | It writes a proposal, and never runs the operation |

## Other commands

| Command | What it does | Changes anything? |
|---|---|---|
| `/openedx:issues <owner>/<repo>` | Recommends up to three free issues of an Open edX repository | No |
| [`/openedx:research <question>`](docs/workflows/research.md) | Answers a question about the code, with `path:line` references | No |
| [`/openedx:review <PR link>`](docs/workflows/review.md) | Runs Claude Code's `/code-review` at high, and checks the plugin's guidelines | Posts only the findings you pick |
| [`/openedx:e2e <worktree>`](docs/workflows/e2e.md) | Checks a change on a throwaway LMS and Studio | Test data in your dev database, deleted at the end |
| [`/openedx:dashboard`](docs/workflows/dashboard.md) | A local page of this workspace's sessions and agents | No |

To map your installation again, for example after an upgrade, ask: "refresh the Open edX installation map".
What it remembers between tickets, and how your team can share it: [Memory](docs/memory/README.md).

## Safety

| Limit | Enforced by |
|---|---|
| Only you can start the workflow | Claude Code |
| The research agent cannot edit, run or post anything | Claude Code: its list of tools |
| No push or pull request from a ticket's worktree after a failed check, or with a missing one that you did not waive | A hook, on `git push`, `gh pr create` and `gh api` |
| In a repository you cannot push to, only the approved commit is pushed, to your fork | The same hook |
| No code before a plan that needs your approval has it | `check_task.py`, which the instructions run |
| No change to your running site, no migration of its database, no merge, deploy or force push | Instructions only |

**The hook catches a skipped step, not every way out.** Claude writes the results and records your approvals, so read the evidence. It does
not see a push inside a script or a saved Git alias, one made with another tool (a GitHub MCP server, for example), or a worktree
whose task folder was deleted.

**End to end cannot test** a database migration, or the platform's own JavaScript and Sass: it reports those as blocked, and asks for
your waiver.

### What it leaves in your workspace

| Path | What it is |
|---|---|
| `.tutor-agent/local/tasks/` | One folder for each ticket: the plan, the results and the approvals |
| `.worktrees/` | One working copy for each ticket |

Keep them out of Git. Keep a ticket's folders until its pull request is merged or closed: resuming and the push check need them.

## Cost

Expect about **$7 and 25 minutes a ticket,** at API prices. That is an estimate from parts measured on one ticket: the whole workflow has
not been measured from start to finish. A review alone is about $1.50. Each run saves what it cost; see
[the numbers](docs/workflows/ticket.md#cost).

Research and tests run in agents on Sonnet. Plans and code are written in your own session, on its model.

## When something goes wrong

| You see | Do |
|---|---|
| No `/openedx:` commands | Restart Claude Code; check with `claude plugin list` |
| `Plugin "code" not found`, or the commands still start with `/code:` | [Move from `code@code-agent`](#move-from-codecode-agent) |
| A push is refused with a list of problems | It is the hook. Let Claude fix what is listed, or answer its question |
| A check is blocked because MySQL, MongoDB or Redis is down | Start your development site, and run the same command again |
| End to end finds `e2e-` containers, or ports 8100 and 8101 in use | Another run is going on, or was cut off: check before you stop it |

## Changing the plugin

```bash
claude --plugin-dir /path/to/this/folder                 # run your copy
claude plugin validate .
(cd skills/ticket && python3 -m unittest)                # the checker, the hook and the ticket skill's pages
python3 skills/dashboard/test_serve.py
node --test skills/e2e/test_browser.cjs
```

GitHub runs all but the first two on every pull request. To release, raise `version` in both files under `.claude-plugin/`: without it,
installed copies may not update.

| Folder | What is in it |
|---|---|
| [`skills/`](skills/README.md) | The workflow and its helpers, one folder each. The scripts are in `skills/ticket/` |
| `agents/` | The research and test agents |
| `hooks/` | The check before a push |
| [`docs/`](docs/README.md) | One page for each workflow |

MIT license: [LICENSE](LICENSE).
