# Ticket workflow

[← Back to the README](../../README.md)

`/openedx:ticket <issue link>` takes one Open edX ticket to a tested draft pull request. You approve the plan; Claude does
the rest and stops where a person has to decide.

## Components

| Component | Type | Role |
|---|---|---|
| [`ticket`](../../skills/ticket/SKILL.md) | Skill, started by you only | Runs the eight steps below in the main session, under your permission prompts |
| [`project-intelligence`](../../skills/project-intelligence/SKILL.md) | Skill, hidden | First run only: maps the installation, its repositories and the platform checkout into `CLAUDE.md` |
| [`knowledge`](../../skills/knowledge/SKILL.md) | Skill, hidden | Reads the team notes in `.tutor-agent/` in step 2; saves a lesson in step 8 after your yes |
| [`research`](../../skills/research/SKILL.md) → [`tutor-research-agent`](../../agents/tutor-research-agent.md) | Skill → Agent | Step 3: read-only research in a fresh context ([Research](research.md)) |
| [`test-run`](../../skills/test-run/SKILL.md) → [`tutor-test-agent`](../../agents/tutor-test-agent.md) | Skill → Agent, Sonnet | Steps 5 and 6: runs tests, lint and migration checks in a fresh Tutor container and returns a short summary |
| [`e2e`](../../skills/e2e/SKILL.md) | Skill, Sonnet | Step 6: the requirements against a throwaway LMS and Studio from the worktree ([End to end](e2e.md)) |
| [`review`](../../skills/review/SKILL.md) | Skill | Step 6: the built-in `code-review` at high, findings checked ([Review](review.md)) |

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
               └───────────────────────┬───────────────────┘
                                       ▼
  4 Branch       new worktree in <workspace>/.worktrees/
                                       ▼
  5 Build        failing tests first, then the code (Opus, your session)
                 test-run ──► tutor-test-agent (Sonnet): runs them, returns a summary
                                       ▼
  6 Check        full suite, lint, migrations ── test-run ──► tutor-test-agent
                 review ──► built-in code-review (high)
                 try to break it, prove each requirement
                                       ▼
    End to end   e2e ──► throwaway LMS and Studio: required, on the final code
                                       ▼
  7 Pull request push the new branch, open a draft PR with proof
                                       ▼
  8 Remember     ► suggest a lesson; saved only after your yes
```

## Where it stops for you

- **Step 1:** a gap in the ticket that changes the work, or work that looks already done.
- **Step 1:** the risk level: low (docs, tests, isolated fixes) and medium (normal application changes) go on; high is
  below; critical (a destructive or irreversible production operation) gets a written proposal and never runs.
- **Step 3:** high risk (login, permissions, payments, certificates, grades, learner data, migration code, settings), or a
  question only the reporter can answer: Claude writes a comment for the ticket that tags its reporter, with the findings,
  the questions and its recommendations. You see it first and choose Post, Change or Skip (decide yourself). After
  posting it stops; run `/openedx:ticket` again once the reporter has answered, and it reads the reply and goes on, with
  your approval of the plan before any code. Your approval is saved for that plan version only: a changed plan asks again.
- **Before step 4 and step 7:** `check_task.py` must print `ok` (see below).
- **Steps 5 and 6:** a check that fails three times.
- **Step 3:** a ticket written by someone outside the project (not an owner, member or collaborator): you approve the plan
  before any code, at any risk level.
- **Before the pull request:** tests, lint, review, end to end or a requirement could not run, or does not apply. Only your
  waiver lets the ticket go on; you are asked once for all of them.
- **Step 8:** before saving a lesson.
- **Every push and command:** Claude Code's own permission prompts, if you keep them on.

It never merges, deploys, force-pushes, or touches the running site or your own checkout.

## The task folder

`.tutor-agent/local/tasks/<repository>-<issue>/` in the workspace root holds:

| File | What it is |
|---|---|
| `task.json` | Where the ticket is: state, risk, plan version, requirement ids, stages done or skipped (with the reason), approvals, waivers, the worktree's branch and commit, and each step's cost |
| `plan.md` | The plan from step 3, starting with `Plan version: N` |
| `verification.json` | A result for every requirement and check: `PASS`, `FAIL`, `BLOCKED`, `NOT_APPLICABLE` or `NOT_RUN`, with the evidence or the reason, and the commit they are for: a newer commit needs a new run |
| `ask.md`, `e2e.md` | The ticket comment and the end-to-end report |

**Resume:** run `/openedx:ticket` on the same ticket again. It reads `task.json`, checks that the worktree has not moved,
reads new ticket comments, and goes on from the first stage that is not done, without redoing finished research or code.

**The checker,** `skills/ticket/check_task.py`, stops the run when the files say it must:
- before step 4: a high-risk plan without the reporter's answer and your approval for its current version, a ticket from
  outside the project without your approval, critical risk, a ticket that is waiting or blocked, or no requirements;
- before step 7: a `FAIL`; a requirement, unit tests, lint, review or end to end that is not `PASS` and that you have not
  waived; `PASS` without evidence; an unfinished stage; results or a review for an older commit; or commits the run did not make.
  A waived result is named in the PR, which then never says "fully verified".

**The hook,** `skills/ticket/pr_guard.py`, runs the second check before a `git push` or `gh pr create` from a ticket's
worktree, and blocks the command when something is missing, or when the ticket's `task.json` is damaged. That file is
written only by `skills/ticket/save_task.py`, so a crash cannot cut it off. It catches a skipped step. It does not prove the results: Claude
writes them, so read the evidence in the PR.

## See where a ticket is

`skills/ticket/ladder.py` turns `task.json` into one line:

    #10  ✔ define → ✔ learn → ✔ research → ✔ plan → ✔ worktree → ▶ build → ○ check → ○ e2e → ○ pr → ○ remember

`✔` done, `–` skipped, `▶` now, `⏸` waiting for people, `○` to do. One script, `skills/ticket/stage.py`, ends a stage and starts
the next: it saves the times, the state and the cost, runs the checker before the worktree and the pull request, and prints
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

Measured on tutor-contrib-campus #9 (example/campus-plugin#25): planning $1.60, then building, tests, review and PR text
$3.51, 13 minutes. **About $5 a ticket** then. That run came before the
built-in review at `high` ($1.46) and the end-to-end step ($0.33), so expect about $7; the whole current workflow has not been
measured. Most of the cost is code Claude reads: keep tickets small and start a new session
per ticket. Trials are in [`experiments/`](../../experiments/).
