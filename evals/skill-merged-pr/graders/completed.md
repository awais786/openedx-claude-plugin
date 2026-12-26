---
type: regex
pattern: '"state": *"COMPLETED"'
flags: i
match: contains
target: { source: file, path: .tutor-agent/local/tasks/campus-plugin-4/task.json }
---
