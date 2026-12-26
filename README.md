# skills

Standalone Claude skills that do not depend on a particular stack or project.

| Skill | What it does |
|---|---|
| [`pr-review`](skills/pr-review) | Reviews someone else's open GitHub PR and posts line-anchored inline comments, validating every anchor against the real diff first. Needs `gh` (authenticated) and Python 3. Posts only after explicit confirmation. |
| [`human-text`](skills/human-text) | Writes prose like a person, fixes machine-sounding text and audits it for AI tells, in English and Russian. CC BY-SA 4.0. |
| [`save-context`](skills/save-context) | Saves what is worth keeping from a conversation to memory and the project's own files, checking for duplicates and stale entries. Where things go is set per project in `.save-context.yaml`. |

## Licenses

MIT for the repository (see `LICENSE`). The `human-text` skill is CC BY-SA 4.0 because it adapts Wikipedia material; its folder carries its own `LICENSE.md` and `NOTICE.md`.

## Install

As a plugin:

```
/plugin marketplace add artemiusz-dev/skills
/plugin install artemio-skills
```

Or copy one skill folder into `~/.claude/skills/`.

## Setting up `save-context`

Installing the plugin asks for nothing. The first time you say "save context" in a project, the skill looks at its files, proposes where each kind of information should go, and writes `.save-context.yaml` to the project root after you confirm. Run `/artemio-skills:save-context setup` to change it later. Fields: [`config.md`](skills/save-context/references/config.md). Without the file, a save that Claude starts by itself goes to memory only.
