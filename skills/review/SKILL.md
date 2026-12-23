---
name: review
description: Review an Open edX pull request against its requirements, approved plan and the developer's replies, with a fresh read-only reviewer. Posts nothing without the developer's yes. Used by /openedx:ticket in step 6, or on its own.
model: sonnet
argument-hint: <PR link, or a branch before its PR exists>
---

# Review against the request

A fresh reviewer checks that the change does what was asked, in the way that was agreed. It sees only what a human
reviewer would: the request, the plan, the replies and the code. The built-in `code-review` skill looks for bugs; this one
does not repeat it.

## 1. Collect the review folder

Work in the workspace root. Make `.tutor-agent/local/reviews/<repository>-<pr number or branch>/` and write into it:

- `pr.md`: `gh pr view <link> --json title,body,url,baseRefName,headRefName,author` and every comment and review thread,
  with author and date: `gh pr view <link> --comments` and
  `gh api repos/<owner>/<repo>/pulls/<number>/comments --jq '.[] | {user: .user.login, path, line, body}'`.
  For a branch with no PR yet, write the PR text you plan to use, or "No PR yet".
- `ticket.md`: the issue the PR links to (`Closes`, `Fixes`, `Refs`), with `gh issue view <link> --comments`. If none is
  linked, say so in the file.
- `plan.md`: the approved plan and decisions from `.tutor-agent/local/tasks/<repository>-<issue>/`, if the ticket workflow
  left notes. Otherwise write "No plan found" and the requirements you can read from the ticket.
- `diff.patch`: `gh pr diff <link>`, or `git diff origin/<base>...<branch>` for a branch.
- `code.txt`: the absolute path of a checkout at the PR's head. Use the worktree that holds the branch if there is one
  (`git worktree list`). Otherwise add one in `<workspace>/.worktrees/review-<number>` with
  `git fetch origin pull/<number>/head` and `git worktree add --detach <path> FETCH_HEAD`. Never check out or change the
  developer's own checkouts.

Do not add your own opinions, earlier reviews or the conversation to the folder: the reviewer starts clean.

## 2. Review

Run the `openedx:review-run` skill with the Skill tool, with the folder's absolute path as its argument. Save its report
as `findings.md` in the folder.

Check every `path:line` in the report against the checkout in `code.txt`: the file must have that line, and it must show
what the report says. Reviewers sometimes give line numbers from inside `diff.patch`; correct those to the file's own
lines. Read the code behind any blocker or major finding yourself, and drop or fix what does not hold. Say which you
changed.

## 3. Show, then stop

Show the developer the verdict, the requirements table and the findings, and the folder path. Then ask which findings, if
any, to post. Post nothing until they say yes.

After their yes, post the chosen findings as one review comment: `gh pr review <link> --comment --body-file <file>`. Never
approve, request changes, resolve threads or post line comments unless they ask. Report the review's link.

If you added a worktree in step 1, say so; remove it only if the developer asks.
