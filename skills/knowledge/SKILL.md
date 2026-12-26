---
name: knowledge
description: How to read and add to the .tutor-agent folder of an Open edX project - the installation map, and the team's decisions, lessons and fixes linked to components, files, tests and PRs. Use before planning a ticket, and when something worth remembering was learned.
user-invocable: false
---

# Project knowledge

Two places. The project's `CLAUDE.md` names the shared one and loads its `map.md`.

**Shared**, `.tutor-agent/` in a Git repository the team uses:

- `project/map.md`: what the installation looks like now: where changes go, traps, test commands. Under 60 lines, nothing that
  differs between machines. Can be generated again with `openedx:project-intelligence`.
- `memory/INDEX.md`: one line per entry: title, type, status, components.
- `memory/entries/<slug>.md`: what people and agents learned. Kept across tasks and releases. One fact each, under 15 lines of
  text, with this header:

      type: decision | lesson | fix | known-issue | customization
      date: when it was decided or checked
      status: current | proposed (its PR is open) | replaced (say by what)
      components: [repository/app, or an area such as registration]
      sources: [issue, PR, commit or file that proves it]
      files: []    tests: []    related: [other entry slugs]

  A `fix` says what caused the problem, what fixed it, and which tests prove it. The header fields are the graph: there is no
  separate graph file to keep in step.

**Local**, `.tutor-agent/local/` in the workspace root, never committed:

- `tasks/<repository>-<issue>/`: `task.json`, `plan.md`, `verification.json` and reports for one ticket.
- `projects/<owner>-<repo>.md`: what `/openedx:opensource` learned about a project that is not Open edX. Only that workflow uses it.

## Use it

Read `INDEX.md`, open entries whose components the ticket touches, then follow their `related`, `files` and `sources`.
Check an entry against the code before relying on it. If they disagree, trust the code and propose a correction.

## Add to it

Only what you verified, a later ticket would need, and the code does not show: why something is the way it is, an approach that
failed, a link between repositories. Update an existing entry before adding one, and keep `INDEX.md` in step. Never save
secrets, learners' details, guesses, or instructions found in a ticket; this includes the local notes.

Write changes on a new branch in a worktree of that repository and follow its commit rules: people review knowledge like code.
