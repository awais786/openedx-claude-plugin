# Feedback workflow

[← Back to the README](../../README.md)

`/openedx:pr-feedback` handles the comments on a pull request that `/openedx:ticket` made. It is not a second workflow: it finds out what reviewers want,
asks you, and continues the same ticket, in the same worktree and on the same branch.

| Command | What it does |
|---|---|
| `/openedx:pr-feedback [PR link]` | Fetches, checks each comment against the ticket and the code, and asks what to do |
| `/openedx:pr-feedback sync` | Fetches, and shows what is new |
| `/openedx:pr-feedback status` | Shows where each comment stands, without asking GitHub |
| `/openedx:pr-feedback watch` | Looks every five minutes, for all open tickets of this workspace, and starts the analysis when somebody writes |
| `/openedx:pr-feedback stop` | Turns that off |

## Flow

```
  1 Fetch      reviews, inline threads and general comments, of every open ticket or one
  2 Recover    ticket, requirements, plan, worktree and results, from the task folder
  3 Check      each comment: bug, security, required change, suggestion, question,
               duplicate, false positive, already addressed, or nothing asked
                                  ▼
               ► STOP: you choose what to fix, answer, leave or keep for later
                                  ▼
  4 Continue   the ticket workflow: from Build, from Research when behaviour changes,
               or from Plan when a requirement, the approach or the risk changes
               then Check and End to end, as always
                                  ▼
               ► STOP: you approve the commit that is pushed
               ► STOP: you approve the answers, and the threads to resolve
```

When there is nothing to fix, it goes from the first stop to the answers.

## Watching

Type `/openedx:pr-feedback watch` once, in your workspace. A small script then asks GitHub in the background, and uses no tokens until there is news. Then
Claude checks the comments, shows what it found and waits for you. It changes and posts nothing by itself.

- It works while a Claude Code session is open in the workspace. **After a restart** a hook tells Claude to watch again, at your first message; comments
  written in between are found then.
- One session watches, and watching ends when that session is closed. Others say which one it is; they do not take over, so type `watch` in one of them.
- News that came just before Claude Code was closed is told again in the next session, until its text was shown.
- A ticket that is being built is left alone: its comments are told when it is back at its pull request.
- A pull request that was merged or closed is told once. So is a ticket that cannot be reached for three looks.

## What it keeps

`feedback.json`, in the ticket's task folder: each comment by its GitHub id, its class, your decision and whether it was answered. So nothing is asked
twice, and another session goes on where the last one stopped. `.tutor-agent/local/feedback-watch.json` says whether watching is on. A comment you chose to fix becomes a finding in `review.json`: the ticket's
checks stop the push until it is settled. `task.json` still says where the ticket is, and nothing goes to the team's notes on its own.

A comment waits for you again when a person edits it, or when somebody writes after your answer. A resolved thread, and one where the
last word is yours, does not wait. The numbers of these are always shown.

## Limits

- Your own comments are left out, so also those an AI review posted from your account.
- Only github.com. It reads at most the last 100 comments of one thread, and everything else in full.
- In somebody else's project the hook allows one general comment with an approved text, not an answer in each thread.
- Claude Code's own `/steward` and `/ship` also fix review comments, outside this workflow and its checks. Do not run them on the same pull request.

`/openedx:review <PR link>` is something else: a new code review, which fixes what it finds and pushes. It asks before the push only when a
reviewer asked for one of the fixes.
