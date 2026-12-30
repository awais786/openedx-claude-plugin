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
| Python 3.9 or later, as `python3` | Every Bash command and file edit: the plugin checks each one with a small script before it runs |
| Docker and Tutor, with your development site running | Tests and end-to-end checks. They use its databases |
| An `edx-platform` checkout at your site's release | Research, which only reads it. The first run finds it, or asks |
| Google Chrome, Node.js and `playwright` | End-to-end checks: they run in Chrome |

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
- **From `code@code-agent`,** the name until 0.11: an update does not rename it. [Move to `openedx`](docs/move-from-code.md).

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

**When reviewers comment,** run `/openedx:pr-feedback`. It checks each comment, asks what you want to fix, and continues the same ticket from there.
With `/openedx:pr-feedback watch` it notices new comments by itself, while Claude Code is open.

## How it works

```text
  Your ticket
      │
      ▼
  Understand ──► Learn ──► Research and plan ──► Build ──► Check ──► Draft pull request ──► You review
                   ▲            (you approve                                 │               and merge
                   │             risky plans)                                ▼
                   │                                                     Remember
                   │                                                         │ after your yes
                   └────────────────── Memory: what your team knows ◄────────┘
```

| Step | What happens |
|---|---|
| 1. Understand | Requirements, gaps, and the risk: low, medium, high or critical |
| 2. Learn | Your installation, and your team's notes |
| 3. Research and plan | A read-only agent traces the code; then the plan, with the tests for each requirement |
| 4. Worktree | A separate copy to work in: your own checkouts are left alone |
| 5. Build | Failing tests first, then the code |
| 6. Check | A code review, tests and lint, then end to end on a throwaway LMS and Studio |
| 7. Draft pull request | With the proof, and what was not checked |
| 8. Remember | Offers a lesson for the team, when there is one, and lists problems with the plugin itself |

All the details: [the ticket workflow](docs/workflows/ticket.md).

## Where it stops for you

It goes on to the draft pull request without asking, except:

- **To approve the plan:** high risk, a ticket from outside the project, or a repository you cannot push to. There you also approve the exact
  commit before anything is public.
- **To answer a question** that changes what is built, when the code, the ticket and the notes do not answer it.
- **For a waiver,** when a check could not run. A failed check cannot be waived.
- **When it is blocked,** or someone else's work is in the way.
- **At critical risk, always:** it writes a proposal, and never runs the operation.

What counts as high risk, and how to leave it running: [the ticket workflow](docs/workflows/ticket.md#where-it-stops-for-you).

## Safety

| Limit | Enforced by |
|---|---|
| Only you can start `/openedx:ticket` | Claude Code |
| Claude may start `/openedx:review` when you ask for a review. It goes on to fix and push only your own pull request | Instructions only. Say "only review" for no changes |
| The research agent cannot edit, run or post anything | Claude Code: its list of tools |
| No push or pull request from a ticket's worktree after a failed check, or with a missing one that you did not waive | A hook, on `git push`, `gh pr create` and `gh api` |
| In a repository you cannot push to, only the approved commit is pushed, to your fork | The same hook |
| No code before a plan that needs your approval has it | `check_task.py`, which the instructions run |
| A ticket's branch is the only one its worktree is pushed to, never by force, and only with the commit that was checked | The same hook |
| While a session works on a ticket: no merge or approval, only draft pull requests, no push to a main branch or by force, no `flush`, `sqlflush` or `reset_db`, no Tutor, Docker or `migrate` command that changes your running site | The same hook |
| While a session works on a ticket: files of a repository are edited only in a worktree, not in the checkouts your site runs | The same hook, on Claude's edit tools |
| A ticket's state, approvals, review findings and recorded runs are written only by the plugin's scripts | The same hook, on Claude's edit tools |
| When a push fixes review comments, only the commit you approved is pushed | The same hook |
| No answer to a reviewer, and no resolved thread, without your yes | Instructions, and Claude Code's permission prompt |
| While a session works on a ticket: no review thread is resolved before its fix is verified and on the pull request | The same hook |
| No comment on somebody else's project before you approved its exact text | The same hook |
| When the check itself fails, the command does not run | The same hook. When `python3` is missing or it takes too long: Claude Code 2.1.295 or later |
| No deploy | Instructions only |

**The hook catches a skipped step and a pass without a recorded run, not every way out.** A script runs the tests and keeps the logs, but whether a
test asks the right question is for you, and Claude records your approvals: read the evidence. It does
not see SQL or Django shell code that deletes data, a file that a Bash command writes, a command inside a script or a saved Git alias, one made with another tool (a GitHub MCP server, for example), or a worktree
whose task folder was deleted.

**End to end cannot test** a database migration, or the platform's own JavaScript and Sass: it reports those as blocked, and asks for
your waiver.

### What it leaves in your workspace

| Path | What it is |
|---|---|
| `.tutor-agent/local/tasks/` | One folder for each ticket: the plan, the results and the approvals |
| `.worktrees/` | One working copy for each ticket |

Keep them out of Git. Keep a ticket's folders until its pull request is merged or closed: resuming and the push check need them.

## Memory

Claude normally starts every session from zero. This plugin keeps what your team learned in Markdown files that you can read and edit:

- **An installation map:** release, plugins, repositories, test commands and traps, loaded in every session.
- **Team notes:** decisions, lessons and fixes, shared through Git. A ticket reads the ones about the parts it touches, and checks them
  against the code first. The code wins.

Mistakes are written down as they happen. At the end of a ticket Claude may offer one as a lesson, or as a procedure when the same cause came
up in two tickets. **Nothing reaches the team notes without your yes,** and a person merges it. Secrets, learners' details and guesses are never
saved.

Whether memory makes the code better or cheaper **has not been measured yet**. Setting it up, and how it works: [Memory](docs/memory/README.md).

## Cost

It depends on the ticket. Up to the open pull request, at API prices, on real tickets:

| Ticket | Cost |
|---|---|
| A README change, version 0.14.0 | About $4.50, 19 minutes |
| A medium change, an older version | About $8 |
| A large change in two repositories, an older version | About $21 |

Fixes after a person's review come on top. These are three tickets, not an average. On a subscription the work counts towards your plan's limits
instead. The run does not stop at an amount: look at `/cost` after the plan. Each run saves what it cost; see
[the numbers](docs/workflows/ticket.md#cost).

Research and tests run in agents on Sonnet. Plans and code are written in your own session, on its model.

## Other commands

| Command | What it does | Changes anything? |
|---|---|---|
| `/openedx:issues <owner>/<repo>` | Recommends up to three free issues of an Open edX repository | No |
| [`/openedx:research <question>`](docs/workflows/research.md) | Answers a question about the code, with `path:line` references | No |
| [`/openedx:review <PR link>`](docs/workflows/review.md) | Runs Claude Code's `/code-review` at high, and checks the plugin's guidelines | Yes: on a pull request that `/openedx:ticket` made, or that you opened yourself, it fixes what it finds, tests it end to end and pushes to the same pull request. It asks before a push with a fix that a reviewer asked for. Say "only review" for no changes. Posts only the findings you pick |
| [`/openedx:pr-feedback`](docs/workflows/pr-feedback.md) | Fetches the review comments on your tickets' pull requests, checks each one and asks you. `status` shows where each stands, `watch` and `stop` turn on and off that it looks by itself | Only after your yes: it continues the ticket, and asks again before it pushes, answers or resolves |
| [`/openedx:e2e <worktree>`](docs/workflows/e2e.md) | Checks a change on a throwaway LMS and Studio | Test data in your dev database. It is kept, until you ask to delete it |
| [`/openedx:dashboard`](docs/workflows/dashboard.md) | A local page of this workspace's sessions and agents | No |

To map your installation again, for example after an upgrade, ask: "refresh the Open edX installation map".

## When something goes wrong

| You see | Do |
|---|---|
| No `/openedx:` commands | Restart Claude Code; check with `claude plugin list` |
| `Plugin "code" not found`, or the commands still start with `/code:` | [Move from `code@code-agent`](docs/move-from-code.md) |
| A push is refused with a list of problems | It is the hook. Let Claude fix what is listed, or answer its question |
| `Not run: this session works on a ticket` | The command merges, forces a push or changes your running site. If you want it, run it in a terminal of your own |
| The final message lists "Plugin problems" | The plugin does not change itself. [Open an issue](https://github.com/awais786/openedx-claude-plugin/issues), without private details |
| A check is blocked because MySQL, MongoDB or Redis is down | Start your development site, and run the same command again |
| End to end finds `e2e-` containers, or ports 8100 and 8101 in use | Another run is going on, or was cut off: check before you stop it |

To change the plugin itself: [Development](docs/development.md). MIT license: [LICENSE](LICENSE).
