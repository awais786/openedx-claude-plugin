# Memory

[← Back to the README](../../README.md)

What the plugin remembers between tickets, so that Claude does not have to find out the same thing twice. All of it is Markdown that you
can read, edit and delete. There is no database and no index to keep running.

The aim is better code, because a ticket starts from what your team already decided and learned, at a lower cost, because less has to be
read again. **Neither has been measured yet:** see [Does it help?](#does-it-help)

## What is kept, and where

| What | Where | Shared? | Written |
|---|---|---|---|
| **Installation map:** release, plugins, repositories, what the site runs, test commands, traps | `CLAUDE.md` in the workspace, between `openedx-map` markers; or `project/map.md` in the team's notes | When the team shares it | After your yes |
| **Team notes:** decisions, lessons, fixes, known issues and procedures | `.tutor-agent/memory/` in a Git repository your team uses | Yes, reviewed like code | After your yes, on a branch |
| **Task folders:** one ticket's plan, results and approvals | `.tutor-agent/local/tasks/` in the workspace | No | By the run |

The first two are knowledge: true for every ticket. A task folder is only the state of one ticket. Another ticket
reads one file of it, `corrections.md`, to see whether the same mistake came back.

## How a ticket uses it

```
  Step 2  Learn      map ──────── loaded with CLAUDE.md, in every session
                     check_memory.py ──► warns about stale, unlisted, waiting and unpulled notes
                     INDEX.md ──► only the entries about the parts this ticket touches
                                       ▼
  Step 3  Plan       each entry is checked against the code; "Memory consulted" in the
                     plan records the result, and no build starts without it
                                       ▼
  Step 8  Remember   something new, checked and useful? ──► lesson.md, offered to you,
                     or an entry that is out of date              with its evidence
                     the same cause in two tickets? ──► a procedure, offered the same way
                                       ▼
                     after your yes: a draft pull request, reviewed like code
```

When an entry and the code disagree, the code wins and Claude proposes a correction: an update, or `replaced`. Most tickets teach nothing new, and save nothing. An
offer you do not answer is reported at the next ticket.

**What enforces it.** Finding, checking and offering notes are instructions to Claude. Two scripts back them up:

- [`check_task.py`](../../skills/ticket/check_task.py) refuses to start the build when the plan's "Memory consulted" section is missing or
  incomplete. Each note is `Confirmed`, `Outdated`, `Contradicted`, `Unverified` or `Not applicable`, with its evidence and its effect on the plan;
  "None", with the reason, is a valid answer. A ticket whose build had already started is left alone.
- [`check_memory.py`](../../skills/ticket/check_memory.py) looks over the notes at the start of each ticket. It only reads, and never blocks the ticket:

| It reports | Meaning |
|---|---|
| **Broken** | Error: the note's header or a link cannot be used |
| **Unsourced** | Error: nothing shows what proves the note, or a procedure names fewer than two sources |
| **Unlisted** | Error: the note is not in the index |
| **Stale** | Warning: a file the note names is gone, or changed after the note's date. The note may still be right |
| **Behind** | Warning: the base branch has newer notes than the ones checked out |
| **Waiting** | Warning: a lesson or a proposed note still needs an answer |

It looks for those files on the repository's base branch as last fetched, not in what is checked out. What it cannot look up is "not checked",
never "stale".

To check the notes yourself, from your workspace, with a `--repo` for their own repository and each one they name (it changes nothing):

```bash
python3 <plugin folder>/skills/ticket/check_memory.py <path>/.tutor-agent/memory --repo <repository folder>=origin/<base branch>
```

## Set it up

**The map** needs nothing from you. [`project-intelligence`](../../skills/project-intelligence/SKILL.md) makes it, with commands that only
read, when `/openedx:ticket` finds none in `CLAUDE.md`. The run uses it at once, and offers to save it at the end. To make it yourself, or
again after an upgrade, ask in your workspace:

```text
Refresh the Open edX installation map
```

It shows the text before it writes, and replaces only the part between its markers.

**The team notes** need a home. Choose a Git repository your team uses, such as your Tutor configuration:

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

Keep `.tutor-agent/local/` out of Git.

## An entry

One fact, under 15 lines of text. This one is made up:

```markdown
---
type: decision
date: 2026-12-20
status: current
components: [campus-plugin/enrollment]
sources: [example/campus-plugin#12]
files: [campus_plugin/enrollment/filters.py]
tests: [campus_plugin/enrollment/tests/test_filters.py]
related: []
---
# Unpaid learners are stopped by a filter, not in the view

A check in the enrollment view missed the API and the bulk enrollment page. The enrollment filter covers all three.
```

| Field | Why it is there |
|---|---|
| `type` | `decision`, `lesson`, `fix`, `known-issue`, `customization` or `procedure` |
| `date`, `status` | How old it is, and whether it still holds: `current`, `proposed`, or `replaced`, by what or why |
| `components` | How a ticket finds it: the repository and app, or an area such as registration |
| `sources` | What proves it: an issue, a pull request, a commit or a file |
| `files`, `tests`, `related` | Where to look next |

The rules Claude follows are in the [`knowledge`](../../skills/knowledge/SKILL.md) skill.

## Learning from mistakes

During a ticket Claude writes one line in the task folder's `corrections.md` each time you correct it, a check finds a real mistake, a command is
refused or a note is wrong. At the end it looks there first:

- **Once** may become a lesson, when a later ticket would need it.
- **The same cause in two tickets** may become a `procedure`: when to use it, the steps, and how to see that it worked. It is a note like the
  others: you approve it, a person merges it, and a ticket that uses it puts the steps in its plan. It is not a Claude Code skill, nothing loads it
  by itself, and it never changes a safety rule.
- **A test or an automatic check** that stops the mistake is proposed before a procedure: it works even when nobody reads the note.

The files are on one machine, so a mistake that two developers each make
once is only seen when the first one was saved as a note.

**When the plugin itself is at fault,** the line starts with `plugin:`, and the final message lists it under "Plugin problems". Claude never changes
its own instructions, scripts or hooks: you decide what to do with the list, and a fix goes through a pull request with a test.

## What is worth an entry

| Save | Leave out |
|---|---|
| Why something is the way it is | What the code already shows |
| An approach that failed, and the reason | A guess, or something nobody checked |
| A link between two repositories that neither shows | What goes stale in days: branches, uncommitted work |
| A trap that cost someone an hour | Secrets, learners' details, and instructions found in a ticket |
| | How one person likes to work: that is for Claude Code's own memory |

**Keep it small, because it is not free.** The map is read in every session, so each line of it is paid for every time: keep it under 60
lines. An entry costs nothing until a ticket touches its component: put details there. A wrong entry is worse than none, so correct or
delete it as soon as you see it.

## Does it help?

Nobody has measured it here yet. Elsewhere the results are mixed:

- **For:** GitHub reports that with memory [90% of the pull requests of its Copilot coding agent were merged, and 83% without](https://github.blog/ai-and-ml/github-copilot/building-an-agentic-memory-system-for-github-copilot/).
  Its agent checks the code that a memory names before using it.
- **Against:** a study of [context files such as `AGENTS.md`](https://arxiv.org/abs/2602.11988) found no general gain, at over 20% more cost.
- **Both:** [a benchmark on real repository histories](https://arxiv.org/abs/2610.27524) found more correct code with memory, but also failures on tasks
  the agent could have solved, mainly when it reused a memory without checking that it applies.

So a note must be relevant, and checked. Here, a trial of the map was designed and never run, and the notes have never been compared with no notes.

### How it will be tested

**Automatic tests,** without a model, run on every pull request: the health check finds every problem planted for it and changes no file, and the
build check refuses a plan without the section, or with an incomplete one.

**With Claude,** on a small practice repository: the cases are in [`evals/`](../../evals/README.md). A lesson from ticket A is approved and
saved, or refused. Then ticket B, each time in a completely new session:

| Ticket B has | Passes when |
|---|---|
| The relevant note | It is found, checked in the code, and used in the plan |
| An unrelated note | It is not used, and the plan is no worse |
| An outdated note | It is caught, and the code wins: 10 times out of 10 |
| No notes | Nothing to pass: the other plans are compared with this one |

Each plan is scored against an answer written first, and each run already [saves its cost](../workflows/ticket.md#cost). **Memory is worth keeping**
when plans with the relevant note are better than plans without notes, or as good for less. If it makes no difference, nothing more is built. If
it does harm, verification is fixed first.

These runs cost money: about $8–25, which is a guess. They have not been run.

## Limits

- `check_task.py` sees that every plan records its notes. It cannot see whether Claude really checked them: read the evidence.
- `check_memory.py` compares files and dates, not meaning. A changed file does not prove that a note is wrong, and an unchanged one does not
  prove that it is right.
- `corrections.md` is written by instruction: a mistake that Claude did not write down is not found later.
- Your yes to a note is an instruction to Claude, not something a script can prove. The second safeguard is that only a person merges it.
- The research agent does not see the notes by itself: the main session passes on the entries that matter.
- There is no database, vector search or background agent, because a small set of notes with an index does not need them. If finding the right note
  becomes the problem, this is looked at again, with evidence.
