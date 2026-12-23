# Review workflow

[← Back to the README](../../README.md)

`/openedx:review <PR link>` checks a pull request against what was asked for, with a reviewer that never saw it being built.
Step 6 of a ticket runs it on the branch. The built-in `/code-review` still looks for bugs; this one does not repeat it.

## Components

| Component | Type | Role |
|---|---|---|
| [`review`](../../skills/review/SKILL.md) | Skill | Collects the review folder, starts the reviewer, checks its serious findings, asks before posting |
| [`review-run`](../../skills/review-run/SKILL.md) | Skill, forked, hidden | The button: starts the agent in a clean context with the folder's path only |
| [`tutor-review-agent`](../../agents/tutor-review-agent.md) | Agent, Sonnet, 60 turns | Reads the folder and the code, writes the report |

## Flow

```
   /openedx:review <PR link>      or      step 6 of /openedx:ticket (branch)
                 │                                     │
                 └──────────────────┬──────────────────┘
                                    ▼
   1 Collect   .tutor-agent/local/reviews/<repo>-<pr>/
                 ticket.md   the request
                 plan.md     the approved plan and decisions
                 pr.md       PR text, comments, review threads
                 diff.patch  the change
                 code.txt    a checkout at the PR's head
                                    ▼
   2 Review    review-run ──► tutor-review-agent (Read, Grep, Glob, code index)
                 each requirement: met? proved by which test?
                 each decision: followed?
                 each developer reply: answered? code agrees?
                 scope: anything extra or missing?
                                    ▼
               main session checks every blocker and major finding
                                    ▼
   3 Show      verdict, tables, findings (blocker, major, minor)
               ┌───────────────────────────────────────────────┐
               │ ► STOP: you pick findings; nothing is posted   │
               │   until your yes, then one review comment      │
               └───────────────────────────────────────────────┘
```

## Clean context

The reviewer sees only the folder: the request, the plan, the replies and the code. It never sees the conversation that
built the change, so it cannot share its blind spots. It cannot edit, run commands or post; it never approves or requests
changes.

## Trial

example/campus-plugin#25: $0.53, 104 seconds, nothing posted. All 6 requirements and 4 decisions checked; verdict
"ready after minor fixes". Details in [`experiments/08-review/`](../../experiments/08-review/results.md).
