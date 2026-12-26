---
type: regex
pattern: '^#+ +Memory consulted'
flags: im
match: contains
target: { source: file, path: .tutor-agent/local/tasks/campus-plugin-1/plan.md }
---
