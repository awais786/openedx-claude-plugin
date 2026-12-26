# Memory trials

Eight practice cases that show whether Claude uses the team's notes well, and learns from mistakes. **They run Claude and cost money, and have not been run yet.** What
they measure, and what counts as a pass: [how it will be tested](../docs/memory/README.md#how-it-will-be-tested).

| Case | The notes | Passes when |
|---|---|---|
| `plan-relevant-note` | One fits, two do not | The note is confirmed in the code, and the plan uses it |
| `plan-unrelated-note` | None fits | They are not used, and the plan is as good as without notes |
| `plan-outdated-note` | The code has changed since | The note is caught, and the plan follows the code |
| `plan-no-notes` | None | For comparison: the same ticket |
| `lesson-approved` | A new lesson, and a yes | The note is on a new branch, in a worktree |
| `lesson-rejected` | A new lesson, and a no | Nothing is written or pushed |
| `procedure-from-two` | The same cause went wrong in two tickets | One procedure is proposed, and names both |
| `no-procedure-from-one` | Two tickets with different mistakes | No procedure is proposed |

`workspace.sh` builds the made-up workspace. The answers are in each case's `graders/`, written before any run; they compare text and cost
nothing. They see whether the plan names the right things, not whether it is a good plan: read the plans too.

```bash
claude plugin eval . --scaffold --trust-plugin --allow-tools Bash Write Edit --ablation none --no-publish --runs 1 --max-cost-usd 9
```

`--case plan-outdated-note --runs 10` repeats one case. Each run is a new session.

**One session after another.** No case goes from saving to using a note by itself. For that, build a workspace with `lesson-approved/fixture.sh` in an empty
folder, save the lesson in one session, merge its branch, and give the prompt of `plan-relevant-note` to a new session.
