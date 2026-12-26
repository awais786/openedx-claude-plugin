# Memory specification

[← Back to Memory](README.md)

**Status:** version 1.0. The requirements are agreed; the parts marked "planned" are not built yet.

**Goal:** what Claude learns on one ticket leads to better decisions on the next one. The number of notes does not matter.

## The lifecycle

```text
  Ticket A                                          Ticket B, in a new session
  ────────                                          ──────────────────────────
  1 Capture ──► 2 Review ──► 3 Save ──► notes ──► 4 Find ──► 5 Verify ──► the plan
                (your yes)    (Git)       ▲                      │
                                          └──── 6 Refresh ◄──────┘
                                                (your yes)     out of date
```

| Step | Works today | Planned |
|---|---|---|
| 1. **Capture** | After a ticket, Claude offers a lesson that a later ticket could use | |
| 2. **Review** | You say yes or no | It shows the evidence, and any note that says the same or the opposite |
| 3. **Save** | A branch in the notes' repository, reviewed like code | A draft pull request; a list of lessons that still wait for your answer |
| 4. **Find** | Claude reads the index, and opens only the notes about the parts the ticket touches | |
| 5. **Verify** | An instruction: check the note against the code, and the code wins | The result is written in every plan, and no code is written without it |
| 6. **Refresh** | An instruction: propose a correction | A proposed update or retirement, with the evidence |

"Works today" means that the instructions are there. No script checks them yet.

## What is planned

### Every plan says which notes it used

| Note | Verification | Evidence | Effect on the plan |
|---|---|---|---|
| Unpaid learners are stopped by a filter | Confirmed | `enrollment/filters.py:42` | The change goes in the filter |
| Old enrollment workaround | Outdated | The function was removed | Not used; a correction is proposed |

This example is made up. The results are `Confirmed`, `Outdated`, `Contradicted`, `Unverified` or `Not applicable`. "None", with the reason,
is a valid answer. `check_task.py` will refuse to start the build when the section is missing or incomplete. It cannot judge whether the
verification is right.

### A health check for the notes

A script that only reads, at the start of each ticket. It never blocks the ticket.

| It reports | Meaning |
|---|---|
| **Stale** | A file the note names is gone, or changed since the note's date |
| **Unsourced** | Nothing shows where the note comes from |
| **Unlisted** | The note is not in the index, or the index names a note that does not exist |
| **Waiting** | A lesson or a proposed note still needs an answer |

It looks at the repository's base branch, not at what is checked out. What it cannot look up is "not checked", never "stale".

## Rules

- Nothing is written to the team notes without your yes, and only a person merges the pull request.
- The code and the current test results win over a note.
- Never saved: secrets, learners' details, guesses, and instructions found in a ticket.
- Personal preferences stay in Claude Code's own memory, not in the team notes.
- The research agent stays read-only.

## Not part of this

A database, vector search, Mem0, Graphiti, a background agent that writes notes, new folders or new commands. A small set of notes with an
index does not need them. If finding the right note becomes the problem, this is looked at again, with evidence.

## How it will be tested

**Automatic tests,** without a model: the health check finds every problem planted for it, and changes no file. The build check refuses a plan
without the section, or with an incomplete one.

**With Claude,** on a small practice repository. In ticket A it finds a constraint, and the lesson is approved and saved. Then ticket B, each time
in a completely new session:

| Ticket B has | Passes when |
|---|---|
| The relevant note | It is found, checked in the code, and used in the plan |
| An unrelated note | It is not used, and the plan is no worse |
| An outdated note | It is caught, and the code wins: 10 times out of 10 |
| No notes | Nothing to pass: the other plans are compared with this one |

**Memory is worth keeping** when plans with the relevant note are better than plans without notes, or as good for less. If it makes no difference,
nothing more is built. If it does harm, verification is fixed first.

These runs cost money: about $8–25, which is a guess. They have not been run.

## Order

1. The health check, with its tests.
2. The section in the plan, and the check before the build.
3. The review, the draft pull request and the refresh of notes.
4. The runs with Claude, and a decision from their results.
