# Review workflow

[← Back to the README](../../README.md)

`/openedx:review <PR link>` reviews a pull request with Claude Code's built-in `/code-review`, at `high`. Step 6 of
a ticket runs it on the branch. It then goes on by itself: every finding is settled through the ticket workflow, with tests, checks, end to end,
and a push to the same pull request. Asking "review <PR link>" in a session does the same. Say "only review" for no changes.

## Components

| Component | Type | Role |
|---|---|---|
| [`review`](../../skills/review/SKILL.md) | Skill | Runs the built-in review, checks its findings against the code, hands them to the ticket workflow, asks before posting |
| Built-in `code-review` | Skill (Claude Code) | Reviews the change in a context of its own, with the PR's text and the project's `CLAUDE.md` rules |
| [`guidelines`](../../skills/guidelines/SKILL.md) | Skill, hidden | The plugin's coding and PR guidelines; the review checks the PR against them, since the built-in review does not read plugin files |

## Flow

```
   /openedx:review <PR link>      or      step 6 of a ticket (branch)
                 │                                     │
                 └──────────────────┬──────────────────┘
                                    ▼
   1 Review    built-in code-review, high
                 reads the PR text: requirements and decisions, as the ticket workflow writes them
                                    ▼
   2 Guidelines  code, commits and PR text against the plugin's guidelines
   3 Check     each finding against the code; accept it, or reject it with the line that shows why
               a finding about an approved decision names that decision
                                    ▼
   4 Show      findings, most serious first
               goes on without asking; stops only for a finding that changes
               a decision, or a request from outside the project
                                    ▼
   5 Fix       the ticket workflow again, from Build: tests, checks, end to end, push to the same PR
               ► STOP before the push, when a reviewer asked for one of the fixes
```

Step 2 also reads what reviewers already asked for on the pull request, and step 3 checks it like any other finding.

Every finding is kept in the task folder's `review.json`, also a rejected one with its reason, and a ticket shows them in the pull request.

## Fixing what it finds

Each finding goes from OPEN to ACCEPTED, REJECTED (with the line that shows why) or DUPLICATE. An accepted one ends as VERIFIED or DEFERRED:

- **VERIFIED:** fixed, and a test that shows it passed in a recorded run on the final commit. FIXED means that this proof is still missing.
- **DEFERRED:** left with a reason. For a blocker or a major that needs your waiver. A minor one is fixed only in lines the pull request already changes, when
  behaviour stays the same.

`evidence.py findings <task folder>` shows where each one is and what is missing. The review is done when it says COMPLETE; otherwise Claude names what blocks
each finding that is left. A later session goes on from there. Nothing is posted without your yes.

**When a reviewer asked for one of the fixes, you approve the commit before it is pushed,** as with [`/openedx:pr-feedback`](pr-feedback.md). The comment
is saved in the same `feedback.json`, and the hook refuses another commit. Saving it is an instruction to Claude: the hook cannot see a comment that was not saved.
After the push Claude shows the answers and asks which to post and which threads to resolve. The hook refuses to resolve one whose fix is not verified or not pushed.

The review looks for the task folder whose `task.json` names this pull request, and resumes that ticket at Build, at Research when a fix changes
behaviour, or at Plan when it changes the approach, a requirement or the risk.
**A pull request you opened by hand** has no task folder, so the review makes one first, as [`adopt.md`](../../skills/ticket/adopt.md) says: the
requirements from its text, research of the fixes unless they only touch text, docs or tests, a short plan, and a worktree of its own. Your checkout is not touched: `git pull` there afterwards. At high risk
you approve the plan once. The checks and end to end cover the whole pull request.

**Somebody else's pull request,** or one from a fork, is never changed: the review offers to post the findings.

## Why the built-in review alone

On one pull request the built-in review ($1.46) found the finding that mattered. A separate review against the plan ($0.29) missed it, because
the plan had agreed to it, so that reviewer was removed.
