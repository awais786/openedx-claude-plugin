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
| [`index`](../../skills/index/SKILL.md) | Skill | Syncs the code index in step 2 and reports what it covers ([Code index](code-index.md)) |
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
  1 Understand   requirements, gaps, risk (high or low)
                                       ▼
  2 Learn        CLAUDE.md map ── project-intelligence (first run)
                 team notes ───── knowledge
                 code index ───── index (sync + report)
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
  7 Pull request push the new branch, open a draft PR with proof
                                       ▼
  8 Remember     ► suggest a lesson; saved only after your yes
```

## Where it stops for you

- **Step 1:** a gap in the ticket that changes the work, or work that looks already done.
- **Step 3:** high risk (login, permissions, payments, certificates, grades, learner data, database, settings), or a
  question only the reporter can answer: Claude writes a comment for the ticket that tags its reporter, with the findings,
  the questions and its recommendations. You see it first and choose Post, Change or Skip (decide yourself). After
  posting it stops; run `/openedx:ticket` again once the reporter has answered, and it reads the reply and goes on, with
  your approval of the plan before any code. Low risk goes on.
- **Steps 5 and 6:** a check that fails three times.
- **Step 8:** before saving a lesson.
- **Every push and command:** Claude Code's own permission prompts, if you keep them on.

It never merges, deploys, force-pushes, or touches the running site or your own checkout.

## Notes it keeps

`.tutor-agent/local/tasks/<repository>-<issue>/` holds the plan, decisions and progress. A later run continues from it,
and `/openedx:review` reads the plan from it.

## Cost

Measured on tutor-contrib-campus #9 (example/campus-plugin#25): planning $1.60, then building, tests, review and PR text
$3.51, 13 minutes. **About $5 a ticket.** Most of the cost is code Claude reads: keep tickets small and start a new session
per ticket. Trials are in [`experiments/`](../../experiments/).
