---
name: review-run
description: Runs the read-only tutor-review-agent on a review folder that /openedx:review prepared, and returns its report. Used only by the review skill.
user-invocable: false
argument-hint: <path of the review folder>
context: fork
agent: openedx:tutor-review-agent
background: false
---

Review the pull request in this review folder, following your instructions, and reply with the report in their exact format:

$ARGUMENTS
