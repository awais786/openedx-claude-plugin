# Open source projects

[← Back to the README](../../README.md)

`/openedx:opensource` is for open source projects that are not Open edX. For everything in Open edX, your team's or the public
repositories, use [`/openedx:ticket`](ticket.md).

| | `/openedx:ticket` | `/openedx:opensource` |
|---|---|---|
| For | Open edX | Any other open source project |
| Starts with | A ticket | Exploring the project's issues |
| Learns from | Tutor, and the map of the installation | The project itself, at run time |
| End to end | Throwaway LMS and Studio | None: the project's tests, and the reproduction again |
| Before any work | Looks for a branch or pull request that covers the ticket; when you cannot push there, also reads the project's rules | Checks the project's rules, and that nobody fixed it or is on it |
| Project's code runs | In your Tutor containers | Only in a sandbox, from a clean clone: no home folder, no network after the install |
| Plan needs your yes | High risk, a ticket from outside, or a repository you cannot push to | Always |
| Branch goes to | The project itself, or your fork when you cannot push there | Your fork |
| Before the pull request | Opens the draft itself; from a fork, asks you for that exact commit | Asks you, for that exact commit |

They are two separate workflows: each page holds all its own steps, and neither sends Claude to the other's. They share only the
scripts, the shape of the task folder, and the research, test and review skills. An open source project needs no profile: the run reads the project's
own guide, build files and CI, and keeps what it learned, traps included, in `.tutor-agent/local/projects/<owner>-<repo>.md`. The next
issue in that project starts from there. Any language works, when the project can be installed and tested in one
container, with 4 GB of memory and no network during the tests: a test that needs a database server or an account is reported as not run. The sandbox has not been tried on Linux, where
it may not be allowed to write in the worktree.

## Run it

`gh` logged in, Docker running, and a folder to work in that is not your Open edX workspace:

```bash
mkdir -p ~/oss && cd ~/oss && claude
```

```text
/openedx:opensource <owner>/<repo>          # choose an issue first
/openedx:opensource <issue link>            # work on this one
```

## Flow

```
  1 Choose       /openedx:issues ──► up to three issues        ► STOP: you choose
                                       ▼
  2 Learn        guide, build files, CI ──► notes on the project
                                                            ► STOP: downloads
                 clean clone, worktree, install and tests in sandbox.py
                                       ▼
  3 Reproduce    the problem, on the unchanged code; not reproduced: it ends here
    Plan         research ──► tutor-research-agent          ► STOP: the plan
                                       ▼
  4 Start        check_task.py: is the plan approved?
                                       ▼
  5 Build        failing tests first, then the code
                 test-run ──► tutor-test-agent ──► sandbox.py
                                       ▼
  6 Check        all tests, lint, types, and the reproduction again
                 review ──► built-in code-review (high), read-only
                                       ▼
  7 Publish                                                 ► STOP: that exact commit
                 fork, push, draft pull request
                                       ▼
  8 After        run it again to work on the maintainers' review
```

## Where it stops for you

1. **The issue:** it recommends up to three, or says that none is worth your time.
2. **Downloads:** the clone, the container image and the packages, asked once, with their sizes.
3. **The plan,** after it reproduced the problem. If it cannot reproduce it, it stops there.
4. **Publishing:** it shows the title, the text and the diff before it forks, pushes and opens a draft pull request.

It also stops when it is blocked: the project cannot be set up, the rules refuse the work, or a check failed three times. A check that could
not run needs your waiver, asked once for all of them; a failed one cannot be waived. Every later commit needs a new yes before it is pushed.

You sign any contributor agreement, and you answer the maintainers. Run it again on the same issue after their review: it drafts the
changes and the answers.

## What it leaves in the workspace

| Path | What it is |
|---|---|
| `.tutor-agent/local/tasks/<owner>-<repo>-<issue>/` | `task.json` (state and approvals), `baseline.md` (the tests before the change), `plan.md`, `verification.json` (the results) and `pr.md` |
| `.tutor-agent/local/projects/<owner>-<repo>.md` | What it learned about the project, for the next issue |
| `.clones/<owner>-<repo>/` | The clean clone, used again for the next issue |
| `.worktrees/<owner>-<repo>-<issue>/` | The working copy |
| A Docker volume, `ticket-sandbox-...` | What was installed in the sandbox |

Once the pull request is merged or closed, ask Claude to clean up: `sandbox.py <worktree> --remove` deletes the volume, then
`git -C <clone> worktree remove <worktree>` the working copy. Keep both, and the task folder, until then.

## What enforces the limits

| Limit | Enforced by |
|---|---|
| Only the commit you approved is pushed, to your fork, and the pull request goes to the approved repository | The hook, on `git push`, `gh pr create` and `gh api`. Claude records your yes; the [README](../../README.md#safety) says what the hook does not see |
| No code before the plan is approved | `check_task.py`, which the instructions run before the build |
| The project's code sees only its worktree and its clone, and cannot change the clone's Git settings | `sandbox.py`, when it is used; that it is always used, on a clean clone, is an instruction |
| A checkout with a password or token in its Git settings is refused | `sandbox.py` |
| A Git repository that the project's code leaves in the worktree stops the run: Git could run its commands on your machine | `sandbox.py`, exit code 3 |
| A link in the worktree to one of your own files stops the run too: editing the project's file would change yours | `sandbox.py`, exit code 3 |
| No image is downloaded by itself | `sandbox.py` |
| No comment without your yes | Instructions only: keep the permission prompts on |
