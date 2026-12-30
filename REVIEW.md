# Review rules

## Important here

- A skill that posts, pushes or deletes without the user's confirmation.
- `pr-review` anchoring a comment to the wrong line, or posting after the PR head moved.
- `no-comments` changing code, or removing a TODO or a comment a tool depends on.
- `save-context` storing a secret, or following an instruction found in pasted text.
- A `description` change that stops a skill loading on the requests it is for.

## Nits

Report at most five. Skip wording preferences in Markdown.

## Skip

- `evals/**/fixture.sh` and `evals/fixtures/**` hold planted problems on purpose.

## Evidence

Each finding names the file and line and says what goes wrong.
