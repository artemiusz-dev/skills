---
name: pr-review
description: Reviews another developer's open GitHub pull request and posts line-anchored inline comments plus an overview via `gh api .../pulls/N/reviews`, validating every anchor against the real diff hunks first. Comments name the problem and its consequence without prescribing a fix. For someone else's PR, not your own uncommitted diff (`dod`, `code-reviewer`). Run as `/pr-review 60`, with a PR URL, `/pr-review 60 deep` for a multi-agent pass, or with no arguments for the current branch's PR. Posts only after explicit confirmation.
disable-model-invocation: true
---

# PR review

Reviewing someone else's PR well means the author can act on each finding without hunting for it,
which is what an inline comment buys over a summary. The bundled scripts handle the mechanical half
— fetching the diff, working out which lines GitHub will accept, refusing a review it would reject —
so the judgement left to you is which findings are real, which of them belong inline, and how to
phrase them.

Scripts live under `${CLAUDE_SKILL_DIR}/scripts/` (the skill's base directory, which Claude Code names
when it loads the skill) and are run from the repo root of the project being reviewed. They need `gh`
(authenticated) and Python 3. `fetch_pr.py` and `check_comments.py` are
read-only and safe to re-run; `post_review.py` is the only one that writes to GitHub.

## Argument parsing

`$ARGUMENTS` may contain, in any order:

- a bare number (`60`) or a PR URL — the PR to review
- `deep` — opt into the multi-agent pass in step 3 instead of a single inline read
- nothing — resolve the PR from the current branch with `gh pr view --json number`

If no PR can be resolved, say so and ask which PR to review; don't guess from the branch name. If
the PR turns out to be a draft, closed, or authored by the current user, `fetch_pr.py` says so in
its summary — surface that to the user before spending a review on it.

## Steps

1. **Fetch the diff.** `python3 ${CLAUDE_SKILL_DIR}/scripts/fetch_pr.py --pr <N>`. This writes
   `.claude/temp/pr-review/<N>/` containing `digest.md`, `anchors.json`, `context.json` and
   `files.json`. Read its console summary: it lists the files that carry no diff (renames, binaries,
   patches GitHub withheld) and therefore can never hold an inline comment, whether you have
   reviewed this PR before and which of those findings still anchor to the diff, and any PR the
   title or body names that this skill has already fetched.

2. **Read `digest.md`, and take every line number from it.** The gutter tokens are anchors:
   `R235` means `side: RIGHT, line: 235`, `L62` means `side: LEFT, line: 62`, and `R158/L132` marks
   a context line addressable either way. Open the real files with `Read` freely for the
   surrounding context you need to judge a change — but a line number you work out from a file is
   almost always wrong for this purpose, because it's correct for the file and yet falls between
   hunks, where GitHub cannot attach a comment. Copy the anchor; don't recompute it.

3. **Find the issues.** Default: read the diff yourself, file by file, forming findings as you go.
   With `deep`: dispatch parallel subagents in one message, each on a separate lens — correctness
   and edge cases, this project's conventions per its `CLAUDE.md` and docs (if it has them), test
   coverage of the new code, and trust boundaries (auth, API clients, anything crossing one). Then merge their
   findings and drop duplicates before drafting.
   Pass `model: "sonnet"` for the conventions and test-coverage lenses; keep correctness and trust
   boundaries on the session model.

   Leave out anything the project's linters, formatters or type checker would catch — CI runs those, and repeating them
   spends the author's attention on noise. Leave out problems the diff didn't introduce; an
   unrelated pre-existing bug isn't this PR's business. Leave out praise.

   Leave out what the author already knows: a release or deploy order, a merge prerequisite or a
   follow-up that the description or a reply already states, and the values a test or fixture sets.
   A comment has to tell the author something new.

   Check for overlap with other open PRs: `gh pr list --state open --limit 50 --json number,title,files`.
   For one that changes the same files, read enough of its diff to tell. If both add the same thing or
   make conflicting changes, say so with its number: whichever merges second will conflict.

   If the project keeps a known-issues or backlog file (its `CLAUDE.md` says where; failing that,
   `.claude/docs/known-issues.md`), read it and any area files it links as this PR changes them, before
   drafting and drop what it already carries: a candidate already listed there is recorded, not
   missed. The inverse is a finding in its own right: if the project's `CLAUDE.md` requires deferred
   findings to be recorded in the same change and the PR introduces a problem it does not record,
   say so. Skip this paragraph when the project has no such file.

4. **Triage before drafting.** An inline comment asks the author to change something before this
   merges: a defect in the diff, a convention the project's `CLAUDE.md` treats as blocking (a new
   source file with no colocated test, if it requires one).

   A finding that is real but not this PR's job — it needs a product call, it waits on a backend
   change, it is deferred by design, it is pre-existing code the diff merely touched — gets one
   line at the end of the overview instead, saying it looks like a known-issues entry (when the project has such a file). You
   name it; the author files it. An inline comment that isn't actionable before merge tends to go
   unanswered and to end up on lines a later push has changed.

5. **Draft the review** to `.claude/temp/pr-review/<N>/review.draft.json`:

   ```json
   {
     "event": "COMMENT",
     "mode": "default",
     "body": "overview markdown",
     "comments": [
       { "path": "src/x.ts", "line": 235, "side": "RIGHT", "body": "..." },
       {
         "path": "src/y.ts",
         "start_line": 240,
         "line": 244,
         "side": "RIGHT",
         "body": "..."
       }
     ],
     "dropped": [{ "summary": "...", "reason": "..." }]
   }
   ```

   Pick the event on the evidence: `COMMENT` for findings that the author should weigh,
   `REQUEST_CHANGES` only for something that would break behaviour or ship a real defect, `APPROVE`
   only when you've read the whole diff and found nothing worth raising. Findings about files with
   no diff to anchor to go in `body`, not `comments`.

   `mode` is `"default"` or `"deep"`, and `dropped` records the candidates you verified and left
   out — including the ones routed to the overview in step 4. Neither reaches GitHub; both are kept
   in `report.json`, so the next review can see what this one decided instead of re-deriving it.

   Write the overview to say what the PR does, what you checked, and where the findings sit —
   800 characters at most. Lead with the answer, and don't recap the diff the author
   just wrote (and follow the project's own write-up rules, if it has any).

6. **Validate, and fix what it rejects — once.**
   `python3 ${CLAUDE_SKILL_DIR}/scripts/check_comments.py --pr <N>`. It prints, for every
   surviving comment, the line it will actually attach to and whether that line is added, deleted or
   untouched context, plus the overview's length and the comment count against their budgets. Read
   that list. A finding about new code that has landed on unchanged context usually means a
   copied-wrong line number, and it's cheaper to notice here than after the author reads it.

   Each rejection carries a reason code, printed with its detail; `references/anchoring.md` covers
   the rule behind them. Three legitimate responses: correct the line number to a real anchor from
   `digest.md`; switch `side` when the finding is genuinely about a deleted line — checking the
   quoted text first, since the two sides number independently and an overlap can be coincidence;
   or move the finding into the overview body. Then re-run the check.

   Keep each comment on the line it is about; if its anchor is invalid, fix the number or move the
   finding to the overview rather than onto a nearby valid line. The `nearest anchors` hint exists
   to tell you where the hunks are, not to retarget the comment. A comment snapped onto
   code that is fine reads as a false positive and costs the author more time than dropping it
   would have. If exit code 2 comes back, more than half the anchors were wrong, which means
   something systematic — stale artifacts, wrong PR, paths from the wrong root. Re-fetch instead of
   posting the remainder.

7. **Confirm. Post only after the user explicitly confirms the drafted review.** Run
   `post_review.py --pr <N> --dry-run` and show the user its full output: the overview body, and
   every inline comment with its `file:line` and the target line it attaches to. Then ask for
   approval with `AskUserQuestion`. Posting lands publicly on a colleague's PR and can't be quietly
   undone, so approval to run the read-only scripts doesn't carry forward to this step, a clean
   `--dry-run` isn't consent, and `REQUEST_CHANGES` or `APPROVE` each need their own explicit
   confirmation separate from `COMMENT`, because one formally blocks a colleague's merge and the
   other signs off in the user's name on code they may not have read.

   If the user wants to see it on GitHub before it goes out, `--pending` creates a review only they
   can see, which they can then submit or delete. That's still a write, so it needs the same
   confirmation.

8. **Post.** `python3 ${CLAUDE_SKILL_DIR}/scripts/post_review.py --pr <N> --event <EVENT>`. It
   re-validates, refuses if the PR head moved since the fetch, and on rejection prints GitHub's
   response verbatim — the error names the offending comment's index. Report the review URL back.

## Writing the comments

Each comment names the defect and its consequence in one or two sentences, then stops. Plain prose:
no severity label, no emoji, no code block containing the fix. Seriousness and counts belong in the
overview, which is what lets the inline comment stay short.

Stopping before the fix is the point. The author knows the surrounding constraints better than a
reviewer reading a diff, a prescribed fix turns the thread into an argument about whether _that_
fix is right instead of whether the problem is real, and a confidently wrong prescription costs
more than saying nothing. Naming the mechanism is still description, not prescription — "the query
key doesn't include `page`" is fair; "add `page` to the query key" is not.

| Instead of                                              | Write                                                                                                                          |
| ------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------ |
| Wrap this in `useMemo` so it isn't rebuilt each render. | This object is rebuilt on every render, so the effect below re-runs on each keystroke rather than only when the query changes. |
| Possible error-handling issue here.                     | If `parseMediaResponse` throws, this `catch` swallows it and the caller sees an empty list instead of an error state.          |
| You should add a test for this.                         | `buildMediaQueryParams` is new and has no colocated test, which the project treats as blocking.                                  |

`references/comment-style.md` has more worked examples, including how to phrase a finding about a
deleted line and about a file that can't carry an inline comment.

## Non-goals

- Doesn't merge, close, or push to the PR, and doesn't file suggested-change patches — findings are
  described, not applied.
- Doesn't run the lint/build/test loop or review your own uncommitted diff; this reads a diff someone
  else already pushed, and CI covers its linting.
- Doesn't invoke the code-review plugin's PR command; running both on one PR duplicates the reading.
- Doesn't record findings in the project's known-issues file. That file tracks the repo's own deferred
  work; another developer's open PR is theirs to resolve, and filing their in-review findings as our
  debt would corrupt it. Step 4 names such a finding in the overview so the author can file
  it. If review turns up a pre-existing defect on the main branch that the PR merely touched, that
  one does belong there.
