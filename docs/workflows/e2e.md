# End-to-end workflow

[← Back to the README](../../README.md)

`/openedx:e2e <worktree>` checks a change the way a user meets it, on the change's own code. Step 6 of a ticket runs it
before the pull request.

The running site runs your own checkout, not the ticket's worktree, so it cannot show the change. This starts a second
LMS and Studio from the worktree, next to your site, and leaves your site alone.

## Components

| Component | Type | Role |
|---|---|---|
| [`e2e`](../../skills/e2e/SKILL.md) | Skill, Sonnet | Plans one check per requirement, starts the servers, runs the checks, reports, cleans up |
| [`make_user.py`](../../skills/e2e/make_user.py) | Script, run in a server's shell | Makes an `e2e-` user with a profile and this run's password |
| [`cleanup.py`](../../skills/e2e/cleanup.py) | Script, run in the LMS shell | Deletes `E2E` courses and the rows that point at them, and `e2e-` users; prints what is left |

## Flow

```
   1 Plan      one check per visible requirement ──► task folder/e2e.md
                                    ▼
   2 Start     tutor dev run: LMS on :8100, Studio on :8101, worktree mounted
               same MySQL, MongoDB and Redis as your dev site
                                    ▼
   3 Run       LMS: real HTTP as a signed-in user (pages and APIs a browser uses)
               Studio: the function its view calls, in the throwaway Studio
                                    ▼
   4 Report    each check passed or failed, with its evidence ──► e2e.md, e2e-run.log
                                    ▼
   5 Clean up  delete E2E courses and e2e- users, stop both servers (always)
```

## Limits

- **Studio over HTTP:** its sign-in goes through your running LMS, so Studio actions run as the function its view calls,
  with the same events, not through its web page. The report says which steps ran this way.
- **No browser:** pages are checked through their HTML and the APIs the frontends call. The MFEs talk to your running
  site, so they are not part of the check.
- **Test data:** written to your dev database while it runs, and deleted at the end.

## First run, example/campus-plugin#25

$0.32 on Sonnet, 165 s: six checks passed (honor mode, learner enrolls as honor over HTTP, pencils image by checksum,
own image kept, existing modes kept, free rerun). Its cleanup left the two test users and a rerun record, because it
ran in Studio, which lacks some LMS tables that point at users, and its own final check failed silently. Fixed: the
cleanup runs in the LMS and reports a `LEFT` line that must be all zeros. The run also missed the paid-rerun check,
because the plan was older than that decision: the scenario now reads the PR's decisions too.

Second run, after the fixes: $0.33, 136 s, seven checks passed, the paid-rerun check included; `LEFT` all zeros, confirmed
by a separate count.
