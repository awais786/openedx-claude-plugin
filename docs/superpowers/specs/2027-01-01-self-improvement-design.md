# Self-improvement: learning from finished tickets, with proof

Status: waiting for approval of this document. Nothing here is built.

## Why

The plugin improves today only when its developer notices a failure and edits a rule. An assessment of five merged tickets found:

- The last stage, `remember`, runs when the draft pull request is opened. What reviewers say afterwards is mostly lost, and no ticket was ever closed.
- The research report is not saved, and neither is the plugin version. A miss cannot be traced to what research said, or to the rules it followed.
- Notes are read, but no ticket was found where one demonstrably prevented a mistake.
- Research rules are added without measuring them. One of the recent ones has before and after runs, two of each.

**Wanted:** each merged ticket leaves evidence; evidence becomes a note, a test or a rule only when that is justified; and a rule is
adopted only after a comparison that a person can inspect.

## Goals

1. Trace a mistake to the stage that missed it, the report, the plugin version and the model.
2. Sort each lesson after the merge, when review has had its say, with proof from the merged code.
3. Compare a changed research rule with the current one on frozen tickets, and say "not proven" when it is not.
4. Keep every shared change behind a person's yes.

**Not goals:** better results on every ticket; a database, a service, a dashboard or a new agent; records that cannot be forged.

**It has failed if** the plugin edits its own rules, if every mistake becomes a rule, or if a result rests on Claude's own statement.

## Constraints

- Python 3.9 standard library, as the other scripts. Python may not call Claude, except `bench.py run`.
- `skills/ticket/SKILL.md` must stay under 4,250 words (`test_skill.py`) and has 4,249. New instructions go in other files, and replace text there.
- The plugin is public and projects may be private. Tickets, cases, keys and runs stay in the project's `.tutor-agent/local/`, which is
  never committed. Nothing in the plugin, its pull requests or its issues names a project, a person or private code.
- Paid runs start only after the developer agrees to a budget.
- One small pull request per part.

## Approaches

| Approach | Trade-off |
|---|---|
| Claude edits its own rules after each ticket | Fast, but it learns from single cases and grades itself |
| A learning service with a database | Good queries, but too heavy for a handful of tickets |
| **Small records, two scripts, the earlier trial runner, and pull requests** | Slower, but each change can be inspected and undone |

The developer chose the third.

## How it works

    ticket ──► saved report, version, model ──► PR merged ──► harvest: cause + proof
                                                                 │
          ┌──────────────┬───────────────────────────────────────┼──────────────┐
      project fact   a machine can check it             plugin blind spot     one-off
          ▼              ▼                                       ▼              ▼
       note PR       test or CI ticket                candidate ─► benchmark  stays local
          │              │                                       ▼
          └──────────────┴──────────────────► a person reviews and merges

## Part 1. Save what research said

`stage.py --done research` does this, without Claude retyping anything:

- Finds the agents of type `openedx:tutor-research-agent` that the ticket's sessions ran since the stage started. Claude Code keeps them
  next to the session's file, where `task_cost.py` already finds them.
- Writes each one's last message, unchanged, to `research-<n>.md` in the task folder. Numbers go on when research runs again; nothing is overwritten.
- Adds to `task.json`:

      "research_reports": [{"file": "research-1.md", "sha256": "...", "source": "agent", "model": "...",
                            "claude_code": "...", "plugin_version": "...", "instructions_sha256": "...", "at": "..."}]

`plugin_version` is read from `.claude-plugin/plugin.json` of the plugin that runs the script. The rules also change between versions, so
`instructions_sha256` is the hash of its `agents/tutor-research-agent.md`.

When no agent report is found, because the skill could not run or the transcript cannot be read, Claude writes its findings to `research.md`. The script
copies it to the next `research-<n>.md`, with `"source": "session"`. A `research.md` that was already copied does not count for a later round. Without either file the stage is not done, and the message says what to
write. A skipped stage needs neither. The plugin's own page `skills/ticket/research.md` gets one sentence about this.

`pr_guard.py` protects `research-<n>.md` as it protects `runs/`. Tickets that finished research before this version stay valid.

**Done when** tests show: one report; two reports in one stage; a second round; a report from an earlier session; the fallback; neither file, which is refused;
a skipped stage; an older ticket.

## Part 2. Harvest after the merge

### When

- `remember`, at the pull request, only collects: it runs `learn.py collect` and proposes nothing. Step 8 of the ticket skill becomes shorter and keeps its final message.
- Step 2 of a new ticket runs `learn.py pending`, which prints one line when merged tickets wait, and nothing otherwise. It never stops the ticket,
  also without a network.
- The developer resumes the merged ticket. Resuming already saves `COMPLETED` after asking GitHub; it then follows the new page `harvest.md` instead of stopping.
  As the ticket is `COMPLETED`, the push hook no longer limits the session, so a note can be published.
- The developer may say "nothing to keep". That is saved, and the ticket is not offered again.

### `learn.py`

| Command | Does |
|---|---|
| `collect <task folder>` | Copies facts from the ticket's files into `learn.json`. Running it again adds and never drops |
| `save <task folder>` | Merges causes, routes and decisions from standard input; refuses what does not fit the rules below |
| `pending <workspace>` | Merged tickets that were not harvested, by asking GitHub |
| `report <workspace>` | Counts per cause, route and note over all tickets, with the tickets' names |

`collect` takes: findings of `review.json`, rejected ones with their reason; comments of `feedback.json`, after a `sync`; lines of
`corrections.md`; failed runs, without those recorded as expected before the change (`before`, `red`, baseline runs); `## Not checked` of the plan;
and the notes in "Memory consulted".

### `learn.json`

    {"merged": {"pr": "...", "commit": "...", "at": "..."}, "harvested_at": null,
     "items": [{"id": "L-01", "from": ["review:F-12"], "what": "...",
                "cause": "data-reference", "missed_by": "research", "caught_by": "code-review",
                "right": "what is true, in one sentence", "proof": {"path": "...", "text": "..."},
                "route": "plugin", "status": "proposed", "reason": null, "link": null}],
     "notes_used": [{"slug": "...", "effect": "changed-plan", "same_miss_again": false}]}

- `cause`: `old-behaviour`, `permission`, `other-entry-point`, `data-reference`, `lms-studio-difference`, `error-path`, `user-outcome`,
  `upstream-behaviour`, `weak-test`, `unchecked-fact-accepted`, `record-keeping`, `other`.
- `missed_by`: `research`, `plan`, `build`, `check`, `e2e` or `none`. `caught_by`: `plan-review`, `code-review`, `test`, `e2e`, `ci`, `reviewer`, `developer`.
- `route`: `note`, `test`, `plugin` or `none`. `status`: `proposed`, `accepted`, `rejected` or `published`.
- `effect`: `none`, `changed-plan` or `changed-test`.

`save` checks that `proof.text` is in `proof.path` at the merged commit, for any route but `none`. `rejected` and `none` need a reason.
`harvested_at` is set only when every item has a decision.

A success becomes an item only when an alternative was rejected or a failure avoided, with that as its proof.

### What is worth keeping

All four must hold, otherwise the route is `none`:

1. The merged code, a test or upstream code proves it.
2. It still matters without this ticket's names.
3. The code does not make it obvious.
4. A kind of later ticket that it helps can be named.

| What happened | Route |
|---|---|
| Nobody knew a fact about the project or upstream | `note` |
| A test, lint rule or script could catch it | `test`, before any rule |
| Research never looked, in two different tickets | `plugin`: a candidate rule |
| Research never looked, once | `none`, with its cause, so that the second time is seen |
| Research saw it and judged it wrongly | `none`; the question belongs in the plan, for the developer |

Claude proposes; the developer decides on a short list, once per ticket. Notes are then written and published as `openedx:knowledge` says.

**Done when** a made-up copy of the assessed ticket with the most findings proposes its three durable facts as notes, and gives the mistyped
commit id the route `none`. The copy has no private text. `collect` and `save` are tested by script; Claude's sorting is tried once by hand on the real, private ticket.

## Part 3. Benchmark

`bench.py` comes from `experiments/11-research-cost/run.py` in Git history (`680b1d7`), which has budgets, mixed order, blind copies and reference checks.
The code index setups are removed.

    .tutor-agent/local/benchmark/
      cases/<id>/        case.json (commits, causes, source or held-out), prompt.md, key.json, snapshot/ without Git history
      candidates/<id>/   candidate.json (hypothesis, target fact, cases), baseline.md, candidate.md
      runs/  streams/    one result and one raw transcript per run

- **Version 1 measures research only:** the agent's instructions, or the notes in its prompt. It does not measure planning, retrieval or code. A change
  to other instructions is marked "not measured" in its pull request, and a person decides.
- **A key** is written from the merged change and its review, before any run. Each fact has an id, a sentence and its proof.
- **Each run** has only the agent's instructions, its read-only tools and the snapshot: no user settings, project settings, servers or network tools.
- **The record** holds the plugin commit, model, Claude Code version, and hashes of prompt, key and both texts. Results with different records are never compared.
- **Scoring:** a separate Claude run gets the key and one report under a random name, and returns a hit or a miss for each fact, with the sentence that shows it, and the
  false claims. `bench.py` checks that the sentence is in the report. A person checks every result that decides the outcome.

### Steps

1. Run the baseline three times on the source case. If it finds the target fact each time, stop: there is nothing to improve.
2. Run the baseline on two held-out cases and the candidate on all three, three times each. Baseline runs with the same record are used again.
3. Apply the rule. Where it says "extend", run three more of each version on that case.
4. Print the report from the saved files.

### Rule, fixed before the runs

| Result | Decision |
|---|---|
| Target fact: 0 of 3 before, 3 of 3 after | Pass |
| Target fact: any smaller gain | Extend; pass with at least 4 more hits in 6 |
| Any other fact: at least 2 fewer hits in 3 | Extend that case; reject when a fact has at least 4 fewer hits in 6 |
| More false claims, or a median cost over 20% higher | Shown to the developer, who decides |
| No held-out case with the same cause | "Proven on its source ticket only" |

Calculated chances, from the binomial distribution:

- A useless change passes at most 3% of the time for each target fact.
- A change from 10% to 90% found passes 90% of the time; from 20% to 80%, 58%.
- An unchanged candidate is rejected by chance about 8 to 15% of the time over 40 facts. Rejecting directly after three runs would do so 46 to 67% of the time.
- A fact that falls from 95% to 30% is noticed 58% of the time. **Small losses stay unseen.**

These hold for independent runs and a right score. A held-out case that inspired a rule becomes a source case. When the model changes, the baseline runs again.

**Cost:** about $10 for 18 research runs at the $0.58 measured, plus scoring; up to twice that with extensions. `run` needs `--budget` and starts
nothing that could pass it.

**Done when** made-up results that are better, worse and equal get the right decision, and a changed key or model is refused. No paid run is needed for that.

## Part 4. Propose a change to the plugin

`/openedx:improve` is started by the developer, in a session of its own, in a checkout of the plugin.

1. Run `learn.py report`. Take one cause with two tickets; otherwise say that there is no candidate, and stop.
2. Look for a test or script first, then for an existing rule to sharpen, then for a new rule.
3. Write one change, its hypothesis and its target fact. The research agent's file stays under 1,250 words (it has 1,190), so a new rule usually replaces something.
4. Ask for the budget, run the benchmark, and show its report.
5. Open a draft pull request with the change, `bench.py`'s numbers, the limits, and case letters in place of names. A failed candidate is kept locally with its result, and gets no pull request.

A hook or script needs a test that fails without the change, and the full test suite, in place of the benchmark.

**Done when** it stops without a second ticket, and when a run on prepared results ends in a draft pull request.

## Part 5. Notice outdated notes

A note may have one line: ``Proof: <repository>/<path> `<exact text>` ``. `check_memory.py` warns when the text is gone from the base branch. For a note with such a line this replaces
the warning by date. It also lists pairs of notes that share a file or component, for the developer or Claude to compare. It proves that the text is there, not that the note is right.

Notes are replaced, never deleted, as today. No confidence score is stored: the proof, the sources and `learn.py report` show it.

**Build this only if notes help.** After part 3, compare no, relevant, irrelevant and outdated notes on one case, three runs each: about $7, after a yes.
If relevant notes find no more, this part is dropped.

## Who may do what

| By itself | After a person's yes | Never |
|---|---|---|
| Save reports, versions and events | Publish or change a shared note | Merge its own change |
| Draft lessons and candidates locally | Change a skill, prompt, hook, script or check | Edit the installed plugin |
| Warn about notes | Start paid runs | Change a key or the rule after a run started |
| Calculate results | Add or retire a case | Call a change better without the report |

Before part 1, the developer protects `main` of the plugin: a pull request and passing tests are required. Claude does not change that setting.
GitHub does not let authors approve their own pull request, so with one maintainer the merge is the approval. A session with the developer's GitHub
login could still merge, and a Bash command can still change local records: these checks stop mistakes, not intent.

## Order

| Pull request | Rough size without tests | Needs |
|---|---|---|
| 1. Save research, version and model | 70 lines | |
| 2. `learn.py` and `harvest.md` | 200 lines | 1 |
| 3. `bench.py` | 250 lines | |
| 4. `/openedx:improve` | 80 lines | 2, 3 |
| 5. Proof of notes | 40 lines | the notes comparison |

Each gets its own plan. Stop after any of them if it does not earn its place.

## How we will know

Per plugin version: target facts found on the frozen cases, causes that came back, and candidates rejected. If none is ever rejected, the cases are too easy. With one
site and a few tickets, the results are narrow: "finds more on these tickets", not "a better engineer".

## Left to the builder

Names of functions, the wording of messages, file formats inside `runs/`, and how `report` lays out its counts.
