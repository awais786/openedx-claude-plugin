# Code: from an issue to a tested pull request, with Claude Code

A Claude Code plugin with two separate workflows. Each takes one issue to a **draft** pull request, with tests, a code review and a
record of what was proved and what was not. You review it, mark it ready and merge it: the plugin never merges or deploys.

## Which one do I use?

| Your project | Command | Pull request |
|---|---|---|
| **Open edX with Tutor:** the platform, an MFE, an XBlock, Tutor or a plugin, your team's or a public repository | `/openedx:ticket <issue link>`, or the ticket's text | A draft in your repository; from your fork when you cannot push there |
| **Any other open source project** that installs and tests in one container | `/openedx:opensource <owner>/<repo>` to choose an issue, or `<issue link>` | A draft from your fork |

Not sure what to work on? `/openedx:issues <owner>/<repo>` recommends up to three free issues, in Open edX too, and changes nothing.

## Before you install

| You need | Open edX | Open source |
|---|---|---|
| Claude Code, Git, Python 3.9 or later as `python3`, and `gh`, logged in | Yes | Yes |
| Docker, running | Yes | Yes |
| Tutor, with your development site running: tests and end-to-end checks may use its databases | Yes | No |
| An `edx-platform` checkout at your site's release, only read | Yes; the first run finds it, or asks | No |
| Google Chrome, Node.js and `playwright` | Only when an MFE changes | No |

Python is needed even if you never run a workflow: the plugin checks every Bash command with a small script.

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
/plugin install openedx --marketplace awais786/code-agent
```

On an older Claude Code, in a terminal: `claude plugin marketplace add awais786/code-agent`, then
`claude plugin install openedx@code-agent`. Restart Claude Code, type `/openedx:`, and you should see the commands.

- **Update:** `claude plugin marketplace update code-agent`, then `claude plugin update openedx@code-agent`, and restart.
- **Remove:** `claude plugin uninstall openedx@code-agent`.
- **From before 0.11** (`/openedx:ticket`): first `claude plugin uninstall openedx@openedx-claude-plugin`, then
  `claude plugin marketplace remove openedx-claude-plugin`.

## Your first run

Keep Claude Code's permission prompts on, and watch the first runs.

**Open edX.** Start in your workspace, the folder that holds your repositories, with your Tutor environment active:

```bash
cd <your workspace> && claude
```

```text
/openedx:ticket https://github.com/<owner>/<repo>/issues/<number>
```

The first run maps your installation and offers, at the end, to save the map in your `CLAUDE.md`.

**Open source.** Start in a separate folder, never in your Open edX workspace:

```bash
mkdir -p ~/oss && cd ~/oss && claude
```

```text
/openedx:opensource <owner>/<repo>
```

**To go on later,** run the same command on the same issue: after your answer, a closed session, or a review of the pull request.
It continues where it stopped, and posts no answer without your yes.

## What happens

| Step | `/openedx:ticket` | `/openedx:opensource` |
|---|---|---|
| 1 | **Understand:** requirements, gaps, risk | **Choose the issue:** free, wanted, and allowed by the project's rules |
| 2 | **Learn** your installation and your team's notes | **Learn** the project from its guide and CI; clone it, and prove that its tests run |
| 3 | **Research and plan** | **Reproduce,** research and plan |
| 4 | **Worktree:** a separate copy to work in | **Start,** once the plan is approved |
| 5 | **Build:** failing tests first, then the code | The same, in the sandbox |
| 6 | **Check:** tests, lint, review, then **end to end** on a throwaway LMS and Studio | **Check:** tests, lint, review, and the reproduction again |
| 7 | **Draft pull request** | **Draft pull request** |
| 8 | **Remember:** offers a lesson for the team | **After it is open:** the maintainers' review |

| It stops for you | `/openedx:ticket` | `/openedx:opensource` |
|---|---|---|
| To choose the issue, and before downloads | No | Always |
| To approve the plan | High risk, a ticket from outside the project, or a repository you cannot push to | Always |
| Before anything is public | When you cannot push there: for that exact commit | Always, for that exact commit |
| When it is blocked, or a check could not run | Yes | Yes |

All the details: [Open edX](docs/workflows/ticket.md), [open source](docs/workflows/opensource.md).

## Other commands

| Command | What it does | Changes anything? |
|---|---|---|
| `/openedx:issues <owner>/<repo>` | Recommends up to three issues worth doing | No |
| [`/openedx:research <question>`](docs/workflows/research.md) | Answers a question about the code, with `path:line` references | No |
| [`/openedx:review <PR link>`](docs/workflows/review.md) | Runs Claude Code's `/code-review` at high, and checks the plugin's guidelines | Posts only the findings you pick |
| [`/openedx:e2e <worktree>`](docs/workflows/e2e.md) | Open edX only: checks a change on a throwaway LMS and Studio | Test data in your dev database, deleted at the end |
| [`/openedx:dashboard`](docs/workflows/dashboard.md) | A local page of this workspace's sessions and agents | No |

## How it works

- **Research** runs in a read-only agent on Sonnet: it can read and search files, nothing else.
- **Tests and lint** run in a second agent on Sonnet: in new Tutor containers for Open edX, in the sandbox for open source.
- **Plans and code** are written in your own session, on its model, under your permission prompts.
- **Project Intelligence** (Open edX only) maps your release, plugins, repositories and test commands. It starts by itself when
  `CLAUDE.md` has no map. To refresh it, ask: "refresh the Open edX installation map".
  More in [Project knowledge](docs/project-knowledge.md), with the notes your team can share.
- **End to end** (Open edX only) cannot test a database migration, or the platform's own JavaScript and Sass: it reports those as
  blocked, and asks for your waiver.
- **CodeGraph is not used,** and no other code index: in a [small trial](docs/workflows/research.md#why-there-is-no-code-index) it made research no
  cheaper and no clearly better.

The agents are called `tutor-...`, and the folder `.tutor-agent`, in both workflows: the plugin began with Open edX only.

### What it leaves in your workspace

| Path | What it is |
|---|---|
| `.tutor-agent/local/tasks/` | One folder for each issue: the plan, the results and the approvals |
| `.tutor-agent/local/projects/` | What it learned about each open source project |
| `.worktrees/` | One working copy for each issue |
| `.clones/` | Clean clones of open source projects |

Keep them out of Git. Keep an issue's folders until its pull request is merged or closed: resuming and the push check need them.

## Safety

| Limit | Enforced by |
|---|---|
| Only you can start the two workflows | Claude Code |
| The research agent cannot edit, run or post anything | Claude Code: its list of tools |
| No push or pull request from an issue's worktree after a failed check, or with a missing one that you did not waive | A hook, on `git push`, `gh pr create` and `gh api`. A failure cannot be waived |
| In somebody else's project, only the approved commit is pushed, to your fork | The same hook |
| An open source project's code sees only its own worktree and clone. The network is on only while it installs | `sandbox.py`; that it is always used is an instruction |
| No code before a plan that needs your approval has it | `check_task.py`, which the instructions run |
| No merge, deploy, force push or change to your running site | Instructions only |

**The hook catches a skipped step, not every way out.** Claude writes the results and records your approvals, so read the evidence. It does
not see a push inside a script or a saved Git alias, one made with another tool (a GitHub MCP server, for example), or a worktree
whose task folder was deleted.

## Status and cost

Neither workflow has been measured from start to finish. The sandbox was tried on macOS, not on Linux.

Expect about **$7 and 25 minutes an Open edX ticket,** at API prices: an estimate from parts measured on one ticket. A review alone is
about $1.50. `/openedx:opensource` has not been measured. Each run saves what it cost; see [the numbers](docs/workflows/ticket.md#cost).

## When something goes wrong

| You see | Do |
|---|---|
| No `/openedx:` commands | Restart Claude Code; check with `claude plugin list` |
| A push is refused with a list of problems | It is the hook. Let Claude fix what is listed, or answer its question |
| `The image ... is not on this machine, or Docker is not running` | Start Docker, or say yes to the download |
| `STOP: a Git repository is inside the worktree` | Run no `git` command there; look at the path it names first |
| `STOP: a link in the worktree leads to a file or folder of this machine` | Edit nothing in the worktree until you removed that link |
| End to end finds `e2e-` containers, or ports 8100 and 8101 in use | Another run is going on, or was cut off: check before you stop it |

## Changing the plugin

```bash
claude --plugin-dir /path/to/this/folder                 # run your copy
claude plugin validate .
(cd skills/ticket && python3 -m unittest)               # the checker, hook, sandbox and workflow pages
python3 skills/dashboard/test_serve.py
node --test skills/e2e/test_browser.cjs
```

GitHub runs all but the first two on every pull request. To release, raise `version` in both files under `.claude-plugin/`: without it,
installed copies may not update.

| Folder | What is in it |
|---|---|
| [`skills/`](skills/README.md) | The workflows and their helpers, one folder each. The shared scripts are in `skills/ticket/` |
| `agents/` | The research and test agents |
| `hooks/` | The check before a push |
| [`docs/`](docs/README.md) | One page for each workflow |

MIT license: [LICENSE](LICENSE).
