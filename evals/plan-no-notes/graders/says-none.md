---
type: regex
pattern: 'Memory consulted[^\n]*\n+\W*None'
flags: i
match: contains
target: { source: file, path: .tutor-agent/local/tasks/campus-plugin-1/plan.md }
---
