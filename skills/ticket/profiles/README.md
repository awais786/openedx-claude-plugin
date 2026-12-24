# Project profiles

A profile tells a workflow what is particular to one type of project: one Markdown file of instructions, saved as `profile` in
`task.json`. `/openedx:ticket` always uses `openedx.md`; `/openedx:contribute` chooses the one that fits. A profile never repeats the
workflow: stages, approvals, contribution rules, the checker, review and evidence are not its business.

| Profile | For |
|---|---|
| [`openedx.md`](openedx.md) | Open edX on Tutor |
| [`python.md`](python.md) | Python libraries, command-line tools and small servers |
| [`docs.md`](docs.md) | A ticket that changes only text, in any repository |

## The contract

Every profile has these sections, in this order. `test_profiles.py` checks that.

| Section | Answers | Used in step |
|---|---|---|
| Detect | How do I know a project is of this type? | 1 |
| Safety | What must never be touched, and where does the project's code run? | All |
| Risk | What is high risk here, besides the workflow's own list? | 1, 3 |
| Discover | What to find out about the project and its environment, and where it is kept for the next ticket | 2 |
| Research | Which facts the research agent needs, and where a change belongs | 3 |
| Commands | How to run tests and lint against the worktree | 5, 6 |
| Checks | Extra checks, when they apply, and their ids in `verification.json` | 6 |
| End to end | How a user reaches the change: a browser, HTTP, a command, or a script that uses the library | 6 |
