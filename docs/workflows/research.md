# Research workflow

[← Back to the README](../../README.md)

`/openedx:research <question>` answers a question about the code, and step 3 of a ticket uses it to plan. It changes
nothing.

## Components

| Component | Type | Role |
|---|---|---|
| [`research`](../../skills/research/SKILL.md) | Skill, forked | The button: starts the agent in its own context with your question and the project facts |
| [`tutor-research-agent`](../../agents/tutor-research-agent.md) | Agent, Sonnet, 60 turns | Reads the code and writes the report |

## Flow

```
   /openedx:research <question>      or      step 3 of a ticket
                 │                                     │
                 └──────────────────┬──────────────────┘
                                    ▼
             research (forked skill) ── fresh context, only the question and facts
                                    ▼
             tutor-research-agent: Read, Grep, Glob only
               1 find where it starts      4 extension points
               2 follow the real path      5 every other way in
               3 stock or local code       6 the notes it was given
                                           7 existing tests
                                    ▼
             Fixed report, each claim with a path:line
                                    ▼
             Main session checks the 3 to 5 lines the plan rests on
```

## Why a separate agent

- **It can only read.** Claude Code enforces its tools list: no edits, commands, pushes or web.
- **It works apart.** The code it reads stays out of the main session, which stays small.
- **It is cheaper.** On one ticket, planning with this agent on Sonnet cost $1.41, against $1.70 without an agent.
- **It answers the same way every time:** Summary, Path, Upstream or local, Where the change belongs, Other ways in, Tests,
  Notes, Rollout, Open questions, Not checked, Confidence. A missing section is easy to spot.

The `research` skill exists because a skill can always be started, while Claude cannot always start an agent directly (in
`claude -p` runs it could not).

There is no code index: in a trial on two tickets it made research neither cheaper nor clearly better, so Grep and Read do the work.
