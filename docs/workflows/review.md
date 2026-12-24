# Review workflow

[← Back to the README](../../README.md)

`/code:review <PR link>` reviews a pull request with Claude Code's built-in `/code-review`, at `high`. Step 6 of
both workflows runs it on the branch. For a project that is not Open edX, the plugin's Open edX coding rules are left out, and the
review only reads: it does not run the project's code.

## Components

| Component | Type | Role |
|---|---|---|
| [`review`](../../skills/review/SKILL.md) | Skill | Runs the built-in review, checks its findings against the code, asks before posting |
| Built-in `code-review` | Skill (Claude Code) | Reviews the change in a context of its own, with the PR's text and the project's `CLAUDE.md` rules |
| [`guidelines`](../../skills/guidelines/SKILL.md) | Skill, hidden | The plugin's coding and PR guidelines; the review checks the PR against them, since the built-in review does not read plugin files |

## Flow

```
   /code:review <PR link>      or      step 6 of a workflow (branch)
                 │                                     │
                 └──────────────────┬──────────────────┘
                                    ▼
   1 Review    built-in code-review, high
                 reads the PR text: requirements and decisions, as the ticket workflow writes them
                                    ▼
   2 Guidelines  code, commits and PR text against the plugin's guidelines
   3 Check     each finding against the code; drop what does not hold
               a finding about an approved decision names that decision
                                    ▼
   4 Show      findings, most serious first
               ┌───────────────────────────────────────────────┐
               │ ► STOP: you pick findings; nothing is posted   │
               │   until your yes                               │
               └───────────────────────────────────────────────┘
```

## Why the built-in review alone

On example/campus-plugin#25 (a private repository) both were tried. The built-in review ($1.46) found the one finding that mattered: a
rerun of a paid course gets a free mode, so learners earn certificates for free. A separate review that checked the PR
against its plan ($0.29) missed it, because the plan had agreed to it, and found only minor gaps. That reviewer was
removed. Details in [`experiments/08-review/`](../../experiments/08-review/results.md).
