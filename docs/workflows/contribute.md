# Contribute to an open source project

`/openedx:contribute` is for projects that are not yours. For your team's own Open edX work, use [`/openedx:ticket`](ticket.md).

| | `/openedx:ticket` | `/openedx:contribute` |
|---|---|---|
| For | Your team's Open edX project | Somebody else's project |
| Starts with | A ticket | A project (it helps choose an issue) or an issue |
| Before any work | Reads the installation | Checks the project's rules, and that nobody fixed it or is on it |
| Project's code runs | In your Tutor containers | Only in a sandbox: no keys, no home folder, no network after the install |
| Plan needs your yes | High risk, or a ticket from outside | Always |
| Branch goes to | The project itself | Your fork |
| Before it is public | Opens the draft pull request itself | Asks you, for that exact commit |

Both use the same stages, scripts, review and evidence. What is particular to a type of project is in
[a profile](../../skills/ticket/profiles/README.md): Open edX, Python, or documentation. Another type stops the run and says so.

## Run it

`gh` logged in, Docker running, and a folder to work in that is not your Open edX workspace:

```bash
mkdir -p ~/oss && cd ~/oss && claude
```

```text
/openedx:contribute <owner>/<repo>          # choose an issue first
/openedx:contribute <issue link>            # work on this one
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
