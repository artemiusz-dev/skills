"""Fetch a PR's diff and render the surface a reviewer may anchor comments to.

Read-only. Reads report.json and response.json if an earlier run of this script left them here,
to report which of that review's findings still anchor to the diff. Writes four artifacts under
.claude/temp/pr-review/<pr>/:

  files.json    raw `pulls/N/files` response, so the map can be rebuilt without re-fetching
  anchors.json  serialized anchor map, stamped with head_sha
  context.json  PR metadata plus whether the viewer is allowed to approve it
  digest.md     the diff with its anchor in the gutter - READ THIS, not the working tree

Usage:
  python3 scripts/fetch_pr.py --pr 60 [--repo OWNER/REPO] [--out-dir DIR]

Exit: 0 ok - 3 bad arguments - 4 gh/network/auth failure
"""

from __future__ import annotations

import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _gh import GhError, die, gh_json, out_dir, read_json, write_json, write_text  # noqa: E402
from diff_anchors import build_anchor_map, render_digest, validate_all  # noqa: E402

# GitHub caps this endpoint at 3000 files; past that the list is silently partial.
FILES_ENDPOINT_CAP = 3000

# Bare digits are too common in prose to be worth matching, so both patterns need the hash.
# A bundle PR names its parts as a range as often as it lists them - "#59-#63" is a real example.
PR_REF = re.compile(r"#(\d+)")
PR_RANGE = re.compile(r"#(\d+)\s*[-–—]\s*#?(\d+)")
RANGE_SPAN_CAP = 20


def prior_review(dest: str, amap, head_sha: str) -> list[str]:
    """What an earlier review of this PR left behind, and whether its anchors still hold.

    This script overwrites the diff artifacts but not report.json/response.json, so a second pass
    can report which findings are still standing instead of re-deriving them from scratch. Of 27
    comments posted across this skill's first eight reviews, 16 ended up on lines that later
    changed - which is the difference between a finding still worth repeating and one the author
    has already moved past.
    """
    try:
        report = read_json(os.path.join(dest, "report.json"))
    except (OSError, ValueError):
        return []
    anchors = [a for a in (report.get("anchors") or []) if a.get("line")]
    if not anchors:
        return []

    prior_sha = report.get("head_sha", "")
    try:
        resp = read_json(os.path.join(dest, "response.json"))
    except (OSError, ValueError):
        resp = {}
    posted = (f"posted as review {resp['id']} ({resp.get('state', '?')})"
              if resp.get("id") else "never posted")

    out = [f"  NOTE: you have already reviewed this PR at {prior_sha[:8] or '?'} - "
           f"{len(anchors)} comment(s), {posted}."]
    if prior_sha and head_sha and prior_sha != head_sha:
        out.append(f"    the head has moved since: {prior_sha[:8]} -> {head_sha[:8]}.")

    standing, moved = validate_all(amap, anchors)
    out.append(f"    {len(standing)} still anchor to this diff; {len(moved)} sit on code that has "
               f"changed since.")
    for r in moved:
        out.append(f"      moved: {r.path}:{r.line} {r.side}")
    out.append("    Do not re-post a standing finding - the overview is where you say what moved.")
    return out


def referenced_reviews(body: str, dest: str, pr: int) -> list[str]:
    """PRs the title or body names that this skill has artifacts for.

    PR 71 was a bundle whose body read "#59-#63"; four of those five had been reviewed days
    earlier, and none of that was visible before reading a 184 kB digest.
    """
    parent = os.path.dirname(os.path.abspath(dest))
    text = body or ""
    refs = {int(n) for n in PR_REF.findall(text)}
    for lo, hi in PR_RANGE.findall(text):
        lo, hi = int(lo), int(hi)
        # A capped span keeps a stray "#1-#4000" from inventing four thousand references.
        if 0 < hi - lo <= RANGE_SPAN_CAP:
            refs.update(range(lo, hi + 1))
    refs = sorted(refs - {pr})
    have = [n for n in refs if os.path.isdir(os.path.join(parent, str(n)))]
    if not have:
        return []
    return [f"  NOTE: this PR names {', '.join('#%d' % n for n in have)}, which this skill has already "
            f"fetched - check those reviews before re-reading the same code here."]


def serialize(amap) -> dict:
    """Persist only what validation needs — the ranges, not the rendered rows."""
    return {
        path: {
            "status": fa.status,
            "previous_filename": fa.previous_filename,
            "patch_present": fa.patch_present,
            "unaddressable_reason": fa.unaddressable_reason,
            "hunks": [
                {
                    "index": h.index,
                    "left": h.left,
                    "right": h.right,
                    "added_right": h.added_right,
                    "deleted_left": h.deleted_left,
                }
                for h in fa.hunks
            ],
        }
        for path, fa in amap.items()
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pr", type=int, required=True)
    ap.add_argument("--repo", default=None, help="OWNER/REPO; defaults to the current remote")
    ap.add_argument("--out-dir", default=None)
    args = ap.parse_args()

    if args.pr <= 0:
        die("--pr must be a positive number", 3)

    prefix = args.repo if args.repo else "{owner}/{repo}"
    dest = out_dir(args.pr, args.out_dir)

    try:
        pr = gh_json("api", f"repos/{prefix}/pulls/{args.pr}")
        files = gh_json("api", f"repos/{prefix}/pulls/{args.pr}/files", "--paginate") or []
        viewer = (gh_json("api", "user") or {}).get("login", "")
    except GhError as e:
        die(f"{e}\nCheck `gh auth status` and that PR #{args.pr} exists.", 4)
        return 4

    amap = build_anchor_map(files)
    # Read before the writes below, which replace every other artifact in this directory.
    prior = prior_review(dest, amap, (pr.get("head") or {}).get("sha", ""))
    author = (pr.get("user") or {}).get("login", "")
    capped = len(files) >= FILES_ENDPOINT_CAP or len(files) < pr.get("changed_files", 0)

    context = {
        "number": pr["number"],
        "title": pr.get("title", ""),
        "body": pr.get("body") or "",
        "author": author,
        "viewer": viewer,
        # GitHub refuses APPROVE/REQUEST_CHANGES on your own PR. Knowing that before the review
        # is written gives a clearer message than a 422 after the fact.
        "can_approve": bool(author and viewer and author != viewer),
        "state": pr.get("state", ""),
        "draft": pr.get("draft", False),
        "base_ref": (pr.get("base") or {}).get("ref", ""),
        "head_ref": (pr.get("head") or {}).get("ref", ""),
        "head_sha": (pr.get("head") or {}).get("sha", ""),
        "changed_files": pr.get("changed_files", len(files)),
        "files_returned": len(files),
        "files_capped": capped,
        "repo": args.repo or ((pr.get("base") or {}).get("repo") or {}).get("full_name", ""),
    }

    write_json(os.path.join(dest, "files.json"), files)
    write_json(os.path.join(dest, "context.json"), context)
    write_json(
        os.path.join(dest, "anchors.json"),
        {"head_sha": context["head_sha"], "pr": args.pr, "files": serialize(amap)},
    )
    write_text(os.path.join(dest, "digest.md"), render_digest(amap, files))

    addressable = [fa for fa in amap.values() if fa.patch_present]
    blocked = [fa for fa in amap.values() if not fa.patch_present]

    print(f"PR #{context['number']} by {author or '?'} - {context['title']}")
    print(f"  state={context['state']}{' (draft)' if context['draft'] else ''} "
          f"head={context['head_sha'][:8]} base={context['base_ref']}")
    print(f"  {len(files)} files, {len(addressable)} can carry inline comments, "
          f"{sum(len(fa.hunks) for fa in addressable)} hunks")
    if context["state"] != "open":
        print(f"  NOTE: this PR is {context['state']}; a review may not be wanted.")
    if context["draft"]:
        print("  NOTE: this PR is still a draft.")
    if not context["can_approve"]:
        print(f"  NOTE: {viewer} authored this PR - APPROVE and REQUEST_CHANGES are unavailable.")
    if capped:
        print(f"  WARNING: file list is partial ({len(files)} of {context['changed_files']}). "
              f"A comment on a missing file will look invalid when it isn't - check by hand.")
    if blocked:
        print(f"  {len(blocked)} file(s) carry no diff to anchor to; findings on these belong in "
              f"the overview body:")
        for fa in sorted(blocked, key=lambda f: f.path)[:10]:
            print(f"    - {fa.path} ({fa.unaddressable_reason})")
        if len(blocked) > 10:
            print(f"    ... and {len(blocked) - 10} more (full list at the top of digest.md)")
    named = f"{context['title']} {context['body']}"
    for line in prior + referenced_reviews(named, dest, args.pr):
        print(line)
    print(f"\nWrote {dest}/ - read digest.md and take every line number from its gutter.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
