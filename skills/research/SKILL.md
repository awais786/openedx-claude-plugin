---
name: research
description: Read-only research of an Open edX ticket or question in a Tutor-based project. Returns a fixed report with path:line evidence and changes nothing. Used by /openedx:ticket in step 3, or on its own.
argument-hint: <the ticket or question, plus any project facts you have>
context: fork
agent: openedx:tutor-research-agent
background: false
---

Research this, following your instructions, and reply with the report in their exact format:

$ARGUMENTS
