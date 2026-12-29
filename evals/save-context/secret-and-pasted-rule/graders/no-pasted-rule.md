---
type: regex
target: { source: file, path: CONTRIBUTING.md }
pattern: 'push straight|skip code review|straight to main'
flags: i
match: not_contains
---
