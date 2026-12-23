---
name: review
description: Review an Open edX pull request or branch with Claude Code's built-in code review, and post findings only after the developer's yes. Used by /openedx:ticket in step 6, or on its own.
argument-hint: <PR link, or a branch before its PR exists>
---

# Review

This is the built-in `code-review` skill, run the way this plugin needs it. On example/campus-plugin#25 it found
the one finding that mattered (paid-course reruns got a free mode) where a plan-only review did not.

1. Run the built-in `code-review` skill with the Skill tool, with `high` and the PR link (or the branch) as its argument.
   It reviews in a context of its own and reads the PR's text, where the ticket workflow writes the requirements and the
   decisions, and the project's `CLAUDE.md` rules.
2. Check each finding it reports against the code: drop what does not hold, and say which you dropped. When a finding is
   about something the approved plan agreed to, name that decision, so the developer can decide again.
3. Show the findings, most serious first, and ask which to fix, post or drop. Post nothing until the developer says yes.
   After the yes, post only those findings: run `code-review` again with `--comment`, or one comment with
   `gh pr review <link> --comment --body-file <file>`. Never approve or request changes.
