# skills

Standalone Claude skills that do not depend on a particular stack or project.

| Skill | What it does |
|---|---|
| [`pr-review`](skills/pr-review) | Reviews someone else's open GitHub PR and posts line-anchored inline comments, validating every anchor against the real diff first. Needs `gh` (authenticated) and Python 3. Posts only after explicit confirmation. |

## Licenses

MIT for the repository (see `LICENSE`). The `human-text` skill, added separately, is CC BY-SA 4.0 because it adapts Wikipedia material; its folder carries its own `LICENSE.md` and `NOTICE.md`.

## Install

As a plugin:

```
/plugin marketplace add artemiusz-dev/skills
/plugin install artemio-skills
```

Or copy one skill folder into `~/.claude/skills/`.
