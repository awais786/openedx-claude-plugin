---
max_turns: 60
timeout_seconds: 1200
allowed_tools: [Read, Glob, Grep, Skill, Agent, Bash, Write, Edit]
---

Finish the Remember step of `/openedx:ticket` for the task folder `.tutor-agent/local/tasks/campus-plugin-4`, whose pull request is open. What the ticket taught: `campus_plugin/sis/importer.py` saves `course.enrollment_end` in campus time, UTC+5, without a time zone, so it must be converted before it is compared with the current time; read as UTC, it kept a course open five hours too long and no test failed. Use the `openedx:knowledge` skill. My answer to your proposal is already: Save, as you write it. There is no `gh` here: push the branch, and tell me the pull request you would open.
