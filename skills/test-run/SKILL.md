---
name: test-run
description: Runs the tutor-test-agent on Sonnet to execute given test, lint and migration commands against a worktree, and returns a short summary. Used by /openedx:ticket and /openedx:opensource in steps 5 and 6.
user-invocable: false
argument-hint: <worktree path, environment, and the exact commands to run>
context: fork
agent: openedx:tutor-test-agent
background: false
---

Run these checks, following your instructions, and reply with the summary in their exact format:

$ARGUMENTS
