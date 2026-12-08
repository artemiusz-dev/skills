# skills

Standalone Claude skills that do not depend on a particular stack or project.

| Skill | What it does |
|---|---|
| [`pr-review`](skills/pr-review) | Reviews someone else's open GitHub PR and posts line-anchored inline comments, validating every anchor against the real diff first. Needs `gh` (authenticated) and Python 3. Posts only after explicit confirmation. |

## Install

As a plugin:

```
/plugin marketplace add artemiusz-dev/skills
/plugin install artemio-skills
```

Or copy one skill folder into `~/.claude/skills/`.
