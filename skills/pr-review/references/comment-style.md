# Writing the comments

Read this while drafting `review.draft.json`.

## What earns an inline comment

`SKILL.md` steps 3 and 4 set which findings go inline, which go to one line at the end of the
overview, and which are dropped because `known-issues` already records them. A finding routed to the
overview reads like this:

```markdown
### Probably findings-queue entries rather than this PR

- `OrderDetailPanel` doesn't read `isLocked`, so a locked order still offers a cancel button the
  server will refuse.
```

## The shape

One or two sentences. Name what is wrong and what follows from it, then stop. Plain prose — no
severity prefix, no emoji, no code block containing a corrected version. The overview body carries
the counts and the overall verdict, which is what frees each inline comment to be short.

A useful test: could the author disagree with you specifically? "This looks fragile" can't be argued
with, so it can't be acted on either. "`orderId` is read before the guard above returns, so a missing
order throws instead of rendering the empty state" can be checked, agreed with, or refuted.

## Why no fix

Three reasons, worth understanding rather than just following:

The author has context you don't. They know why the surrounding code is shaped the way it is, what
they tried first, and what the ticket actually asked for. A fix proposed from a diff frequently
collides with one of those.

A prescription changes the subject. Given "wrap it in `useMemo`", the reply is about whether
`useMemo` is the right tool. Given "this re-runs on every keystroke", the reply is about whether that
is true. The second conversation is the one worth having, and it's the one that gets the bug fixed.

Being confidently wrong is expensive. A described problem that turns out to be a non-issue costs the
author one reading. A prescribed fix that's wrong can cost them an afternoon, or land in the codebase
because a reviewer said so.

Describing the mechanism is not prescribing. "The query key doesn't include `page`, so page 2 serves
page 1's cached rows" is description — it names the cause without dictating the edit.

## Worked examples

Too prescriptive:

> Extract this into a `useMemo` with `[query]` as the dependency.

Better:

> `filters` is a new object each render, so the effect below re-runs on every keystroke rather than
> only when the query changes.

Too vague:

> Might want to double-check the error handling here.

Better:

> If `parseMediaResponse` throws, this `catch` returns `[]`, so a malformed response renders as an
> empty library rather than an error state.

Restating the code:

> This sets `isLoading` to false.

Better — drop it. A comment that describes what the line does adds nothing the author can act on.

Style the linter already owns:

> Prefer `const` here.

Better — drop it. ESLint runs in CI with `--max-warnings 0`; flagging it by hand spends the author's
attention twice.

Praise:

> Nice cleanup!

Better — drop it, or put one clause in the overview. Inline praise makes the author scroll past a
comment marker that had nothing for them.

Scope creep:

> While you're here, `VideoTable` could use the same treatment.

Better — leave it out, or note it in the overview as an aside clearly marked as out of scope. A
review comment on a line the PR didn't change reads as a request.

## Project-specific findings worth raising

These come from the project's own conventions (its `CLAUDE.md` and docs, if it has them), and are the ones a reviewer catches that CI won't:

> `buildMediaQueryParams` is new and has no colocated `buildMediaQueryParams.test.ts`, which
> the project treats as blocking for a new file under `utils/`.

> This is a hand-rolled modal; the project uses its shared `Modal` component elsewhere, so this one
> won't pick up the theme or the focus trap.

> The mock rows here have no `// TODO: <verb> once <condition>` marker, so nothing flags them for
> removal when the endpoint lands.

> This query key is `['media']` while the rest of the domain builds keys through the `mediaKeys`
> factory, so the two won't invalidate together.

## Deleted lines and unanchorable files

A finding about removed code goes on `side: "LEFT"` at the old line number. Say what the removal
costs, since the author is looking at code that no longer exists:

> Dropping this guard means `activeOrderId` can reach `useOrderPolling` as `undefined`, which the hook
> reads as "poll everything".

When a file can't carry an inline comment at all — a pure rename, a binary, a patch GitHub withheld
— the finding goes in the overview body with the path written out, under a short trailing section:

```markdown
### Notes that couldn't be anchored inline

- `src/pages/OrderList/OrderPage/OrderPage.module.scss` — renamed with no content change, but the
  `.listPage` class name inside it still refers to the old component.
```

If that section grows past a handful of items, it's a sign the anchors were mostly wrong rather than
the findings mostly unanchorable — re-check against `digest.md`.

## The overview body

Say what the PR does, what you looked at, and where the findings sit, in 800 characters at most —
`check_comments.py` prints the length and warns past it, because a looser "a few lines" target
drifts past 1,000. No `##` headings; the one exception is the short trailing section for deferred findings above. It's the
first thing the author reads and the only part someone skimming will read.

```markdown
Reviewed the order-totals modelling across the schema, hook and detail panel.

Two things worth a look before merge: the totals query key doesn't include the currency, and
`discount` is optional in the schema but read unconditionally in the panel. Three smaller notes
inline.

Didn't run the app — the hook tests cover the derived fields, but the panel's empty state looks
unexercised.
```

Being straight about what you didn't check is worth more than implying full coverage. Note that
the same rule as everywhere else applies: lead with the answer, and don't recap the diff the author
just wrote.
