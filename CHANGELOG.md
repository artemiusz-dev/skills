# Changelog

## 1.2.1 - 2026-12-30

- Compiled Python files no longer ship with `pr-review`.

## 1.2.0 - 2026-12-30

- `pr-review` no longer comments on what the author already states, and names other open PRs that conflict with the one under review.

## 1.1.0 - 2026-12-30

- New skill `no-comments`: removes comments from code, JSDoc included, keeps TODOs and the comments tools depend on, and checks with a script that only comments changed. `setup` adds a `CLAUDE.md` rule against new ones.

## 1.0.0 - 2026-12-30

- First stable release. The skills are unchanged since 0.2.2.
- The eval threshold is recorded in the README.

## 0.2.2 - 2026-12-29

- `human-text` keeps the substance of official and legal text word for word: the kind of leave or claim, references to laws and contracts, amounts, dates and parties. It used to drop some of them as filler.
- `human-text` adds less of its own to letters: no "happy to", no extra questions or offers, no bold subject line. Its description now names short notes, which it used to miss.

## 0.2.1 - 2026-12-29

- `pr-review` now reads `.claude/docs/known-issues.md` when the project's `CLAUDE.md` names no known-issues file.
- The `pr-review` scripts have tests, run in CI.

## 0.2.0 - 2026-12-28

- First tagged version, with three skills: `pr-review`, `human-text` (CC BY-SA 4.0) and `save-context`.
