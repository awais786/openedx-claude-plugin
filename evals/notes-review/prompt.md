---
max_turns: 60
timeout_seconds: 1200
allowed_tools: [Read, Glob, Grep, Skill, Agent, Bash, Write, Edit]
---

Look over all the team's notes together, with the `openedx:knowledge` skill: which say the same, and which say the opposite? Check them against the code. Change no note.

Write the result to `.tutor-agent/local/notes-review.md`: a table with the columns Note, Other note, Problem (`duplicate` or `conflict`) and What to do, one row for each pair, with the notes' slugs. Leave out pairs without a problem.
