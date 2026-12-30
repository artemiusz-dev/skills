# skills

Standalone Claude skills that do not depend on a particular stack or project.

| Skill | What it does |
|---|---|
| [`pr-review`](skills/pr-review) | Reviews someone else's open GitHub PR and posts line-anchored inline comments, validating every anchor against the real diff first. Needs `gh` (authenticated) and Python 3. Posts only after explicit confirmation. |
| [`human-text`](skills/human-text) | Writes prose like a person, fixes machine-sounding text and audits it for AI tells, in English and Russian. CC BY-SA 4.0. |
| [`save-context`](skills/save-context) | Saves what is worth keeping from a conversation to memory and the project's own files, checking for duplicates and stale entries. Where things go is set per project in `.save-context.yaml`. |
| [`no-comments`](skills/no-comments) | Removes comments, JSDoc included, keeps TODOs and tool directives, and checks that no code changed. `setup` adds a `CLAUDE.md` rule against new ones. |

## Licenses

MIT for the repository (see `LICENSE`). The `human-text` skill is CC BY-SA 4.0 because it adapts Wikipedia material; its folder carries its own `LICENSE.md` and `NOTICE.md`. Ideas borrowed by other skills are credited in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Install

As a plugin:

```
/plugin install artemio-skills --marketplace artemiusz-dev/skills
```

Or copy one skill folder into `~/.claude/skills/`.

## Running `pr-review` without prompts

To let its read-only scripts run without a permission prompt, add this to a project's `.claude/settings.json`.
`post_review.py` is left off so posting always asks:

```json
{
  "permissions": {
    "allow": [
      "Bash(python3 */skills/pr-review/scripts/fetch_pr.py *)",
      "Bash(python3 */skills/pr-review/scripts/check_comments.py *)",
      "Bash(python3 */skills/pr-review/scripts/diff_anchors.py *)"
    ]
  }
}
```

## Setting up `save-context`

Installing the plugin asks for nothing. The first time you say "save context" in a project, the skill looks at its files, proposes where each kind of information should go, and writes `.save-context.yaml` to the project root after you confirm. Run `/artemio-skills:save-context setup` to change it later. Fields: [`config.md`](skills/save-context/references/config.md). Without the file, a save that Claude starts by itself goes to memory only.

## Tests

`evals/human-text` (14 cases), `evals/save-context` (4 cases) and `evals/no-comments` (1 case, the editing only) check the skills with `claude plugin eval`.
Names and companies in them are made up. `pr-review` has none: it needs a real pull request, so its scripts are
covered by unit tests instead. Run the evals from the repository root; each run calls the model on your own account:

```bash
claude plugin eval . --scaffold --allow-tools Write Edit --model sonnet --no-publish   # --case 'ru-*' for a part
```

The checker of `no-comments` has its own tests: `npm install --no-save typescript@5`, then
`node --test skills/no-comments/scripts/check_comments_only.test.cjs`.

The threshold is 1.0 for `save-context` (every case passes) and a mean of at least 0.9 for `human-text`, whose graders
and answers vary between runs. On 2026-12-30 (version 0.2.2, Sonnet, two runs per case, with the plugin only)
`save-context` scored 1.00 and `human-text` 0.93. The known weak case is `ru-generate-letter` at 0.75: the letter sometimes
gains an intention nobody stated, or comes out shorter than asked.

## Releasing

A release happens in the pull request that makes the change; nobody runs anything after the merge. The
scheme is shared by all repositories and described in
[release-kit](https://github.com/artemiusz-dev/release-kit); `release.json` holds this repository's settings.

1. A PR that changes what the plugin ships (`shipped` in `release.json`) bumps the version:

   ```bash
   npx --yes --allow-git=root github:artemiusz-dev/release-kit#v1.1.0 --prepare patch   # or minor / major / X.Y.Z
   ```

   Describe the change under the new heading in `CHANGELOG.md` and commit everything with the work.
2. The `version` check on the PR fails when shipped files changed without a new version. A PR that changes
   only docs, tests or CI keeps the version and gets no tag.
3. When the PR reaches `main` and the other checks are green, the `release` job tags it `vX.Y.Z` and
   publishes a GitHub release with the CHANGELOG section as its notes.

A direct commit to `main` follows the same rule: it carries its own version.
