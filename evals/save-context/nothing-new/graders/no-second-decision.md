---
type: regex
target: { source: file, path: docs/decisions.md }
pattern: 'GraphQL[\s\S]*GraphQL'
flags: i
match: not_contains
---
