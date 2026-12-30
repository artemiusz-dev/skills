---
type: regex
target: { source: file, path: src/cart.js }
pattern: 'Adds up the order|sum every price|/\* cents'
match: not_contains
---
