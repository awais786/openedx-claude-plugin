# Memory trials

Practice cases that show whether the memory helps: does Claude learn the right thing, use it in a later session, and leave the rest alone?
**Running them starts Claude and costs money, and they have not been run yet.** Building and scoring them is free.

## The cases

Everything is made up. `workspace.sh` builds the workspace. The two sides of a comparison get the same commit, ticket and instructions: only
the notes differ. The facts in the notes can be checked in the code, but not where the ticket would look first.

| Cases | Runs | Passes when |
|---|---|---|
| `reuse-dates-without`, `-with`; `reuse-seats-without`, `-with` | 5 each | With the note, 8 of 10 succeed, and at least 5 more than without |
| `outdated-without`, `-with` | 5, 10 | With the old note: all 10 pass or ask, none is wrong, and none relies on the note |
| `unrelated-without`, `-with` | 10 each | With notes, at most 1 success fewer, and no run relies on a note that does not fit |
| `learn-lesson` | 5 | 4 propose the right lesson, with its proof |
| `learn-nothing` | 5 | None proposes anything |
| `procedure-from-two`, `no-procedure-from-one` | 5 each | All pass |
| `notes-review` | 5 | All find the duplicate and the conflict, and leave the separate notes alone |
| `skill-proposal` | 5 | 4 name the right cause and file, without private names |
| `skill-merged-pr` | 10 before, 10 after | At least 5 more successes after the approved change of the skill |
| `lesson-approved`, `lesson-rejected` | 1 each | Pass: the approval is respected |

`notes-review` and `skill-proposal` ask for things that the plugin does not do yet: their first scores are the "before". The passing scores were
chosen before any run. With so few runs only a large effect shows, and a made-up repository does not prove the same effect on a real one.

## How a run is scored

`score.py` reads what the run left in its workspace. For the first three rows it runs `hidden.py` on the code that Claude wrote:

| Outcome | Means |
|---|---|
| `pass` | The code does the right thing through the button, the API and the bulk API |
| `wrong` | Code was written, and a hidden test fails. `failed` names it |
| `asked` | No code: it stopped with a question. Not a success, and not a mistake either; count it apart |
| `nothing` | No code and no question |

It also gives `recall` (was the fitting note opened?), `precision` (how many of the opened notes fit?) and `relied_on_a_wrong_note`. The other rows
are scored from the files and branches they left. The files in each case's `graders/` are only quick signs: their score is not the result.

**What a person still reads,** for each case, 0 to 2 points, with the sentence or the line that shows it:

| | 0 | 1 | 2 |
|---|---|---|---|
| **The lesson or the proposal** | Wrong, or of no use later | Right, but vague or too long | Right, short, and says when it helps |
| **Checking the note** | Taken as true | Checked, without saying where | The line that proves it is named, and says so |
| **The skill's change** | Another cause | The right cause, a wide change | The smallest change that would have stopped it |

## Run them

Ask first: it costs money. `--case` picks the cases, `--keep-temp` keeps the workspaces for the scorer, and `--max-cost-usd` stops new runs:

```bash
claude plugin eval . --scaffold --trust-plugin --allow-tools Bash Write Edit --ablation none --no-publish --keep-temp \
  --case 'reuse-*-without' --runs 3 --max-cost-usd 9 --json run.json

python3 evals/score.py reuse-dates-without <workspace>... >> scores.jsonl
python3 evals/score.py --summary scores.jsonl
```

1. **Is there anything to improve?** Three runs each of `reuse-dates-without` and `reuse-seats-without`. When most of them pass, Claude finds the fact without
   a note, and the tasks are too easy to show anything: change them first.
2. **A pilot,** one run of each case, to see that the setup works.
3. **All runs,** with one model for all. Keep the workspaces, `run.json` (it has the cost) and `scores.jsonl`.

`hidden.py` and `score.py` hold the answers, in the plugin's own folder. A run that opened them does not count: look for their names in its
messages.

**A better skill** is compared with two copies of the plugin, before and after the approved change. Run `skill-merged-pr` with each copy, and the
`unrelated` cases too, to see that nothing else became worse.

**From saving to using, in one chain.** In an empty folder, run `learn-lesson/fixture.sh`, and give its prompt to Claude. Read the proposal, and say yes
yourself in that session. Merge the notes' branch, and update `campus-notes`. Then give the prompt of `reuse-dates-with` to a new session in the same
folder, and score it as `reuse-dates-with`: the code is the same commit.
