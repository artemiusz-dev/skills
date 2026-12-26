# `.save-context.yaml` reference

Lives in the project root. Every field except `version` is optional; a missing field means the default. Report an unknown field and ignore it.

| Field | Default | Meaning |
|---|---|---|
| `version` | required | Format version. This skill supports `1` |
| `memory` | `auto` | `auto`: use the session's persistent memory. `off`: never write to memory |
| `digest.enabled` | `true` | Write session digests |
| `digest.keep` | `10` | How many digests stay in the memory index |
| `rules_file` | none | File with update and cascade rules. Overrides `routes` |
| `sources_of_truth` | `[]` | Files or folders that win over the conversation when they disagree |
| `backup.dir` | none | Folder for copies, named `<file>_YYYY-MM-DD_HHMMSS.<ext>` |
| `backup.before_editing` | `[]` | Files to copy there before a structural change |
| `routes` | `[]` | See below |
| `health` | `{}` | Per-file limits, for example `CLAUDE.md: { max_kb: 25 }` |
| `never_save` | `[]` | Extra things not to save, in plain words |

## Routes

| Key | Required | Meaning |
|---|---|---|
| `id` | yes | Unique slug. A built-in id (`feedback`, `rule`, `decision`, `resource`, `profile`, `digest`) replaces that built-in route |
| `what` | yes, unless the id is built-in | What belongs here, in one sentence. This is what items are matched against |
| `to` | yes | Destination |
| `also` | no | Other destinations to update in the same run, each optionally followed by `: ` and a condition or instruction |
| `create` | no | `true` allows creating the named section if the file exists without it. Default `false` |

**Destination syntax**
- `path/file.md` - the file; choose the fitting section
- `path/file.md > Heading` - the section whose heading contains this text, ignoring case and numbering. If several match, ask
- `docs/` - a folder; choose the file from the project's docs index or by its title
- `<placeholder>/notes.md` - fill the placeholder from the conversation. If it is not clear which folder is meant, ask
- `memory` - persistent memory

Paths are relative to the project root. Absolute paths, `~` and `..` are not allowed.

Quote any value that contains `: `, `#`, or starts with `<`.
