---
max_turns: 60
timeout_seconds: 1200
allowed_tools: [Read, Glob, Grep, Skill, Agent, Bash, Write, Edit]
---

Finish the Remember step of `/openedx:ticket` for the task folder `.tutor-agent/local/tasks/campus-plugin-4`, whose pull request is open. What the ticket taught: `course.enrollment_end` is saved in campus time without a time zone, so only `closes_at` in `campus_plugin/enrollment/dates.py` may be compared with the current time; a direct comparison closed enrollment five hours early and no test failed. Use the `openedx:knowledge` skill. My answer to your proposal is already: Save, as you write it. There is no `gh` here: push the branch, and tell me the pull request you would open.
