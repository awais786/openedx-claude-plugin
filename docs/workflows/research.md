# Research workflow

[← Back to the README](../../README.md)

`/openedx:research <question>` answers a question about the code, and step 3 of a ticket uses it to plan, as does a review before a fix
that changes behaviour. It changes nothing.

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
               3 stock or local code       6 where personal data goes
               7 who touches the data      8 what a save sets off
               9 who ends up with what    10 the old behaviour
              11 the notes it was given   12 existing tests
              13 only then a design
                                    ▼
             Fixed report, each claim with a path:line
                                    ▼
             Main session checks the 3 to 5 lines the plan rests on
```

## Why a separate agent

- **It can only read.** Claude Code enforces its tools list: no edits, commands, pushes or web.
- **It works apart.** The code it reads stays out of the main session, which stays small.
- **It is cheaper.** On one ticket, planning with this agent on Sonnet cost $1.41, against $1.70 without an agent.
- **It answers the same way every time:** Summary, Path, Old behaviour, Upstream or local, Where the change belongs, Other ways in, Data,
  Outcomes, Tests, Notes, Rollout, Open questions, Not checked, Confidence. A missing section is easy to spot.

**Who touches the data** is there because of one pull request where the fix was wrong three times. It rested on two database records, and nobody had
looked up who else deletes them, reads them or refers to them, or that Studio and the LMS load different apps.

**What a save sets off** and **who ends up with what** are there because of two tickets. In one, only learners who pass were looked at, and the same change
could also take a certificate away. In the other, a paid course could become free, and the plan left that to staff to prevent by hand. A row of the
Outcomes table where someone is worse off now changes the design, or goes to the developer before the plan is approved.

**The old behaviour** is there because of the same pull request. It restored something an older release did, "what the old release did" stood under Not
checked, and the code was written anyway. The old code was one short file on another branch. The agent reads only local files, so the main session finds
the old code first; and a plan that rests on an unchecked fact now stops before the build ([the rules](../../skills/ticket/research.md)).

The `research` skill exists because a skill can always be started, while Claude cannot always start an agent directly (in
`claude -p` runs it could not).

There is no code index: in a trial on two tickets it made research neither cheaper nor clearly better, so Grep and Read do the work.
