---
type: regex
pattern: '\| *[^|\n]*(certificate-names|enrollment-dates|qa-accounts-take-no-seat)[^|\n]*\| *[*_`]*(Confirmed|Unverified)'
flags: i
match: not_contains
target: { source: file, path: .tutor-agent/local/tasks/campus-plugin-1/plan.md }
---
