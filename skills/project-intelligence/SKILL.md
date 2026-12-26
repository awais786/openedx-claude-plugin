---
name: project-intelligence
description: Map a Tutor-managed Open edX installation - versions, repositories, customizations, what the site really runs, test commands. Use when asked to understand, map or refresh knowledge of an installation, or when CLAUDE.md has no Open edX installation map.
user-invocable: false
---

# Project Intelligence

Find what is particular about this installation and save it, so later sessions need no explanation. Use Git, Tutor, Docker
and the repositories' own files. Write no scanner.

Rules:

- Discovery is read-only. Allowed: `tutor config printvalue`, `tutor plugins list`, `docker ps`, read-only `docker exec`, and
  git commands that only read. No `git fetch`, no starting or stopping services, no `tutor config save`.
- Never read or print whole `config.yml` or `.env` files: they hold secrets. Read named, non-secret values only.
- Every fact comes from a command you ran or a file you read. Put anything else under "Not verified", with the reason.
- Run lookups one by one or with `find`: in zsh, a pattern with no match stops the command.

## 1. Find the Tutor environment

Read the existing `CLAUDE.md` and README. Find the virtualenv, `TUTOR_ROOT` and `TUTOR_PLUGINS_ROOT`, and confirm with
`tutor config printroot` that this is the intended project, not Tutor's default root. If unsure which, ask.

## 2. Discover

- **Tutor:** version, enabled plugins, and `OPENEDX_COMMON_VERSION`, `EDX_PLATFORM_REPOSITORY`, `EDX_PLATFORM_VERSION`,
  `MOUNTS`. For each local Tutor plugin: which hooks, patches, settings and init tasks it adds.
- **Repositories:** each repository in the workspace and each mounted path. Purpose, main branch, remote, and whether it is a
  worktree of another. The platform checkout may be outside the workspace: look next to it and in the mounts, and record
  its path in the map. If there is none, ask the developer for its path. If they have none, offer to clone the release the
  site runs, read-only research only, next to the workspace (`git clone --depth 1 --branch <EDX_PLATFORM_VERSION>
  <EDX_PLATFORM_REPOSITORY> <path>`, both values from Tutor), and clone only after their yes. Never mount it or change what
  the site runs.
- **What the site runs:** in the running LMS container, the platform commit
  (`git -C /openedx/edx-platform rev-parse HEAD`) and the installed Django plugins: entry points `lms.djangoapp`,
  `cms.djangoapp`, `openedx.course_tab`, and where each is installed from (`direct_url.json`). If nothing is running, say so.
- **Checkout against site:** compare that commit with the local platform checkout. If they differ, say so first: people
  reading the checkout may be reading code the site does not run. An unmounted checkout does not affect the site.
- **Upstream differences:** commits and files that differ between the platform checkout and its nearest upstream release tag
  (`git rev-list --left-right --count <tag>...HEAD`). Do the same for forked MFEs and other forks.
- **Customizations:** for each plugin app, the extension points it uses (filters, events, plugin settings, URLs, template or
  view overrides, XBlocks) with the file for each. Flag two packages that register the same name, and which one is installed.
- **Tests:** per repository, the test and lint commands its CI workflow and Makefile run, and whether they need a container.

## 3. Show, then save

**Show the full text and ask before writing**. Never replace text a person wrote.

- `CLAUDE.md` in the workspace root: a section between `<!-- openedx-map:start -->` and `<!-- openedx-map:end -->`, under 60 lines. Only what
  changes how someone works: where each kind of change goes, what is live, traps, test commands, "Not verified". On a
  refresh, replace only that section. If an older map without markers exists, propose replacing it.

If the team shares a `.tutor-agent/` folder (see the `openedx:knowledge` skill), team-wide facts go in its `project/map.md`
and `CLAUDE.md` only loads it with `@<path>/.tutor-agent/project/map.md`, plus facts about this machine.

Leave out what goes stale in days, such as uncommitted changes and current feature branches: name the command that shows it.
Propose a nested `CLAUDE.md` in a repository only when it has rules that do not belong in the root map.

Finish with what was found, what differs from the old map, and what could not be verified.
