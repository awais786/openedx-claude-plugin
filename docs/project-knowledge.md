# Project knowledge

[← Back to the README](../README.md)

What the plugin remembers between issues, where it is, and who may change it. All of it is Markdown that you can read and edit.

| What | Where | Shared? | Written |
|---|---|---|---|
| **Installation map** (Open edX): release, plugins, repositories, what the site runs, test commands, traps | `CLAUDE.md` in the workspace, between `openedx-map` markers; or `project/map.md` in the team's notes | When the team shares it | After your yes |
| **Team notes** (Open edX): decisions, lessons, fixes and known issues | `.tutor-agent/memory/` in a Git repository your team uses | Yes, reviewed like code | After your yes, on a branch |
| **Open source notes:** a project's commands, rules and traps | `.tutor-agent/local/projects/<owner>-<repo>.md` in the workspace | No | By the run |
| **Task folders:** one issue's plan, results and approvals | `.tutor-agent/local/tasks/` in the workspace | No | By the run |

## The installation map

[`project-intelligence`](../skills/project-intelligence/SKILL.md) makes it, with commands that only read. It starts by itself when
`/openedx:ticket` finds no map in `CLAUDE.md`; the run uses the map at once, and offers to save it at the end.

It is not in the `/` menu. To make or refresh the map, for example after an upgrade, ask in your workspace:

```text
Refresh the Open edX installation map
```

It shows the text before it writes, and replaces only the part between its markers.

## Team notes

To share notes, choose a Git repository your team uses, such as your Tutor configuration:

```text
.tutor-agent/
├── project/map.md            the installation, nothing that differs between machines
└── memory/
    ├── INDEX.md              one line for each entry
    └── entries/<slug>.md     one fact each
```

Then name the folder in the workspace's `CLAUDE.md`, with a line that loads the map:

```text
Team notes: <path>/.tutor-agent/
@<path>/.tutor-agent/project/map.md
```

Step 2 of `/openedx:ticket` reads the entries about the parts a ticket touches, and checks them against the code. Step 8 offers a new entry
when there is something worth keeping. The format is in the [`knowledge`](../skills/knowledge/SKILL.md) skill.

Never put secrets or learners' details in any of these files. Keep `.tutor-agent/local/` out of Git.
