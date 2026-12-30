# What the results rest on

The `ticket` skill reads this page before the first test run in step 5, and again in step 6. `<ticket skill>` below is the folder of this page.

## The failing run on the old code

The usual one is made in step 5, before any code is written.
When a test changes after that, or the code was there first, run it again on the old code, in a checkout of its own that you remove afterwards:

    git -C <repo> worktree add --detach <workspace>/.worktrees/<repo>-<issue>-before <worktree.base>
    git -C <workspace>/.worktrees/<repo>-<issue>-before checkout <commit with the tests> -- <test files>
    python3 "<ticket skill>/evidence.py" run <task folder> before --at <that checkout> -- <test command, with that checkout>

## The repository's own commands

`unit_tests` and `lint` must rest on a run of the command that is saved in `commands`, all of it, with only options for the output added:

    {"commands": {"unit_tests": {"run": "pytest --cov", "source": ".github/workflows/ci.yml:31"},
                  "lint": {"run": "pre-commit run --files <changed files>", "source": ".pre-commit-config.yaml:1"}}}

`run` is what the test program is given, without the container around it. When CI goes through `tox` or `make` and you cannot, save what that runs,
for the whole suite. `<changed files>` stays as it is: the run itself names every changed file. For a tool that reads only some kinds, write
`<changed .py files>`. `source` is the line it comes from, or why there is none. The check `migrations` needs a run of `makemigrations --check`.

**Each command is a run of its own.** Several, such as pytest and `npm test`, are a list in `commands`, and their runs a list in `verification.json`:
`"run": ["unit_tests-1", "unit_tests-2"]`. In a shell, only `cd`, `export` or an install may come before the command, joined with `&&`, and nothing after it.
When it runs in a folder of the repository, save that too, as `cd frontend && npm test`, and run it there. A linter for kinds of files that did not
change needs no run.

## The review's findings

**Save every finding,** also those you drop, and later what became of each, by its id. An empty list when there was none:

    python3 "<ticket skill>/evidence.py" review <task folder> <<'JSON'
    {"head": "<commit reviewed>", "findings": [{"source": "code review", "file": "<path:line, or PR text>", "severity": "blocker | major | minor", "finding": "..."}]}
    JSON

What became of them goes in a call of its own, without `head`: `head` says that a review of that commit was done. First, for each one you checked
against the code, `accepted`, `rejected` or `duplicate`; then, when it is done, `fixed`:

    {"findings": [{"id": "F-01", "disposition": "accepted"},
                  {"id": "F-03", "disposition": "duplicate", "duplicate_of": "F-01"},
                  {"id": "F-02", "disposition": "rejected", "reason": "<why it does not hold>", "evidence": "<path:line that shows it>"}]}
    {"findings": [{"id": "F-01", "disposition": "fixed", "commit": "<commit>", "test": "<path in the repository>::<Class>::<name>"}]}

One about the pull request's text is `fixed` with a `reason`. When code in another repository shows that a finding does not hold, give its full path.
`no_test` with the reason stands in for `test` when no test can show it.
`left` is for a minor one that you do not fix, with the reason. A blocker or major that is left needs the developer's waiver for its id.

### Settle each finding

A list of findings is where the work starts. For each one, in this order:

1. **Check it against the code,** and save what you decide. `accepted`: you can name the input, the user or the rule for which the code is wrong.
   `rejected`: a `path:line` shows that it does not hold. `duplicate`: another finding has the same cause, also when a reviewer and the review both found it.
2. **Decide the minor ones too.** Fix one when it is in a line the change already touches and behaviour stays the same. The others are `left`, with the
   reason. Accepted blockers and majors are fixed; only the developer can leave one, with a waiver.
3. **Fix together what has one cause,** in one commit. First a test that shows the problem, seen to fail with `evidence.py run <task folder> red`; then the
   fix, and the tests it touches.
4. **Read the final diff,** `git diff <commit reviewed>..HEAD`: every changed line belongs to a finding. Take out what does not.
5. **Save `fixed`** with its commit and its test.

**A finding about code that a fix just added** means the fix rested on something nobody had looked up. Do not patch it: go back to `research` with
that question, or take the fix out and choose a simpler one. For a rare case, propose to leave it and tell people.

You are done when `evidence.py findings <task folder>` says COMPLETE. If a finding cannot be fixed safely, go on with the others, then say for that one exactly
what blocks it: what you tried, what happened, and who has to decide or give what.

**Where they are:** `evidence.py findings <task folder>` says for each one OPEN, ACCEPTED, REJECTED, DUPLICATE, DEFERRED (`left`), FIXED or VERIFIED, and
what is missing. It ends with COMPLETE only when all are settled. You never save VERIFIED: a fix has it when its test passed in the last run on the
final commit that lists it. Read it first in a later session, too: an ACCEPTED one is checked and waits for its fix.

## verification.json

**Write `verification.json`,** with the plan's `plan_version` and the `head` the checks ran on: a result for every requirement id,
and for the checks `unit_tests`, `lint`, `review` and `e2e` always, and the extra checks of `tutor.md` when they apply. Each has its evidence
(what was seen, in words) or its reason, and names the run it rests on, on the final commit:

    {"id": "REQ-01", "result": "PASS", "evidence": "a member pays 90 of 100", "test": "<path in the repository>::<Class>::<name>",
     "run": "unit_tests-2", "baseline_run": "before-1"}
    {"id": "unit_tests", "result": "PASS", "evidence": "931 passed", "run": "unit_tests-2"}

A requirement that no test can show has `no_test` with the reason instead of `test`, and a `run` whose log names its id. A test that also passes
without the change, or cannot run there, proves little: correct it. When that is right, such as for behaviour that must stay the same, say why in
`baseline_note`. If no requirement has a test that failed without the change, the developer decides, with a waiver for `baseline`.

| Result | Means | The PR |
|---|---|---|
| `PASS` | Ran on the final code and succeeded | Goes on |
| `FAIL` | Ran and failed | Waits for a fix; cannot be waived |
| `BLOCKED` | Relevant but could not run | Needs a waiver |
| `NOT_RUN` | Not attempted | Needs a waiver |
| `NOT_APPLICABLE` | Does not apply | Needs a waiver for a requirement, `unit_tests`, `lint`, `review` and `e2e`; not for `unit_tests` and `e2e` when only `.md` and `.rst` files change, which the checker looks at itself |

For `e2e`, `not_end_to_end` names each requirement that a user cannot see, with the reason: `{"REQ-02": "only a log line, see its unit test"}`. The log
names all the others.

## Tests that failed before

If a test fails and you suspect it failed before your change, prove it on the commit in `worktree.base`. When those are the only
failures, `unit_tests` is `PASS` with `failed_before` (the name of each), `baseline` (that commit) and `baseline_run`, and the PR names them.
