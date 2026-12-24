---
name: index
description: Check, set up or repair the codegraph code index of a Tutor workspace, and report what it covers. Used by /openedx:ticket in step 2, or on its own when repositories are added, moved or removed.
model: haiku
argument-hint: "[check | setup | rebuild] (default: check)"
---

# Code index

The research agent looks code up in a codegraph index of the workspace (the folder Claude Code was started in), then
confirms with Read. This skill keeps that index right. Work in the workspace root. Never print file contents from the index
or from ignored folders: only paths and counts.

The plugin's codegraph server (`.mcp.json`) watches the files and updates the index while a session runs. That covers edits.
It does not cover what changes between sessions (a `git pull`, a new clone) or what should be in the index at all: that is
this skill's job.

## check (the default, and step 2 of `/openedx:ticket` when there is an index)

1. `codegraph --version`. If it fails, say "codegraph is not installed; research uses Grep" and stop.
2. `codegraph status`. If it reports no index, say so and that it is optional; go to **setup** only if the developer asks.
3. `codegraph sync`: picks up changes since the last session. It takes seconds.
4. Check the scope:
   - List what is indexed by top folder: `codegraph files --format flat --no-metadata`, counted by first path part.
   - Compare with the repositories the site runs (from `CLAUDE.md`, or the Tutor mounts and installed plugins).
   - **Missing:** a repository the site runs that is not indexed (it may be ignored, or outside the workspace).
   - **Extra:** anything indexed that the site does not run: worktree copies, old clones, tool folders, folders with
     secrets or rendered Tutor settings. Mark each extra as a separate git repository (it has a `.git` folder) or not.
   - Only extras that are *not* separate repositories can be hidden with the workspace `.gitignore` (and a rebuild).
     codegraph reads a separate repository's own `.gitignore` only, so for one of those never offer a workspace
     `.gitignore` line: say it can only leave the index by moving it out of the workspace, and that this is the
     developer's call. Point out an extra that can mislead, such as a repository that defines the same app or module
     names as an installed one.
5. Report in this form, and go on; only setup and rebuild need the developer's yes:

       Code index: ready, synced (527 files)
         Indexed:  campus-features-app 208, campus-adminpanel 64, tutor-contrib-campus 45, ...
         Missing:  edx-platform (outside the workspace; research reads it with Grep)
         Extra:    superpowers 33 (a separate git repository; harmless, noise in results)
         Action:   none

## setup (only after the developer's yes)

1. Show the planned `.gitignore` lines for the workspace root and why each is there; add them after the yes. Always hide:
   `.codegraph/`, `.tutor-agent/local/`, `.worktrees/`, virtual environments, logs, the Tutor root (rendered settings hold
   passwords), and copies of repositories the site does not run that are not separate git repositories (worktrees, plain
   folders). A separate git repository cannot be hidden this way; name it in the report instead (see check, step 4).
2. `codegraph init .` in the background. Say how long: seconds to minutes for plugin repositories, about 20 minutes with
   `edx-platform` inside the workspace. Work goes on with Grep meanwhile.
3. When it ends, run **check** and show the report.

## rebuild (only after the developer's yes)

Needed after a change to `.gitignore`, or when check shows extra or missing folders that a sync does not fix (sync does not
drop files that became ignored). `codegraph index --force .`, then **check**.

## What to tell the developer

Say each time what you ran and what changed, in one or two lines: the report above is the record. Do not run `codegraph
uninit`, delete `.codegraph/`, or change telemetry settings unless asked.
