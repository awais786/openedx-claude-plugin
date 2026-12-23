# Open edX plugin for Claude Code

Give it an Open edX ticket: it researches the code, shows you a plan, writes the change with tests, and opens a draft pull
request. For projects that run Open edX with Tutor.

## Set up (once)

1. Have `gh` logged in, Docker running and your Tutor environment active.
2. Have an `edx-platform` checkout at the release your site runs, for Claude to read. It never changes the site. Anywhere
   works: the first run asks where it is, offers to clone it if you have none, and records the path in your `CLAUDE.md`.
   You never give paths again, for it or for your own repositories:

   ```bash
   git clone --depth 1 --branch "$(tutor config printvalue EDX_PLATFORM_VERSION)" \
     "$(tutor config printvalue EDX_PLATFORM_REPOSITORY)" ../edx-platform
   ```

3. Install the code index tool: `npm install -g @colbymchenry/codegraph`
4. Install the plugin. In Claude Code, type:

   ```text
   /plugin install openedx --marketplace awais786/openedx-claude-plugin
   ```

   On an older Claude Code: `claude plugin marketplace add awais786/openedx-claude-plugin`, then
   `claude plugin install openedx@openedx-claude-plugin`.

5. Start Claude Code from your workspace (the folder that holds your repositories): `cd <your workspace> && claude`
6. Type `/openedx:index setup` to build the code index (see [The code index](#the-code-index)). Then start Claude Code again.

## Use it: four commands

| Command | What it does | Changes anything? |
|---|---|---|
| `/openedx:ticket <issue link>` | Takes the ticket all the way to a draft pull request | Yes: a new branch and a draft PR |
| `/openedx:research <question>` | Answers a question about the code, with file and line references | No |
| `/openedx:review <PR link>` | Checks a PR against its ticket, approved plan and the developer's replies, with a fresh reviewer | Posts only the findings you pick |
| `/openedx:index` | Shows whether the code index is up to date and what it covers | Only if you say yes |

That is all you need. The rest of this page explains what happens and how it works.

## What happens in a ticket

```text
/openedx:ticket https://github.com/<org>/<repo>/issues/<number>

  1 Understand    what the ticket asks, what is unclear, how risky it is
  2 Learn         your project: release, repositories, team notes; updates the code index
  3 Research      reads the code (read-only) and writes a plan
                  ► STOPS for risky tickets (login, payments, certificates, data, settings):
                    you approve, change or stop the plan
  4 Branch        a new branch in <workspace>/.worktrees/, never your own checkout
  5 Build         tests first, then the code, tested in a fresh Tutor container
  6 Check         full test suite, lint, code review, edge cases,
                  and a fresh review against the requirements and plan
  7 Pull request  pushes the new branch and opens a draft PR with proof for each requirement
  8 Remember      ► suggests a lesson for the team notes; saved only if you say yes
```

It also stops to ask when the ticket is unclear in a way that changes the work, or when a check fails three times. With
Claude Code's normal permission prompts on, you also confirm each push and command yourself.

A ticket costs about **$5 and 15 to 20 minutes** (measured on example/campus-plugin#25).

**It never** merges, deploys, force-pushes, or touches the running site or your own checkout. You review and merge the PR.

## The code index

The code index is a local map of your code: every function and class, and what calls what. The research step looks code up
in it first, so it finds the right places quickly across all your repositories.

### Why use it

- **Fewer lookups.** On ticket #9 the research needed 57 lookups with the index and 83 without, and the plan cost $1.60
  instead of $1.85.
- **Who calls what, in one step.** "Every caller of this function" or "every receiver of this event" comes from the map,
  where a text search can miss calls made under another name.
- **A health check of your workspace.** The report shows which repositories are searched and which are missing or extra.
  On the first real workspace it found a repository that is not installed but has the same app name as the installed one,
  which could have sent research to the wrong code.
- **No cost and no upkeep.** It is built and updated on your machine, without Claude tokens, and updates itself.

Honest limit: across two tickets the saving was not steady (one 14% cheaper, one 46% dearer). Without an index everything
still works, using text search.

### How to run it

| What | How | Time |
|---|---|---|
| Install the tool, once per machine | `npm install -g @colbymchenry/codegraph` | 1 minute |
| Build the index, once per workspace | `/openedx:index setup`: shows the `.gitignore` lines it will add (secrets, virtual environments, logs and worktrees stay out) and builds after your yes. Then start Claude Code again | Seconds for plugin repositories; about 20 minutes if `edx-platform` is inside the workspace |
| See its state, any time | `/openedx:index` | 20 seconds |
| Keep it up to date | Nothing to do: it updates as files change, and every `/openedx:ticket` syncs it in step 2 | Seconds |
| After adding, moving or removing a repository | `/openedx:index rebuild` | Like the first build |

Or by hand, in the workspace: `codegraph init .` to build, `codegraph sync` to update, `codegraph status` to see it.

---

## How it works inside

For people who want to understand or change the plugin.

### The parts

| Part | What it is | File |
|---|---|---|
| `ticket` | The workflow above, as instructions Claude follows | [`skills/ticket/SKILL.md`](skills/ticket/SKILL.md) |
| `research` | The button that starts the research worker and returns its report | [`skills/research/SKILL.md`](skills/research/SKILL.md) |
| `tutor-research-agent` | The research worker: a second Claude that can only read | [`agents/tutor-research-agent.md`](agents/tutor-research-agent.md) |
| `review` | Collects a PR's ticket, plan, replies and diff, starts the review worker, shows its findings | [`skills/review/SKILL.md`](skills/review/SKILL.md) |
| `review-run` | The button that starts the review worker (hidden) | [`skills/review-run/SKILL.md`](skills/review-run/SKILL.md) |
| `tutor-review-agent` | The review worker: a second Claude that can only read, and sees only the review folder | [`agents/tutor-review-agent.md`](agents/tutor-review-agent.md) |
| `index` | Checks, sets up and rebuilds the code index | [`skills/index/SKILL.md`](skills/index/SKILL.md) |
| `project-intelligence` | Maps your installation into `CLAUDE.md` the first time (hidden: the workflow runs it) | [`skills/project-intelligence/SKILL.md`](skills/project-intelligence/SKILL.md) |
| `knowledge` | Reads and adds team notes in `.tutor-agent/` (hidden: the workflow uses it) | [`skills/knowledge/SKILL.md`](skills/knowledge/SKILL.md) |
| `codegraph` server | Lets the research worker search the code index | [`.mcp.json`](.mcp.json) |

More on each skill in [`skills/README.md`](skills/README.md). There is no README in `agents/`: Claude Code would load it as
an agent.

### The research worker

Step 3 hands the research to a separate worker, `tutor-research-agent`:

- **It can only read.** Its tools are Read, Grep, Glob and the code index. Claude Code enforces that list, so it cannot edit
  files, run commands or push, even by mistake.
- **It works apart.** It starts fresh and gets only the ticket and project facts. The code it reads stays out of the main
  session, which keeps the main session small.
- **It is cheaper.** It runs on Sonnet, about a third of the planning cost.
- **It always answers in the same sections** (Summary, Path, Where the change belongs, Other ways in, Tests, Rollout, Open
  questions, Not checked, Confidence), each claim with a `path:line`. The main session then checks the key lines itself.

The `research` skill is only the button that starts the worker. It exists because a skill can always be started, while
Claude cannot always start an agent directly (in `claude -p` runs it could not).

### The review worker

`/openedx:review` (also step 6 of a ticket) gathers a review folder: the ticket, the approved plan and its decisions, the
PR text with every comment and review thread, the diff, and a checkout at the PR's head. A fresh worker,
`tutor-review-agent`, reads only that folder and the code: it never sees how the change was built. It answers one
question, **does this PR do what was asked, in the way that was agreed?**, with a table per requirement, decision and
reply, and findings marked blocker, major or minor. Like the research worker it can only read, on Sonnet. The built-in
`/code-review` still looks for bugs; this one does not repeat it. Nothing is posted until you pick findings and say yes.

### The code index

The worker looks code up in a [codegraph](https://github.com/colbymchenry/codegraph) index first, then confirms with Read.
Without an index it uses Grep. The index is a local database in `<workspace>/.codegraph/`; it costs no Claude tokens.

| When | What happens |
|---|---|
| Once | `/openedx:index` asks, adds `.gitignore` lines (secrets, virtual environments, logs, worktrees stay out), builds it |
| Every session | The plugin starts the codegraph server, which re-indexes files as they change |
| Step 2 of every ticket | `codegraph sync` picks up pulls and new clones, then a short report |
| You add or remove a repository | `/openedx:index rebuild`, after your yes |

The report looks like this:

```text
Code index: ready, synced (527 files)
  Indexed:  campus-features-app 208, frontend-app-campus-admin 64, tutor-contrib-campus 45, ...
  Missing:  edx-platform (outside the workspace; research reads it with Grep)
  Extra:    campus-adminpanel 64, superpowers 33 (separate repositories the site does not run)
```

Good to know:

- Only the workspace is indexed. If `edx-platform` lives elsewhere, the worker reads it with Grep, which works fine.
- A separate git repository inside the workspace cannot be kept out with the workspace `.gitignore`; move it out if its code
  clutters results. Worktrees can be kept out.
- After changing `.gitignore`, rebuild: a sync does not remove files.
- So far the index has not clearly saved money (one ticket 46% dearer, one 14% cheaper). Details in `experiments/05-codegraph/`.
- codegraph sends anonymous usage statistics unless you run `codegraph telemetry off`.

### What is enforced, and what is only instructions

| Limit | Enforced by |
|---|---|
| The research and review workers cannot edit, run anything or post | Their tools lists, checked by Claude Code |
| Only you can start `/openedx:ticket` | `disable-model-invocation: true` |
| No merge, deploy, force push or running-site changes; the stops for your approval | The instructions only, so keep Claude Code's permission prompts on |

### Cost details

Planning only, ticket #18, main session on Opus 5.5:

| Setup | Cost | Time |
|---|---|---|
| No research worker | $1.70 | 4 min |
| Research worker on Opus | $2.96 | 6 min |
| **Research worker on Sonnet (current)** | **$1.41** | **4 min** |

Whole ticket (tutor-contrib-campus #9): planning $1.60, then building, tests, review and PR text $3.51, 13 minutes. Most of the
cost is code Claude reads: keep tickets small and start a new session per ticket. All trials are in `experiments/`.

### Changing the plugin

Run your copy instead of the installed one: `claude --plugin-dir /path/to/this/folder`. Check it with
`claude plugin validate .`, and raise `version` in both files under `.claude-plugin/` when you release a change.

### Repository layout

```text
.claude-plugin/plugin.json   the plugin's name and version
.claude-plugin/marketplace.json  lets people install it from this repository
.mcp.json                    starts the codegraph server
skills/                      one folder per skill, see skills/README.md
agents/                      the research worker
docs/                        design notes and plans, see docs/README.md
experiments/                 trials of the workflow and their results
LICENSE                      MIT
```
