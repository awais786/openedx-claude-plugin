# End-to-end workflow

[← Back to the README](../../README.md)

`/openedx:e2e <worktree>` checks a change the way a user meets it, on the change's own code. Step 6 of a ticket runs it
before the pull request.

The running site runs your own checkout, not the ticket's worktree, so it cannot show the change. This starts a second
LMS and Studio from the worktree, next to your site, and leaves your site's code and services alone.

**Your dev site's MySQL, MongoDB and Redis must be running:** the throwaway servers use them, and do not start them.

## Components

| Component | Type | Role |
|---|---|---|
| [`e2e`](../../skills/e2e/SKILL.md) | Skill in a context of its own, Sonnet | Plans one check per requirement, starts the servers, runs the checks, reports, cleans up |
| [`run.py`](../../skills/e2e/run.py) | Script | The whole run in one command: starts the servers, proves they run the change, makes the users, runs the checks, stops. Keeps the data. Prints only results |
| [`make_user.py`](../../skills/e2e/make_user.py) | Script, run in a server's shell | Makes an `e2e-` user with a profile and this run's password |
| [`cleanup.py`](../../skills/e2e/cleanup.py) | Script, run in the Studio and LMS shells, only when you ask (`run.py --delete <run>`) | Deletes this run's organization, its courses, files and libraries and the rows that point at them, and this run's users; prints what is left |

## Flow

```
   1 Plan      one check per visible requirement ──► task folder/e2e.md
                                    ▼
   2 Start     tutor dev run: LMS on :8100, Studio on :8101, worktree mounted
               same MySQL, MongoDB and Redis as your dev site
                                    ▼
   3 Run       LMS: real HTTP as a signed-in user (pages and APIs a browser uses)
               Studio and LMS pages: in a Chrome window you can watch
               changed MFE: its built page, in the same way
                                    ▼
   4 Report    each check passed or failed, with its evidence ──► e2e.md, e2e-run.log
                                    ▼
   5 Stop      both servers (always); this run's courses and users stay, to look at
```

## Limits

- **Studio's pages:** opened in Chrome by `skills/e2e/site.cjs`, at your site's addresses but connected to the throwaway
  servers. The MFEs' files come from your site's MFE server, which must be running. Without Chrome or the `playwright`
  package, the function the view calls runs instead, with the same events. The report says which steps ran which way.
- **The platform's own JavaScript and Sass:** a platform change is checked through Python and the APIs. Its built files would
  need a build in the throwaway servers, which this does not do.
- **MFEs:** your site's MFEs talk to your running site. A changed MFE is built from the change and opened in Chrome by
  `skills/e2e/browser.cjs`, signed in, with its calls passed on to the throwaway servers and to no other host. Each ticket
  adds only its own checks. A refused call or a page error that the
  ticket did not expect fails the run. The window is shown, slowed down; when it opens behind your terminal,
  click the new Chrome in the Dock. Ask for a hidden run if you do not want it. It needs Chrome and the `playwright` package.
- **Test data:** written to your dev database, and kept, so you can open the courses on your own site. Each run has an
  organization (`E2E<run>`) and users (`e2e-<name>-<run>`) of its own.
  To delete one run's data, ask for it, or run `run.py --delete <run>`.
- **Migrations:** a change with one is `BLOCKED` here, because your dev database is never migrated. You are asked for a waiver.
- **One run at a time:** the ports and container names are fixed. A second run stops before it starts anything.
- **Releases:** used on Verawood (Tutor 22). The cleanup skips tables that older releases do not have, but has not been run there.

## Cost

Two runs on one pull request cost about $0.33 each on Sonnet, and took under three minutes.
