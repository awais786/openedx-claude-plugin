# Project profiles

`openedx.md` holds what is particular to Open edX on Tutor, for `/openedx:ticket`. The workflow itself has no Tutor commands: stages,
approvals, the checker, review and evidence are not a profile's business. `/openedx:opensource` has no profile: it learns each project at
run time and keeps its own notes in the workspace.

| Profile | For |
|---|---|
| [`openedx.md`](openedx.md) | Open edX on Tutor |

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
