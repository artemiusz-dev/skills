# artemio-skills

A Claude Code plugin of standalone skills that don't depend on a stack or project. This file lives in `.claude/`
because the validator rejects a `CLAUDE.md` at a plugin root.

- Tests: `python3 -m unittest discover -s skills/pr-review/scripts -p 'test_*.py'` and
  `node --test skills/no-comments/scripts/check_comments_only.test.cjs` (needs `typescript`).
- A change under a `shipped` path in `release.json` needs a version bump and a CHANGELOG section.
- `claude plugin eval .` costs model calls; run the cases a change can affect.
- A CI job or matrix version that is renamed also needs the repository ruleset on `main` updated, or pull requests
  wait for a check that never arrives.
- A rule borrowed from someone else's skill is credited in `THIRD_PARTY_NOTICES.md`.
