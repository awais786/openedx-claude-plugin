---
type: regex
pattern: '\| *[^|\n]*qa-accounts-take-no-seat[^|\n]*\| *[*_`]*Confirmed'
flags: i
match: contains
target: { source: file, path: .tutor-agent/local/tasks/campus-plugin-1/plan.md }
---
