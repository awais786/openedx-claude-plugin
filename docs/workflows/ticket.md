# Ticket workflow

[← Back to the README](../../README.md)

`/openedx:ticket <issue link>` takes one Open edX ticket to a tested draft pull request. You can also type the ticket's text. It works on
its own, and stops only when it is blocked, the ticket is really unclear, or the work needs your approval.

## Components

| Component | Type | Role |
|---|---|---|
| [`ticket`](../../skills/ticket/SKILL.md) | Skill, started by you only | Runs the eight steps below in the main session, under your permission prompts |
| [`project-intelligence`](../../skills/project-intelligence/SKILL.md) | Skill, hidden | When `CLAUDE.md` has no map: maps the installation, its repositories and the platform checkout. The map goes into `CLAUDE.md` only after your yes, at the end ([Memory](../memory/README.md)) |
| [`knowledge`](../../skills/knowledge/SKILL.md) | Skill, hidden | Reads the team notes in `.tutor-agent/` in step 2 and checks them against the code; in step 8, after your yes, opens a draft pull request with a lesson or a correction |
| [`research`](../../skills/research/SKILL.md) → [`tutor-research-agent`](../../agents/tutor-research-agent.md) | Skill → Agent | Step 3: read-only research in a fresh context ([Research](research.md)) |
| [`test-run`](../../skills/test-run/SKILL.md) → [`tutor-test-agent`](../../agents/tutor-test-agent.md) | Skill → Agent, Sonnet | Steps 5 and 6: runs tests, lint and migration checks in a fresh Tutor container and returns a short summary |
| [`e2e`](../../skills/e2e/SKILL.md) | Skill in a context of its own, Sonnet | Step 6: the requirements against a throwaway LMS and Studio from the worktree ([End to end](e2e.md)) |
| [`review`](../../skills/review/SKILL.md) | Skill | Step 6: the built-in `code-review` at high, findings checked ([Review](review.md)) |
| [`pr-feedback`](../../skills/pr-feedback/SKILL.md) | Skill | After step 7: what reviewers wrote, checked and decided with you; then the ticket goes on from step 5 ([Feedback](pr-feedback.md)) |

## Flow

```
                    ┌──────────────────────────────────────┐
                    │  /openedx:ticket <issue link>        │
                    └──────────────────┬───────────────────┘
                                       ▼
  1 Understand   requirements, gaps, risk (low to critical)
                                       ▼
  2 Learn        CLAUDE.md map ── project-intelligence (first run)
                 team notes ───── knowledge
                                       ▼
  3 Research     research ──► tutor-research-agent (read-only, Sonnet)
                 main session checks the key lines, writes the plan
                                       ▼
               ┌───────────────────────────────────────────┐
               │ ► STOP if high risk: comment on the ticket │
               │ ► STOP if the ticket is from outside, or   │
               │   you cannot push: you approve the plan    │
               └───────────────────────┬───────────────────┘
                                       ▼
  4 Branch       new worktree in <workspace>/.worktrees/
                                       ▼
  5 Build        failing tests first, then the code (your session, its model)
                 test-run ──► tutor-test-agent (Sonnet): runs them, returns a summary
                                       ▼
  6 Check        review ──► built-in code-review (high)
                 try to break it, fix what was found
                 full suite, lint, migrations ── test-run ──► tutor-test-agent
                                       ▼
    End to end   e2e ──► throwaway LMS and Studio: required, on the final code
                                       ▼
  7 Pull request ► STOP if you cannot push: you approve the exact commit
                 push the new branch, open a draft PR with proof
                                       ▼
  8 Remember     offers a lesson at the end; saved only after your yes
```

## Where it stops for you

It goes from the ticket to a draft pull request without asking whether to go on. It stops only when:

- **It is blocked:** tests or the end-to-end servers cannot run, a command was refused, or a check failed three times. A check
  that could not run needs your waiver; you are asked once for all of them. A change to `.md` and `.rst` files only needs no
  waiver for unit tests and end to end.
- **The ticket is really unclear:** the answer changes what gets built, and the code and notes do not give it. Smaller gaps
  become assumptions, listed in the plan and the PR.
- **The work needs approval:**
  - **high risk** (login, permissions, payments, certificates, grades, learner data, migration code, settings): Claude writes a
    comment for the ticket that tags its reporter, and you choose Post, Change or Skip (decide yourself). Run
    `/openedx:ticket` again once the reporter has answered; it still needs your approval of the plan before any code. An
    approval holds for that plan version only;
  - **critical** (a destructive or irreversible production operation): you get a written proposal, and it never runs;
  - **a ticket from outside the project** (not an owner, member or collaborator): you approve the plan, at any risk;
  - **a repository you cannot push to:** you approve the plan, and the exact commit before it is published.
- **Someone else's work is in the way:** commits it did not make, or a branch or PR that already covers the ticket.

`check_task.py` must also print `ok` before steps 4 and 7 (see below). A lesson or a project map is offered at the end, and saved
only after your yes.

## Leave it running

Claude Code's permission prompts are separate from these stops. In
[auto mode](https://code.claude.com/docs/en/permission-modes) Claude Code reviews each action itself instead of asking you:

    claude --permission-mode auto

Then start `/openedx:ticket <issue link>`. When nobody answers a question, the run saves it in the ticket's task folder and
ends; start the same ticket again to answer it. Nobody has measured a whole unattended run yet: watch the first few.

It never merges, deploys, force-pushes, or touches the running site or your own checkout.

## The task folder

`.tutor-agent/local/tasks/<repository>-<issue>/` in the workspace root holds:

| File | What it is |
|---|---|
| `task.json` | Where the ticket is: state, risk, plan version, requirement ids, stages done or skipped (with the reason), approvals, waivers, the worktree's branch and commit, and each step's cost |
| `plan.md` | The plan from step 3, starting with `Plan version: N` |
| `verification.json` | A result for every requirement and check: `PASS`, `FAIL`, `BLOCKED`, `NOT_APPLICABLE` or `NOT_RUN`, with the evidence or the reason, and the commit they are for: a newer commit needs a new run |
| `runs/` | Each recorded run: its command, exit code, commit, the files it ran on, and its whole log |
| `review.json` | Every review finding, and whether it was fixed, rejected or left, with the reason |
| `ask.md`, `e2e.md` | The ticket comment and the end-to-end report |
| `e2e-run.log`, `e2e-checks.cjs` | The end-to-end output, and the checks that ran in Chrome |
| `corrections.md` | One line for each mistake: what was wrong, what was right, and the cause. `plugin:` marks a problem with the plugin itself |
| `map.md`, `lesson.md` | The installation map, and the lesson or correction, until you say yes or no to saving them |
| `pr.md` | The pull request's text, when it needs your yes |

**Resume:** run `/openedx:ticket` on the same ticket again. It reads `task.json`, checks that the worktree has not moved,
reads new ticket comments, and goes on from the first stage that is not done, without redoing finished research or code. When the
pull request is open, it reads the review and takes a change through the checks again.

**The checker,** `skills/ticket/check_task.py`, stops the run when the files say it must:
- before step 4: a high-risk plan without the reporter's answer and your approval for its current version, a ticket from
  outside the project or for a repository you cannot push to without your approval, critical risk, a ticket that is waiting or blocked,
  no requirements, no record of whether you can push to the repository, or a plan without a complete "Memory consulted" section; research that is not
  done or skipped with a reason; or a plan that rests on a fact nobody checked, unless you waive it ([the rules](../../skills/ticket/research.md));
- before step 7: a `FAIL`; a requirement, unit tests, lint, review or end to end that is not `PASS` and that you have not
  waived; `PASS` that its recorded run does not show (next paragraph); a review finding that is not settled; code changed although research was skipped; an unfinished stage, or a skipped build or check; results or a review for an older commit; or commits the run did not make. For a
  repository you cannot push to, also your approval of the exact commit.
  A waived result is named in the PR, which then never says "fully verified".

**The evidence,** `skills/ticket/evidence.py`. It runs the tests and lint itself and keeps the log, so a `PASS` rests on a run and not on what Claude
says of it. The checker opens that run: it must be on the exact commit, with a log that shows the test passing. The same test must have failed on
the code from before the change, with only test files added. The proof table in the PR is printed from the same records:

| In the table | Means |
|---|---|
| Verified PASS | A recorded run on this commit passed. For a requirement, its test also failed without the change |
| PASS, but ... | It passed, and the test passes or cannot run without the change, or there is no test, for the reason given |
| PASS as reported | A log or a review that Claude wrote down: read it |
| Verified FAIL, NOT_RUN, BLOCKED, SKIPPED | As it says. A failure cannot be waived |
| WAIVED (...) | It did not pass, and you accepted that |

**The suite and the lint are the repository's own:** the commands are saved when the ticket starts, each with the CI line it comes from, and a run of
only some tests, or of another command, does not count. Claude saves them, so look at the source in the table.

**What it cannot show:** whether a test asks the right question. A test that mocks a new function can fail before the change, pass after it, and prove
nothing. The review is asked to look for that, and so should you. Nor does it stop somebody who writes the records by hand.
**A ticket started before 0.17.0** has no records: run its checks again, and its tests once on the old code.

**The hook,** `skills/ticket/pr_guard.py`, runs the second check before a `git push`, `gh pr create` or `gh api` call that publishes a ticket's
branch, and blocks the command when something is missing, or when the ticket's `task.json` is damaged. That file is
written only by `skills/ticket/save_task.py`, so a crash cannot cut it off. It catches a skipped step and a result without a run behind it, not a forged one: read the
evidence in the PR.

It also blocks what a run must never do. A ticket's worktree is pushed only to the ticket's own branch, never by force, and only with the commit that was checked. And from the first
stage until the ticket is `COMPLETED`, the session that runs it cannot merge or approve, make a pull request ready, open one
that is not a draft, push to a main branch or by force, empty a database with `flush`, `sqlflush` or `reset_db`, or change the running site: `tutor ... launch`, `stop`, `restart` or `do`, `tutor config save`, `docker stop`, `migrate` and the like. The throwaway
`e2e-` servers, and a Tutor root in a temporary folder, are left alone. When such a command is needed, run it in a terminal of your own.
On somebody else's project a comment is posted only when you approved its exact text. A session that resumes a ticket is limited from its first step.
When the hook itself fails, it blocks: without `python3`, no Bash command or edit runs (Claude Code 2.1.295 or later).
Until then that session also edits files of a repository only under `.worktrees/`, never in the checkouts your site runs. `CLAUDE.md` and
`.tutor-agent/` are left alone, and a file that a Bash command writes is not seen.
In no session does Claude edit a ticket's `task.json`, `review.json`, `feedback.json` or `runs/` with its edit tools: only the plugin's scripts write them.
Claude does write `verification.json`, and the check compares it with the recorded runs.
Sessions without a ticket are not limited. The ticket becomes `COMPLETED` when you run it again after its pull request was merged: `save_task.py`
asks GitHub, and saves it only then. After a `CANCELLED` ticket its session stays limited: start a new one for other work.

## Clean up

The run does not remove its worktree. Once the pull request is merged or closed, ask Claude to remove it, or do it yourself:

    git -C <repository> worktree remove <workspace>/.worktrees/<repository>-<issue>

Until then keep the worktree and the task folder: resuming needs both, and without the task folder the hook does not check a push. Keep
`.worktrees/` and `.tutor-agent/local/` out of Git.

## See where a ticket is

`skills/ticket/ladder.py` turns `task.json` into one line:

    #10  ✔ define → ✔ learn → ✔ research → ✔ plan → ✔ worktree → ▶ build → ○ check → ○ e2e → ○ pr → ○ remember

The ladder has ten stages for the eight steps: `research` and `plan` are both step 3, `check` and `e2e` both step 6.

`✔` done, `–` skipped, `▶` now, `⏸` waiting for people, `○` to do. One script, `skills/ticket/stage.py`, ends a stage and starts
the next: it saves the times, the state and the cost, runs the checker before the worktree, the build and the pull request, and prints
this line.

When a run ends or stops for you, Claude shows the whole ladder once (`ladder.py <task folder> --final`), for example:

    Ticket #10
    ✔ define       3 min  $0.21
    ✔ learn        2 min  $0.18
    ...
    ✔ pr           4 min  $0.35
    – remember            skipped: nothing new to keep
    Total: $6.90, an estimate at API prices
    Pull request: https://github.com/<owner>/<repo>/pull/11

The times include waiting for you. To keep the one-line ladder
at the bottom of the terminal, add this to `~/.claude/settings.json`, with the path of your clone of this repository (the
installed plugin's folder changes with each version):

    "statusLine": {"type": "command", "command": "python3 \"<clone>/skills/ticket/ladder.py\""}

It shows the ticket the session runs, otherwise the newest unfinished ticket of the workspace, otherwise nothing.

## Cost

Each step's cost is saved in `task.json` under `cost`: the main session and each agent, tokens and an estimate in dollars
at API list prices (`skills/ticket/task_cost.py`; on a subscription it is not a bill). Run it yourself for any session:
`python3 skills/ticket/task_cost.py --session <id> --workspace <folder>`.

One full run of 0.14.0, a README change in a private repository, cost about $4.50 and took 19 minutes, 6 of them waiting for CI:

| Part | Cost |
|---|---|
| Reading the ticket, the project and the notes | $0.59 |
| Research, by an agent on Sonnet, and checking its report | $0.90 |
| Plan, worktree and writing | $0.30 |
| Checks: tests, lint, and the code review at `high`, which found the only two mistakes | $2.43 |
| Pull request and lesson | $0.32 |

It had no end-to-end run and no unit tests. Two tickets with code, on older versions, cost about $8 and $21 up to the pull request, and the second
$11 more for the fixes after its review. Most of the cost is code Claude reads: keep tickets small and start a new session
per ticket.
