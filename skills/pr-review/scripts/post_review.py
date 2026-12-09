"""Submit the review to GitHub. The only script here that writes anything.

Deliberately left off any permission allowlist so it always prompts: posting to another
person's PR is public and awkward to undo.

Usage:
  python3 scripts/post_review.py --pr 60 --dry-run
  python3 scripts/post_review.py --pr 60 --pending
  python3 scripts/post_review.py --pr 60 --event COMMENT

Exit: 0 posted (or dry run ok) - 1 validation gate failed - 2 stale head / refused - 4 API error
"""

from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _gh import GhError, die, gh, out_dir, read_json, write_json  # noqa: E402
from diff_anchors import build_anchor_map, validate_all  # noqa: E402

EVENTS = ("COMMENT", "REQUEST_CHANGES", "APPROVE")


def render(review: dict, context: dict, report: dict | None) -> str:
    """Human-readable rendering of exactly what will be sent."""
    lines = [
        f"Review for PR #{context['number']} ({context.get('repo') or 'this repo'}) "
        f"by {context.get('author', '?')}",
        f"Event: {review.get('event') or 'PENDING (nothing submitted until you submit it)'}",
        "",
        "--- overview body ---",
        review.get("body", "").rstrip() or "(empty)",
        "",
        f"--- {len(review.get('comments', []))} inline comment(s) ---",
    ]
    by_anchor = {}
    for a in (report or {}).get("anchors", []):
        by_anchor[(a["path"], a["side"], a["line"])] = a
    for c in review.get("comments", []):
        key = (c["path"], c.get("side", "RIGHT"), c["line"])
        a = by_anchor.get(key, {})
        loc = f"{c['path']}:{c['line']} {c.get('side', 'RIGHT')}"
        if c.get("start_line"):
            loc = f"{c['path']}:{c['start_line']}-{c['line']} {c.get('side', 'RIGHT')}"
        lines.append(f"\n{loc}  [{a.get('kind', '?')}]")
        if a.get("text"):
            lines.append(f"  target line: {a['text'][:100]}")
        lines.append(f"  {c['body'].strip()}")
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pr", type=int, required=True)
    ap.add_argument("--repo", default=None)
    ap.add_argument("--dir", default=None, help="artifact dir; defaults to the standard temp path")
    ap.add_argument("--review", default=None, help="defaults to <dir>/review.valid.json")
    ap.add_argument("--event", default=None, choices=EVENTS,
                    help="overrides the event recorded in the reviewed draft")
    ap.add_argument("--dry-run", action="store_true",
                    help="write payload.json and print it; contact nothing")
    ap.add_argument("--pending", action="store_true",
                    help="create a pending review only you can see, instead of submitting one")
    args = ap.parse_args()

    base = args.dir or out_dir(args.pr)
    review_path = args.review or os.path.join(base, "review.valid.json")
    for p in (review_path, os.path.join(base, "context.json"),
              os.path.join(base, "files.json"), os.path.join(base, "anchors.json")):
        if not os.path.exists(p):
            die(f"missing {p} - run fetch_pr.py then check_comments.py first", 1)

    review = read_json(review_path)
    context = read_json(os.path.join(base, "context.json"))
    files = read_json(os.path.join(base, "files.json"))
    stamped_sha = read_json(os.path.join(base, "anchors.json")).get("head_sha", "")
    report = None
    report_path = os.path.join(base, "report.json")
    if os.path.exists(report_path):
        report = read_json(report_path)

    event = args.event or review.get("event", "COMMENT")
    comments = review.get("comments", [])
    body = (review.get("body") or "").strip()

    # 1. Re-validate through the same library the checker used, so this gate cannot drift and
    #    start letting a 422 through.
    amap = build_anchor_map(files)
    valid, rejected = validate_all(amap, comments)
    if rejected:
        print(f"{len(rejected)} comment(s) in {review_path} do not validate:", file=sys.stderr)
        for r in rejected:
            print(f"  [{r.index}] {r.path}:{r.line} {r.side} - {r.code}: {r.detail}",
                  file=sys.stderr)
        die("refusing to post - GitHub would reject the entire review. Re-run check_comments.py.", 1)
    if not comments and not body:
        die("nothing to post - no comments and no overview body", 1)

    prefix = args.repo or context.get("repo") or "{owner}/{repo}"

    # 2. A push since the fetch invalidates every line number, so re-check the head.
    if not args.dry_run:
        try:
            # --jq emits a bare scalar, not JSON, so read it as text rather than parsing it.
            live = gh("api", f"repos/{prefix}/pulls/{args.pr}", "--jq", ".head.sha").strip()
        except GhError as e:
            die(f"could not confirm the head commit: {e}", 4)
            return 4
        if stamped_sha and live and live != stamped_sha:
            die(f"the PR head moved ({stamped_sha[:8]} -> {live[:8]}) since the diff was fetched, "
                f"so these line numbers may point at different code now. Re-run fetch_pr.py and "
                f"re-check the draft.", 2)

    # 3. GitHub 422s on approving your own PR; a local refusal explains itself better.
    if event in ("APPROVE", "REQUEST_CHANGES") and not context.get("can_approve", True):
        die(f"{context.get('viewer')} authored this PR, so {event} is not available. Use COMMENT.", 2)

    payload = {"commit_id": stamped_sha, "body": body, "comments": comments}
    if not args.pending:
        payload["event"] = event
    payload_path = os.path.join(base, "payload.json")
    write_json(payload_path, payload)

    print(render({**review, "event": None if args.pending else event}, context, report))

    if args.dry_run:
        print(f"DRY RUN - nothing was sent. Payload written to {payload_path}")
        return 0

    try:
        raw = gh("api", "--method", "POST", f"repos/{prefix}/pulls/{args.pr}/reviews",
                 "--input", payload_path)
    except GhError as e:
        # GitHub names the offending comment's index in errors[], so print the body verbatim
        # rather than paraphrasing it away.
        print("GitHub rejected the review. Full response:", file=sys.stderr)
        print(e.stdout or e.stderr, file=sys.stderr)
        die("nothing was posted.", 4)
        return 4

    resp = json.loads(raw) if raw.strip() else {}
    write_json(os.path.join(base, "response.json"), resp)
    state = resp.get("state", "?")
    print(f"Posted review {resp.get('id')} ({state}) with {len(comments)} inline comment(s).")
    if resp.get("html_url"):
        print(f"  {resp['html_url']}")
    if args.pending:
        print(f"\nThis review is PENDING - only you can see it. Submit it on github.com, or "
              f"delete it with:\n"
              f"  gh api --method DELETE \"repos/{prefix}/pulls/{args.pr}/reviews/{resp.get('id')}\"")
    return 0


if __name__ == "__main__":
    sys.exit(main())
