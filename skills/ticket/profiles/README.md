# Project profiles

A profile tells the ticket workflow what is particular to one type of project. It is one Markdown file of instructions, chosen in
step 1 and saved as `profile` in `task.json`. It configures the workflow and never repeats it: stages, approvals, the checker,
review and evidence are the same for every project.

| Profile | For |
|---|---|
| [`openedx.md`](openedx.md) | Open edX on Tutor |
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
| Contribution | Where the branch goes, what the project asks of contributors, and whether to ask before the pull request | 1, 7 |

[`other-peoples-projects.md`](other-peoples-projects.md) is shared by the profiles that work outside the team's own repositories.

A rule about contributions that the project does not state is **unknown**: say so, and never read it as a yes or a no.
