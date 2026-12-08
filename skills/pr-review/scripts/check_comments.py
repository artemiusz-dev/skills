"""Validate drafted review comments against the PR's real diff, before anything is posted.

No network, no mutation of the draft — safe to re-run as often as you like. GitHub rejects a
whole review with a 422 if one comment misses, so this runs first and names exactly which
comment is wrong and why.

Usage:
  python3 scripts/check_comments.py --pr 60
  python3 scripts/check_comments.py \
      --anchors .claude/temp/pr-review/60/anchors.json \
      --comments .claude/temp/pr-review/60/review.draft.json

Reads review.draft.json: {"event": "COMMENT", "body": "...", "comments": [{path, line, side,
body}]}, plus two optional keys that never reach GitHub - "mode" ("default" or "deep") and
"dropped" ([{summary, reason}], the candidates left out). Writes review.valid.json (wire-shaped,
ready for --input) and report.json, which keeps both so a later review can see what this one
decided.

Exit: 0 all valid - 1 some rejected, valid subset written - 2 nothing postable - 3 usage/schema
"""

from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _gh import die, out_dir, read_json, write_json  # noqa: E402
from diff_anchors import (  # noqa: E402
    LEFT,
    LINE_WRONG_SIDE,
    RIGHT,
    build_anchor_map,
    normalize_path,
    text_at,
    to_wire,
    validate_all,
)

EVENTS = ("COMMENT", "REQUEST_CHANGES", "APPROVE")
MODES = ("default", "deep")

# The overview is the one part everyone reads, and it drifts: this skill's first six reviews ran
# 508-761 characters and its next two 1046 and 1010. Prose asking for "a few lines" did not hold it.
# The line sits above every review that read acceptably and below both outliers - a warning that
# fired on half the good ones would just be ignored.
BODY_MAX_CHARS = 800


def _in(ranges, n: int) -> bool:
    return any(lo <= n <= hi for lo, hi in ranges)


def describe_anchor(amap, c: dict) -> dict:
    """What a comment will actually attach to.

    A line number can be valid yet still point at the wrong code: the two sides number
    independently, so a deleted L62 and an unrelated R62 can both exist in one hunk. Validation
    can't read intent, so instead surface the target line and let the reviewer see it before the
    review is submitted. A finding sitting on unchanged context is the usual tell.
    """
    path = normalize_path(c["path"])
    side = c.get("side", RIGHT)
    line = c["line"]
    fa = amap[path]
    kind = "context"
    for h in fa.hunks:
        if side == RIGHT and _in(h.added_right, line):
            kind = "added"
        elif side == LEFT and _in(h.deleted_left, line):
            kind = "deleted"
    return {
        "path": path,
        "side": side,
        "line": line,
        "start_line": c.get("start_line"),
        "kind": kind,
        "text": text_at(fa, side, line),
        "body": c.get("body", ""),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pr", type=int, default=None, help="shorthand for the default paths")
    ap.add_argument("--anchors", default=None)
    ap.add_argument("--comments", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--max-comments", type=int, default=6,
                    help="soft cap; past this a review is usually carrying findings that aren't "
                         "for this merge, which belong in the overview instead")
    ap.add_argument("--reject-ratio", type=float, default=0.5,
                    help="fraction of rejects above which the draft is treated as systematically "
                         "wrong rather than unlucky")
    args = ap.parse_args()

    if not args.pr and not (args.anchors and args.comments):
        die("pass --pr, or both --anchors and --comments", 3)

    base = out_dir(args.pr) if args.pr else None
    anchors_path = args.anchors or os.path.join(base, "anchors.json")
    draft_path = args.comments or os.path.join(base, "review.draft.json")
    dest = args.out or (base or os.path.dirname(os.path.abspath(draft_path)))
    # The map is rebuilt from the raw patches rather than from anchors.json's ranges, so this
    # shares one code path with fetch_pr.py and post_review.py and keeps the line text needed to
    # show what each comment lands on. anchors.json supplies only the head_sha stamp.
    files_path = os.path.join(os.path.dirname(os.path.abspath(anchors_path)), "files.json")

    for p in (anchors_path, draft_path):
        if not os.path.exists(p):
            die(f"missing {p}" + ("  (run fetch_pr.py first)" if "anchors" in p else ""), 3)
    if not os.path.exists(files_path):
        die(f"missing {files_path} - re-run fetch_pr.py", 3)

    try:
        head_sha = read_json(anchors_path).get("head_sha", "")
        amap = build_anchor_map(read_json(files_path))
        draft = read_json(draft_path)
    except (ValueError, KeyError) as e:
        die(f"could not read input: {e}", 3)
        return 3

    if not isinstance(draft, dict) or not isinstance(draft.get("comments", []), list):
        die("draft must be an object with a 'comments' array", 3)
    event = draft.get("event", "COMMENT")
    if event not in EVENTS:
        die(f"event must be one of {', '.join(EVENTS)}", 3)
    mode = draft.get("mode", "default")
    if mode not in MODES:
        die(f"mode must be one of {', '.join(MODES)}", 3)
    dropped = draft.get("dropped", [])
    if not isinstance(dropped, list):
        die("'dropped' must be an array of {summary, reason} objects", 3)
    body = str(draft.get("body", "")).strip()
    comments = draft.get("comments", [])

    valid, rejected = validate_all(amap, comments)

    print(f"{len(comments)} comment(s): {len(valid)} valid, {len(rejected)} rejected")
    for r in rejected:
        loc = f"{r.path}:{r.line} {r.side}" if r.line else r.path
        print(f"  [{r.index}] {loc} - {r.code}")
        print(f"      {r.detail}")
        if r.code == LINE_WRONG_SIDE:
            print("      (verify the quoted text is the code you meant before switching sides - "
                  "the two sides number independently)")

    anchored = [describe_anchor(amap, c) for c in valid]
    if anchored:
        print("\nWhat each surviving comment attaches to:")
        for a in anchored:
            print(f"  {a['path']}:{a['line']} {a['side']} [{a['kind']}] {(a['text'] or '')[:70]}")
        on_context = [a for a in anchored if a["kind"] == "context"]
        if on_context:
            print(f"\n{len(on_context)} comment(s) sit on unchanged context rather than a line this "
                  f"PR touched. That is legitimate when the finding is about how new code meets "
                  f"existing code, but it is also what a mis-copied line number looks like - "
                  f"confirm each against digest.md before posting.")

    print(f"\nOverview body: {len(body)} chars.")
    if len(body) > BODY_MAX_CHARS:
        print(f"NOTE: that is over the {BODY_MAX_CHARS}-character budget. Say what the PR does, "
              f"what you checked and where the findings sit - the inline comments carry the "
              f"detail, and nothing here should recap the diff the author just wrote.")

    if len(valid) > args.max_comments:
        print(f"\nNOTE: {len(valid)} comments exceeds the {args.max_comments} soft cap. Consider "
              f"folding the smaller findings into the overview instead - an inline comment asks "
              f"for a change before this merges, and a real finding that isn't that belongs there, "
              f"named as one worth a known-issues entry.")

    write_json(os.path.join(dest, "report.json"), {
        "head_sha": head_sha,
        "event": event,
        "total": len(comments),
        "valid": len(valid),
        "anchors": anchored,
        "rejected": [r.as_dict() for r in rejected],
        # Judgement rather than anchors: which path produced the review, and which candidates were
        # verified and then left out. Without these an audit can only see what was posted.
        "mode": mode,
        "dropped": dropped,
    })

    wire = {"event": event, "body": body, "comments": [to_wire(c) for c in valid]}
    write_json(os.path.join(dest, "review.valid.json"), wire)

    ratio = (len(rejected) / len(comments)) if comments else 0.0
    if comments and (not valid or ratio > args.reject_ratio):
        print(f"\nSTOP: {ratio:.0%} of comments were rejected. That pattern means the draft is "
              f"systematically wrong - stale anchors.json, the wrong PR, or paths relative to the "
              f"wrong root - not a run of bad luck. Re-run fetch_pr.py and rebuild the draft "
              f"rather than posting the surviving subset, which would read as a misleading review.")
        return 2
    if not comments and not body:
        print("\nSTOP: nothing to post - no comments and no overview body.")
        return 2

    if rejected:
        print(f"\nWrote {dest}/review.valid.json with the {len(valid)} valid comment(s). Fix the "
              f"rejected ones or move them into the overview body, then re-run this check.")
        return 1

    print(f"\nAll anchors check out. Wrote {dest}/review.valid.json.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
