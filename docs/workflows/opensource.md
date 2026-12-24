# Open source projects

`/openedx:opensource` is for open source projects that are not Open edX. For everything in Open edX, your team's or the public
repositories, use [`/openedx:ticket`](ticket.md).

| | `/openedx:ticket` | `/openedx:opensource` |
|---|---|---|
| For | Open edX | Any other open source project |
| Starts with | A ticket | Exploring the project's issues |
| Learns from | Tutor, and the map of the installation | The project itself, at run time |
| End to end | Throwaway LMS and Studio | None: the project's tests, and the reproduction again |
| Before any work | Reads the installation | Checks the project's rules, and that nobody fixed it or is on it |
| Project's code runs | In your Tutor containers | Only in a sandbox: no keys, no home folder, no network after the install |
| Plan needs your yes | High risk, a ticket from outside, or a repository you cannot push to | Always |
| Branch goes to | The project itself, or your fork when you cannot push there | Your fork |
| Before the pull request | Opens the draft itself; from a fork, asks you for that exact commit | Asks you, for that exact commit |

Both share the scripts, the task folder, the review and the evidence. An open source project needs no profile: the run reads the project's
own guide, build files and CI, and keeps what it learned, traps included, in `.tutor-agent/local/projects/<owner>-<repo>.md`. The next
issue in that project starts from there. Any language works, when the project can be installed and tested in one container.

## Run it

`gh` logged in, Docker running, and a folder to work in that is not your Open edX workspace:

```bash
mkdir -p ~/oss && cd ~/oss && claude
```

```text
/openedx:opensource <owner>/<repo>          # choose an issue first
/openedx:opensource <issue link>            # work on this one
```

## Where it stops for you

1. **The issue:** it recommends up to three, or says that none is worth your time.
2. **Downloads:** the clone, the container image and the packages, asked once, with their sizes.
3. **The plan,** after it reproduced the problem. If it cannot reproduce it, it stops there.
4. **Publishing:** it shows the title, the text and the diff before it forks, pushes and opens a draft pull request.

You sign any contributor agreement, and you answer the maintainers. Run it again on the same issue after their review: it drafts the
changes and the answers.

## What enforces the limits

| Limit | Enforced by |
|---|---|
| No push or pull request without your approval of that commit | `check_task.py`, run by the hook on `git push` and `gh pr create` |
| No code before the plan is approved | `check_task.py`, before the worktree is made |
| The project's code sees none of your keys or files, and cannot change Git's settings | `sandbox.py`, when it is used; that it is always used is an instruction |
| No image is downloaded by itself | `sandbox.py` |
| No comment without your yes | Instructions only: keep the permission prompts on |
