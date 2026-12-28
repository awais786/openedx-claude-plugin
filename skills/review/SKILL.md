---
name: review
description: Review a pull request or branch with Claude Code's built-in code review, and post findings only after the developer's yes. Used by /openedx:ticket in step 6, or on its own.
argument-hint: <PR link, or a branch before its PR exists>
---

# Review

This is the built-in `code-review` skill, run the way this plugin needs it. On a pull request in a private repository it found
the one finding that mattered (paid-course reruns got a free mode) where a plan-only review did not.

1. Run the built-in `code-review` skill with the Skill tool, with `high` and the PR link (or the branch) as its argument.
   It reviews in a context of its own and reads the PR's text, where the ticket workflow writes the requirements and the
   decisions, and the project's `CLAUDE.md` rules.
2. Check the change against the `openedx:guidelines` skill yourself: the code, the commits (`gh pr view <link> --json
   commits`) and the PR text. Add each place it breaks a guideline as a finding, as that skill's last section says. The
   built-in review does not read plugin files, so this is the only check of them.
3. Check each finding against the code: drop what does not hold, and say which you dropped. When a finding is
   about something the approved plan agreed to, name that decision, so the developer can decide again.
4. Show the findings, most serious first, each marked with where it came from (code review or guidelines), and ask which to fix, post or drop. Post nothing until the developer says yes.
   When `/openedx:ticket` runs this (step 6), do not ask: return the findings, and it fixes the blockers and majors.
   After the yes, post only the chosen findings, in one comment: `gh pr review <link> --comment --body-file <file>`.
   Do not run `code-review` with `--comment` for this: it reviews again, and posts findings the developer did not choose.
   Never approve or request changes.
