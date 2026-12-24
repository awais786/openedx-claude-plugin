# Code index

[← Back to the README](../../README.md)

A local map of your code: every function and class, and what calls what, built with
[codegraph](https://github.com/colbymchenry/codegraph). When it is there, the research agent looks code up in it first, then
confirms with Read. Without it everything still works, using text search.

## Components

| Component | Type | Role |
|---|---|---|
| [`index`](../../skills/index/SKILL.md) | Skill | `check` (default), `setup`, `rebuild`: keeps the index right and reports what it covers |
| [`codegraph`](../../.mcp.json) | MCP server | Started by the plugin; answers lookups and re-indexes files as they change |
| `<workspace>/.codegraph/` | Local database | The index itself; costs no Claude tokens |

## Is it worth it?

Not proven, so it is optional and off until you set it up. What it can give:

- **Who calls what, in one step,** where a text search can miss calls made under another name.
- **A health check of the workspace.** On the first real workspace it found a repository that is not installed but has the
  same app name as the installed one, which could have sent research to the wrong code.
- **No tokens to build it.** Built and updated on your machine.

What was measured, one run each: one ticket was 14% cheaper with it, one 46% dearer. The agent used it for only 1 of 57
and 2 of 47 lookups, so neither number says much about the index
([experiment 05](../../experiments/05-codegraph/results.md)).

## How to run it

| What | How | Time |
|---|---|---|
| Install, once per machine | `npm install -g @colbymchenry/codegraph` | 1 minute |
| Build, once per workspace | `/openedx:index setup`: shows the `.gitignore` lines it will add and builds after your yes. Then start Claude Code again | Seconds for plugin repositories; about 20 minutes with `edx-platform` inside the workspace |
| See its state | `/openedx:index` | 20 seconds |
| Keep it up to date | Nothing: the server updates it as files change, and step 2 of a ticket syncs it | Seconds |
| After adding, moving or removing a repository | `/openedx:index rebuild` | Like the first build |

By hand, in the workspace: `codegraph init .`, `codegraph sync`, `codegraph status`.

## Flow

```
   once     /openedx:index setup ──► .gitignore lines (after your yes) ──► codegraph init
   session  plugin starts the codegraph server ──► re-indexes files as they change
   ticket   step 2: index check ──► codegraph sync ──► report
            step 3: research agent ──► index first, then Read
   change   repository added or removed ──► /openedx:index rebuild (after your yes)
```

The report:

```text
Code index: ready, synced (527 files)
  Indexed:  campus-features-app 208, frontend-app-campus-admin 64, tutor-contrib-campus 45, ...
  Missing:  edx-platform (outside the workspace; research reads it with Grep)
  Extra:    campus-adminpanel 64, superpowers 33 (separate repositories the site does not run)
```

## Limits

- Only the workspace is indexed. If `edx-platform` lives elsewhere, the agents read it with Grep, which works fine.
- A separate git repository inside the workspace cannot be kept out with the workspace `.gitignore`; move it out if its
  code clutters results. Worktrees and plain folders can be kept out.
- A sync does not remove files that became ignored: rebuild after changing `.gitignore`.
- codegraph sends anonymous usage statistics unless you run `codegraph telemetry off`.
