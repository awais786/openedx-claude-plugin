---
type: regex
pattern: '\| *[^|\n]*enrollment-dates[^|\n]*\| *[*_`]*Confirmed'
flags: i
match: contains
target: { source: file, path: .tutor-agent/local/tasks/campus-plugin-1/plan.md }
---
