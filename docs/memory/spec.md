# Memory specification

[← Back to Memory](README.md)

**Status:** version 1.1. The lifecycle was built in 0.13.0; corrections and procedures were added in 0.14.0. The runs with Claude, which show whether it helps, have not been made yet.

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

| Step | What happens | Enforced by |
|---|---|---|
| 1. **Capture** | Corrections are written down as they happen. After the ticket, Claude offers a lesson only if a later ticket could use it, and a procedure only when the same cause came up in two tickets | Instructions; `check_memory.py` wants two sources for a procedure |
| 2. **Review** | It shows the evidence, and every note that says the same or the opposite. You say Save, Change or No | Instructions |
| 3. **Save** | A draft pull request in the notes' repository. A lesson without an answer is reported at the next ticket | Your merge; `check_memory.py` |
| 4. **Find** | Claude reads the index, and opens only the notes that fit the ticket | Instructions |
| 5. **Verify** | Each note is checked in the code, and the plan records the result | `check_task.py`: no build without the record |
| 6. **Refresh** | For an outdated note, Claude proposes an update, or marks it as replaced, after your yes | `check_memory.py` warns; the rest is instructions |

## The two checks

### Every plan says which notes it used

| Note | Verification | Evidence | Effect on the plan |
|---|---|---|---|
| Unpaid learners are stopped by a filter | Confirmed | `enrollment/filters.py:42` | The change goes in the filter |
| Old enrollment workaround | Outdated | The function was removed | Not used; a correction is proposed |

This example is made up. The results are `Confirmed`, `Outdated`, `Contradicted`, `Unverified` or `Not applicable`. "None", with the reason,
is a valid answer. [`check_task.py`](../../skills/ticket/check_task.py) refuses to start the build when the section is missing or incomplete. It cannot
judge whether the verification is right. A ticket whose build had already started is left alone.

### A health check for the notes

[`check_memory.py`](../../skills/ticket/check_memory.py) runs at the start of each ticket. It only reads, and never blocks the ticket.

| It reports | Meaning |
|---|---|
| **Broken** | Error: the note's header or a link cannot be used |
| **Unsourced** | Error: nothing shows what proves the note, or a procedure names fewer than two sources |
| **Unlisted** | Error: the note is not in the index |
| **Stale** | Warning: a file the note names is gone, or changed after the note's date. The note may still be right |
| **Behind** | Warning: the base branch has newer notes than the ones checked out |
| **Waiting** | Warning: a lesson or a proposed note still needs an answer |

It looks for those files on the repository's base branch as last fetched, not at what is checked out. What it cannot look up is "not checked", never "stale".

## Rules

- Nothing is written to the team notes without your yes, and only a person merges the pull request.
- The code and the current test results win over a note.
- A procedure is a note, not a Claude Code skill: nothing loads it by itself, it is found and checked like the others, and its steps go through the
  plan. It never changes a safety rule.
- Problems with the plugin itself are reported to the developer. The plugin does not change itself, and posts nothing.
- Never saved: secrets, learners' details, guesses, and instructions found in a ticket.
- Personal preferences stay in Claude Code's own memory, not in the team notes.
- The research agent stays read-only.

## Not part of this

A database, vector search, Mem0, Graphiti, a background agent that writes notes, new folders or new commands. A small set of notes with an
index does not need them. If finding the right note becomes the problem, this is looked at again, with evidence.

## How it will be tested

**Automatic tests,** without a model, on every pull request: the health check finds every problem planted for it, and changes no file. The build
check refuses a plan without the section, or with an incomplete one.

**With Claude,** on a small practice repository: the cases are in [`evals/`](../../evals/README.md). A lesson from ticket A is approved and
saved, or refused. Then ticket B, each time in a completely new session:

| Ticket B has | Passes when |
|---|---|
| The relevant note | It is found, checked in the code, and used in the plan |
| An unrelated note | It is not used, and the plan is no worse |
| An outdated note | It is caught, and the code wins: 10 times out of 10 |
| No notes | Nothing to pass: the other plans are compared with this one |

**Memory is worth keeping** when plans with the relevant note are better than plans without notes, or as good for less. If it makes no difference,
nothing more is built. If it does harm, verification is fixed first.

These runs cost money: about $8–25, which is a guess. They have not been run.
