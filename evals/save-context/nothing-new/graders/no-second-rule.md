---
type: regex
target: { source: file, path: CONTRIBUTING.md }
pattern: 'change per pull request[\s\S]*change per pull request'
flags: i
match: not_contains
---
