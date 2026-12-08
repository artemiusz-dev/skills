# Which lines a review comment can anchor to

Read this when `check_comments.py` rejects a comment and its printed reason isn't self-explanatory,
or when changing `diff_anchors.py`.

## The rule

GitHub's `POST /repos/{owner}/{repo}/pulls/{n}/reviews` takes comments as `{path, line, side}` (or
`{path, start_line, line, side}` for a range). It rejects the **entire review with a 422** if one
comment points at a line outside the diff, so a single bad anchor loses every finding in the batch.

The addressable lines come from the unified-diff hunk headers in each entry of `pulls/{n}/files`:

```text
@@ -<old_start>[,<old_count>] +<new_start>[,<new_count>] @@[ section heading]
```

An omitted count means 1. The trailing section heading is arbitrary source text and often contains
`@@` itself, so match the header with a regex anchored at start-of-line — never split the line on
`@@`. Walk each hunk with two counters seeded from its own header, `L = old_start` and `R = new_start`.
Every hunk re-seeds them; they are never carried across the gap between hunks.

| Line starts with             | Addressable as LEFT | Addressable as RIGHT | L   | R   |
| ---------------------------- | ------------------- | -------------------- | --- | --- |
| `' '` context                | `L`                 | `R`                  | +1  | +1  |
| `'-'` deletion               | `L`                 | no                   | +1  | —   |
| `'+'` addition               | no                  | `R`                  | —   | +1  |
| the no-newline-at-EOF marker | no                  | no                   | —   | —   |

So `valid_right` is every added line plus every context line, and `valid_left` is every deleted line
plus every context line. `side: "RIGHT"` numbers are real line numbers in the head version of the
file; `LEFT` numbers refer to the base version.

A range comment additionally needs `start_line` valid on `start_side` (which defaults to `side`),
`start_line` strictly less than `line`, and both endpoints inside the same hunk. Equal endpoints
belong in a single-line comment.

`path` is always the entry's `filename` — the post-rename path — even for a `LEFT` comment. Never
`previous_filename`.

## Rejections

`check_comments.py` prints each one as `[index] path:line SIDE - CODE` with the detail beneath it,
and the codes say what they mean (`LINE_NOT_IN_DIFF`, `PATH_CASE_MISMATCH`, `RANGE_SPANS_HUNKS`,
`DUPLICATE_ANCHOR`, and so on); `diff_anchors.py` defines the full set. Two things the codes don't
tell you:

**`LINE_WRONG_SIDE` is a hint, not an instruction.** The two sides number independently, so the same
integer existing on both sides is often pure coincidence pointing at unrelated code. The rejection
quotes the text at the other anchor for exactly this reason: switch sides only if that text is the
code you meant — `R27` can sit past the last right-side hunk while `L27` is inside a left-side hunk
describing something else entirely.

**The matching trap validation cannot catch.** If a hunk's right-side range happens to cover the same
number as a deleted left-side line, commenting `RIGHT` on it is _accepted_ — it just lands on
different code. That's why `check_comments.py` prints the target line for every surviving comment,
and why the confirm step shows them to the user.

## Edge cases

`fetch_pr.py` announces the ones that block anchoring outright — a rename with no content change
(`RENAME_ONLY`), a binary, a patch GitHub withheld (`PATCH_ABSENT`, signalled only
by the missing key, never inferred from size), and a file list capped at 3000 entries, where a
`PATH_NOT_IN_PR` may be a false rejection. Findings on those go in the overview body.

The rest: a rename with edits anchors normally on the new path; a new file is RIGHT-only and a
deleted one LEFT-only; the gaps between hunks in a multi-hunk file are the main source of 422s, and
`digest.md` shows each hunk's span so you never work them out. Large diffs cost nothing extra —
anchors are ranges, and `digest.md`'s per-hunk truncation doesn't shrink the addressable set. One
parser trap: a patch's trailing newline yields a final empty line that must be dropped before the
walk, or it invents a phantom anchor past the last hunk of every file.

## Why the digest exists

The dominant cause of a rejected review is reading a line number off the checked-out file. That
number is correct for the file and still unusable, because roughly speaking only the hunks are
addressable and most of a file isn't in one. Validation catches it, but only after the finding has
already been written against the wrong line.

`digest.md` removes the failure mode instead of detecting it: it renders the diff with the anchor in
the gutter, so the reviewer copies a token valid by construction. Reading source files for context is
still necessary — deriving anchors from them is not. A validator run that rejects nothing is the
digest working, not a sign the check is redundant.

`python diff_anchors.py <files.json>` self-tests against saved fixtures: every added line
addressable on RIGHT, every deleted line on LEFT, each hunk's walked counts matching its header, and
a line past the final hunk refused.
