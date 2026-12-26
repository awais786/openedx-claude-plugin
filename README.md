# Open edX: from a ticket to a tested pull request, with Claude Code

A Claude Code plugin for people who develop Open edX with Tutor. Give it a ticket: it researches the code, writes a plan, builds the
change with tests, checks it on a throwaway LMS and Studio, and opens a **draft** pull request that says what was proved and what was not.
You review it, mark it ready and merge it: the plugin never merges or deploys.

```text
/openedx:ticket <issue link>
```

It works for the platform, an MFE, an XBlock, Tutor or a Tutor plugin: in your team's repositories, and in the public Open edX ones,
where it goes through your fork.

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
| 6. Check | Tests, lint and a code review, then end to end on a throwaway LMS and Studio |
| 7. Draft pull request | With the proof, and what was not checked |
| 8. Remember | Offers a lesson for the team, when there is one, and lists problems with the plugin itself |

All the details: [the ticket workflow](docs/workflows/ticket.md).

## Memory

Without memory, every session starts from zero: Claude finds out again what your team already decided, and can repeat a mistake that
someone already paid for. This plugin keeps what is worth knowing in Markdown files that you can read and edit, shared through Git.

| Kind | What it holds | Used |
|---|---|---|
| **Installation map** | Release, plugins, repositories, test commands, traps | In every session |
| **Team notes** | Decisions, lessons, fixes, known issues, and procedures for what went wrong twice | When a ticket touches that part |
| **Task folder** | One ticket's plan, results, approvals and mistakes | To go on with that ticket. Later tickets read only its mistakes |

**An example,** made up:

1. **Ticket A:** a check in the enrollment view stops unpaid learners, but the API still lets them in. Claude offers a lesson: "use the
   enrollment filter, it covers every way in". You say yes, and it goes to the team notes.
2. **Ticket B,** weeks later, in a new session: another enrollment rule. Claude finds the note, checks that the filter is still in the code,
   and plans the change there from the start.

### How it gets better

It learns from mistakes. Each one is written down when it happens: you correct Claude, a check or the review finds a real mistake, a command is
refused, or a note turns out to be wrong. When the ticket ends, Claude looks there first:

| What went wrong | What it becomes | Who decides |
|---|---|---|
| Something a later ticket should know | A **lesson** in the team notes | You approve it, a person merges it |
| The same cause in two tickets | A **procedure:** when to use it, the steps, and how to see that it worked | The same |
| A note is out of date | A **correction** of that note | The same |
| The plugin itself is at fault | A line under **"Plugin problems"** in the final message | You: it never changes its own instructions or checks |

A test or an automatic check that stops the mistake is proposed before a procedure, because it works even when nobody reads the note.

### Rules and limits

**The rules:** nothing reaches the team notes without your yes. The code wins over a note. Secrets, learners' details and guesses are
never saved.

**The checks:** a script warns about notes that look out of date, and no code is written until the plan says which notes were used and whether
the code still supports them.

**Where it stands:** on its first real ticket it wrote down three mistakes and offered one lesson. Whether memory makes the code better or cheaper has not been measured yet. The [specification](docs/memory/spec.md) says
how it works and how it will be tested. To set it up: [Memory](docs/memory/README.md).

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

## Safety

| Limit | Enforced by |
|---|---|
| Only you can start the workflow | Claude Code |
| The research agent cannot edit, run or post anything | Claude Code: its list of tools |
| No push or pull request from a ticket's worktree after a failed check, or with a missing one that you did not waive | A hook, on `git push`, `gh pr create` and `gh api` |
| In a repository you cannot push to, only the approved commit is pushed, to your fork | The same hook |
| No code before a plan that needs your approval has it | `check_task.py`, which the instructions run |
| A ticket's branch is the only one its worktree is pushed to, never by force | The same hook |
| While a session works on a ticket: no merge, no push to a main branch or by force, no Tutor, Docker or `migrate` command that changes your running site | The same hook |
| No deploy | Instructions only |

**The hook catches a skipped step, not every way out.** Claude writes the results and records your approvals, so read the evidence. It does
not see a command inside a script or a saved Git alias, one made with another tool (a GitHub MCP server, for example), or a worktree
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
