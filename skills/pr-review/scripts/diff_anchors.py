"""Map a GitHub PR diff to the set of lines a review comment may anchor to.

GitHub rejects an entire review with a 422 if any single comment points at a line that is not
part of the diff, so every comment is validated against this map before anything is posted.

Pure library: no network, no writes. `fetch_pr.py`, `check_comments.py` and `post_review.py`
all import from here so the checker's rules and the poster's gate cannot drift apart.

Run directly for a self-test over saved fixtures: python diff_anchors.py <files.json> [...]
"""

from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass, field

# `@@ -old_start,old_count +new_start,new_count @@ optional section heading`. The heading is
# arbitrary source text and frequently contains "@@" itself, so match the header rather than
# splitting the line on the marker.
HUNK_HEADER = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(.*)$")

LEFT = "LEFT"
RIGHT = "RIGHT"
SIDES = (LEFT, RIGHT)

# Why a file or comment can't be anchored. Stable strings — SKILL.md branches on them.
BINARY = "BINARY"
RENAME_ONLY = "RENAME_ONLY"
MODE_ONLY = "MODE_ONLY"
PATCH_ABSENT = "PATCH_ABSENT"

PATH_NOT_IN_PR = "PATH_NOT_IN_PR"
PATH_CASE_MISMATCH = "PATH_CASE_MISMATCH"
PATH_NO_PATCH = "PATH_NO_PATCH"
LINE_NOT_IN_DIFF = "LINE_NOT_IN_DIFF"
LINE_WRONG_SIDE = "LINE_WRONG_SIDE"
RANGE_ORDER = "RANGE_ORDER"
RANGE_SPANS_HUNKS = "RANGE_SPANS_HUNKS"
SIDE_INVALID = "SIDE_INVALID"
MISSING_FIELD = "MISSING_FIELD"
BODY_EMPTY = "BODY_EMPTY"
DUPLICATE_ANCHOR = "DUPLICATE_ANCHOR"

# Fields the reviews API accepts on a comment. Anything else (severity, title, notes the agent
# kept for itself) is dropped by `to_wire` — an unrecognised key is another way to earn a 422.
WIRE_FIELDS = ("path", "body", "line", "side", "start_line", "start_side")

BINARY_SUFFIXES = (
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif", ".ico", ".bmp",
    ".woff", ".woff2", ".ttf", ".otf", ".eot",
    ".pdf", ".zip", ".gz", ".tar", ".mp4", ".webm", ".mp3", ".wav",
)


def normalize_path(p: str) -> str:
    """Repo-relative, forward slashes. Guards against Windows-shaped paths from the agent."""
    p = (p or "").replace("\\", "/").strip()
    while p.startswith("./"):
        p = p[2:]
    return p.lstrip("/")


def _add(ranges: list[list[int]], n: int) -> None:
    """Append line `n`, extending the last range when contiguous.

    Lines arrive in ascending order per side, so coalescing here keeps a 3000-line diff to a
    handful of ranges instead of a set with thousands of members.
    """
    if ranges and ranges[-1][1] == n - 1:
        ranges[-1][1] = n
    else:
        ranges.append([n, n])


def _in(ranges: list[list[int]], n: int) -> bool:
    return any(lo <= n <= hi for lo, hi in ranges)


@dataclass
class Hunk:
    index: int
    old_start: int
    old_count: int
    new_start: int
    new_count: int
    heading: str = ""
    left: list[list[int]] = field(default_factory=list)
    right: list[list[int]] = field(default_factory=list)
    added_right: list[list[int]] = field(default_factory=list)
    deleted_left: list[list[int]] = field(default_factory=list)
    # Body lines as (side, left_no, right_no, text); -1 where the line has no number on that
    # side. Kept so `render_digest` and `text_at` don't re-walk the patch.
    rows: list[tuple[str, int, int, str]] = field(default_factory=list)

    def covers(self, side: str, line: int) -> bool:
        return _in(self.left if side == LEFT else self.right, line)

    def span(self, side: str) -> str:
        ranges = self.left if side == LEFT else self.right
        if not ranges:
            return "none"
        return f"{ranges[0][0]}-{ranges[-1][1]}"


@dataclass
class FileAnchors:
    path: str
    status: str = "modified"
    previous_filename: str | None = None
    patch_present: bool = False
    unaddressable_reason: str | None = None
    hunks: list[Hunk] = field(default_factory=list)

    def anchors(self, side: str) -> list[list[int]]:
        out: list[list[int]] = []
        for h in self.hunks:
            out.extend(h.left if side == LEFT else h.right)
        return out


@dataclass
class Rejection:
    index: int
    path: str
    line: int | None
    side: str
    code: str
    detail: str

    def as_dict(self) -> dict:
        return {
            "index": self.index, "path": self.path, "line": self.line,
            "side": self.side, "code": self.code, "detail": self.detail,
        }


def parse_hunk_header(line: str):
    m = HUNK_HEADER.match(line)
    if not m:
        return None
    old_start, old_count, new_start, new_count, heading = m.groups()
    # An omitted count means 1: "@@ -5 +5,3 @@" is a one-line region on the old side.
    return (
        int(old_start), 1 if old_count is None else int(old_count),
        int(new_start), 1 if new_count is None else int(new_count),
        heading.strip(),
    )


def parse_patch(patch: str) -> list[Hunk]:
    """Walk a unified-diff body and record which lines are addressable on each side.

    Context lines exist on both sides, so they advance both counters and can be commented on
    either. A deletion only exists on the left, an addition only on the right. Everything
    between hunks is invisible to the API — that gap is the main source of 422s.
    """
    lines = patch.split("\n")
    # A trailing newline yields a final "" that would otherwise be counted as a context line,
    # inventing one phantom anchor past the end of every file.
    if lines and lines[-1] == "":
        lines.pop()

    hunks: list[Hunk] = []
    cur: Hunk | None = None
    left = right = 0

    for raw in lines:
        header = parse_hunk_header(raw)
        if header:
            old_start, old_count, new_start, new_count, heading = header
            cur = Hunk(len(hunks) + 1, old_start, old_count, new_start, new_count, heading)
            hunks.append(cur)
            # Counters are re-seeded by every header, never carried across the gap.
            left, right = old_start, new_start
            continue
        if cur is None:
            continue  # junk before the first @@; nothing to anchor to yet

        marker = raw[:1]
        text = raw[1:]
        if marker == "\\":
            continue  # "\ No newline at end of file" is metadata, not a line
        if marker == "-":
            _add(cur.left, left)
            _add(cur.deleted_left, left)
            cur.rows.append((LEFT, left, -1, raw))
            left += 1
        elif marker == "+":
            _add(cur.right, right)
            _add(cur.added_right, right)
            cur.rows.append((RIGHT, -1, right, raw))
            right += 1
        else:
            # " " context, or a bare "" that a round-trip through a file can produce.
            _add(cur.left, left)
            _add(cur.right, right)
            cur.rows.append(("BOTH", left, right, " " + text if marker == "" else raw))
            left += 1
            right += 1

    return hunks


def _unaddressable_reason(f: dict) -> str:
    status = f.get("status", "")
    changes = f.get("changes", 0)
    name = normalize_path(f.get("filename", "")).lower()
    if status == "renamed" and changes == 0:
        return RENAME_ONLY
    if name.endswith(BINARY_SUFFIXES):
        return BINARY
    if changes == 0:
        return MODE_ONLY
    # Has changes but GitHub withheld the patch — a very large diff. Never infer this from
    # size; the absence of the key is the only signal.
    return PATCH_ABSENT


def build_anchor_map(files: list[dict]) -> dict[str, FileAnchors]:
    amap: dict[str, FileAnchors] = {}
    for f in files:
        path = normalize_path(f.get("filename", ""))
        if not path:
            continue
        fa = FileAnchors(
            path=path,
            status=f.get("status", "modified"),
            previous_filename=f.get("previous_filename"),
        )
        patch = f.get("patch")
        if patch is None:
            fa.unaddressable_reason = _unaddressable_reason(f)
        else:
            fa.patch_present = True
            fa.hunks = parse_patch(patch)
            if not fa.hunks:
                fa.patch_present = False
                fa.unaddressable_reason = PATCH_ABSENT
        amap[path] = fa
    return amap


def hunk_for(fa: FileAnchors, side: str, line: int) -> Hunk | None:
    for h in fa.hunks:
        if h.covers(side, line):
            return h
    return None


def is_anchor(fa: FileAnchors, side: str, line: int) -> bool:
    return hunk_for(fa, side, line) is not None


def nearest_anchors(fa: FileAnchors, side: str, line: int, k: int = 2) -> list[int]:
    """Closest valid line numbers on `side`, to show the agent where the hunks actually are.

    Informational only. Never snap a comment onto one of these — see SKILL.md.
    """
    candidates: list[int] = []
    for lo, hi in fa.anchors(side):
        candidates.extend({lo, hi, min(max(line, lo), hi)})
    return sorted(set(candidates), key=lambda n: (abs(n - line), n))[:k]


def text_at(fa: FileAnchors, side: str, line: int) -> str | None:
    """Source text at an anchor, so a suggested side-flip can be eyeballed before it's taken."""
    for h in fa.hunks:
        for row_side, left_no, right_no, text in h.rows:
            num = left_no if side == LEFT else right_no
            if num == line and row_side in (side, "BOTH"):
                return text[1:].strip()
    return None


def _covering(fa: FileAnchors, side: str) -> str:
    parts = [f"hunk {h.index} covers {h.span(side)}" for h in fa.hunks if h.span(side) != "none"]
    return "; ".join(parts) or "no addressable lines on this side"


def validate_comment(amap: dict[str, FileAnchors], c: dict, index: int) -> Rejection | None:
    raw_path = c.get("path")
    side = c.get("side", RIGHT)
    line = c.get("line")

    if not raw_path:
        return Rejection(index, "", line, side, MISSING_FIELD, "no 'path'")
    path = normalize_path(raw_path)
    if not str(c.get("body", "")).strip():
        return Rejection(index, path, line, side, BODY_EMPTY, "comment body is empty")
    if not isinstance(line, int):
        return Rejection(index, path, None, side, MISSING_FIELD, "'line' must be an integer")
    if side not in SIDES:
        return Rejection(index, path, line, str(side), SIDE_INVALID, "side must be LEFT or RIGHT")

    fa = amap.get(path)
    if fa is None:
        hit = next((k for k in amap if k.lower() == path.lower()), None)
        if hit:
            return Rejection(index, path, line, side, PATH_CASE_MISMATCH, f"PR has '{hit}'")
        tail = path.rsplit("/", 1)[-1]
        near = [k for k in amap if k.rsplit("/", 1)[-1] == tail]
        hint = f"; did you mean {near[0]}?" if near else ""
        return Rejection(index, path, line, side, PATH_NOT_IN_PR,
                         f"not among the {len(amap)} files in this PR{hint}")
    if not fa.patch_present:
        return Rejection(index, path, line, side, PATH_NO_PATCH,
                         f"{fa.unaddressable_reason} — this file carries no diff to anchor to")

    if not is_anchor(fa, side, line):
        other = LEFT if side == RIGHT else RIGHT
        if is_anchor(fa, other, line):
            # The two sides number independently, so an overlap here can be a genuine
            # deleted-line mix-up OR pure numeric coincidence pointing at unrelated code.
            # Quote the target so the flip is checked against content, never taken on faith.
            snippet = (text_at(fa, other, line) or "")[:80]
            return Rejection(index, path, line, side, LINE_WRONG_SIDE,
                             f"line {line} is not on {side} but {other} {line} exists and reads "
                             f"'{snippet}' — only switch to {other} if that is the code you meant")
        return Rejection(index, path, line, side, LINE_NOT_IN_DIFF,
                         f"nearest {side} anchors: {nearest_anchors(fa, side, line)} "
                         f"({_covering(fa, side)})")

    start_line = c.get("start_line")
    if start_line is not None:
        start_side = c.get("start_side", side)
        if start_side not in SIDES:
            return Rejection(index, path, line, side, SIDE_INVALID, "start_side must be LEFT/RIGHT")
        if not isinstance(start_line, int):
            return Rejection(index, path, line, side, MISSING_FIELD, "'start_line' must be an int")
        if not is_anchor(fa, start_side, start_line):
            return Rejection(index, path, start_line, start_side, LINE_NOT_IN_DIFF,
                             f"range start not in diff; nearest: "
                             f"{nearest_anchors(fa, start_side, start_line)}")
        if start_line >= line:
            return Rejection(index, path, line, side, RANGE_ORDER,
                             f"start_line {start_line} must be strictly below line {line} "
                             f"(equal endpoints belong in a single-line comment)")
        if hunk_for(fa, start_side, start_line) is not hunk_for(fa, side, line):
            return Rejection(index, path, line, side, RANGE_SPANS_HUNKS,
                             "range crosses a gap between hunks, which isn't part of the diff")
    return None


def validate_all(amap: dict[str, FileAnchors], comments: list[dict]) -> tuple[list[dict], list[Rejection]]:
    valid: list[dict] = []
    rejected: list[Rejection] = []
    seen: set[tuple[str, str, int]] = set()

    for i, c in enumerate(comments):
        rej = validate_comment(amap, c, i)
        if rej:
            rejected.append(rej)
            continue
        key = (normalize_path(c["path"]), c.get("side", RIGHT), c["line"])
        if key in seen:
            rejected.append(Rejection(i, key[0], key[2], key[1], DUPLICATE_ANCHOR,
                                      "a previous comment already anchors here"))
            continue
        seen.add(key)
        valid.append(c)
    return valid, rejected


def to_wire(c: dict) -> dict:
    """Strip authoring-only keys. The draft may carry severity/title; the API may not see them."""
    out = {k: c[k] for k in WIRE_FIELDS if k in c and c[k] is not None}
    out["path"] = normalize_path(out["path"])
    out.setdefault("side", RIGHT)
    return out


def render_digest(amap: dict[str, FileAnchors], files: list[dict], max_rows: int = 400) -> str:
    """The diff with its anchor in the gutter, so line numbers get copied rather than derived.

    Reading a line number off the working tree is the single biggest cause of a rejected
    review: the number is correct for the file but usually falls between hunks. Every token
    in this gutter is a valid (side, line) pair by construction.
    """
    out: list[str] = [
        "# Review surface",
        "",
        "Each gutter token is an anchor you can use verbatim: `R123` means `side: RIGHT, line: 123`,",
        "`L45` means `side: LEFT, line: 45`. A line with both is a context line, addressable either",
        "way. Anything not listed here cannot carry an inline comment.",
        "",
    ]

    skipped = [fa for fa in amap.values() if not fa.patch_present]
    if skipped:
        out.append("## Not addressable inline")
        out.append("")
        for fa in sorted(skipped, key=lambda f: f.path):
            out.append(f"- `{fa.path}` — {fa.unaddressable_reason}")
        out.append("")
        out.append("Findings about these files belong in the overview body.")
        out.append("")

    by_path = {normalize_path(f.get("filename", "")): f for f in files}
    for path in sorted(p for p, fa in amap.items() if fa.patch_present):
        fa = amap[path]
        meta = by_path.get(path, {})
        counts = f"+{meta.get('additions', 0)} -{meta.get('deletions', 0)}"
        header = f"## {path} ({fa.status}, {counts})"
        if fa.previous_filename:
            header += f"\n\nRenamed from `{fa.previous_filename}`; comment using the new path above."
        out.append(header)
        out.append("")

        for h in fa.hunks:
            out.append(f"### hunk {h.index} — RIGHT {h.span(RIGHT)} · LEFT {h.span(LEFT)}"
                       + (f" — {h.heading}" if h.heading else ""))
            out.append("```diff")
            for side, left_no, right_no, text in h.rows[:max_rows]:
                # A context line is addressable on either side, so show both numbers rather
                # than picking one and quietly hiding the other from the reviewer.
                if side == LEFT:
                    gutter = f"L{left_no}"
                elif side == RIGHT:
                    gutter = f"R{right_no}"
                else:
                    gutter = f"R{right_no}/L{left_no}"
                out.append(f"{gutter:>14} |{text}")
            if len(h.rows) > max_rows:
                out.append(f"{'':>7} | ... {len(h.rows) - max_rows} more lines truncated in this "
                           f"digest; the full range above is still addressable")
            out.append("```")
            out.append("")
    return "\n".join(out) + "\n"


def _self_test(paths: list[str]) -> int:
    """Walk saved fixtures and assert the invariants that keep a review from 422-ing."""
    failures = 0
    for p in paths:
        with open(p, encoding="utf-8") as fh:
            files = json.load(fh)
        amap = build_anchor_map(files)
        addressable = [fa for fa in amap.values() if fa.patch_present]
        total_hunks = sum(len(fa.hunks) for fa in addressable)
        print(f"\n{p}: {len(amap)} files, {len(addressable)} addressable, {total_hunks} hunks")

        by_reason: dict[str, int] = {}
        for fa in amap.values():
            if not fa.patch_present:
                by_reason[fa.unaddressable_reason] = by_reason.get(fa.unaddressable_reason, 0) + 1
        for reason, n in sorted(by_reason.items()):
            print(f"  unaddressable: {reason} x{n}")

        for fa in addressable:
            for h in fa.hunks:
                # An addition is only ever on the right, a deletion only on the left.
                for lo, hi in h.added_right:
                    for n in range(lo, hi + 1):
                        if not is_anchor(fa, RIGHT, n):
                            print(f"  FAIL {fa.path}: added R{n} not addressable")
                            failures += 1
                for lo, hi in h.deleted_left:
                    for n in range(lo, hi + 1):
                        if not is_anchor(fa, LEFT, n):
                            print(f"  FAIL {fa.path}: deleted L{n} not addressable")
                            failures += 1
                # Counts in the header must match the lines actually walked.
                right_n = sum(hi - lo + 1 for lo, hi in h.right)
                left_n = sum(hi - lo + 1 for lo, hi in h.left)
                if right_n != h.new_count:
                    print(f"  FAIL {fa.path} hunk {h.index}: right {right_n} != header "
                          f"{h.new_count}")
                    failures += 1
                if left_n != h.old_count:
                    print(f"  FAIL {fa.path} hunk {h.index}: left {left_n} != header {h.old_count}")
                    failures += 1

            # A line just past the last hunk must be rejected — this is the gap that 422s.
            last = fa.hunks[-1]
            beyond = last.new_start + last.new_count + 5
            if is_anchor(fa, RIGHT, beyond):
                print(f"  FAIL {fa.path}: R{beyond} past the final hunk was accepted")
                failures += 1
            rej = validate_comment(amap, {"path": fa.path, "line": beyond, "side": RIGHT,
                                          "body": "x"}, 0)
            # Either rejection code is correct. LINE_WRONG_SIDE turns up when the old-side
            # numbering happens to cover the same integer — a real case in PR 61 — and it
            # still refuses the anchor, which is what matters here.
            if not rej or rej.code not in (LINE_NOT_IN_DIFF, LINE_WRONG_SIDE):
                print(f"  FAIL {fa.path}: R{beyond} past the last hunk was not rejected: {rej}")
                failures += 1

        # A rename-only entry must be rejected with a reason, not silently accepted.
        for fa in amap.values():
            if fa.unaddressable_reason:
                rej = validate_comment(amap, {"path": fa.path, "line": 1, "side": RIGHT,
                                              "body": "x"}, 0)
                if not rej or rej.code != PATH_NO_PATCH:
                    print(f"  FAIL {fa.path}: expected PATH_NO_PATCH, got {rej}")
                    failures += 1
                break

    print(f"\n{'FAILED: ' + str(failures) + ' assertion(s)' if failures else 'All checks passed.'}")
    return 1 if failures else 0


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        print(__doc__)
        sys.exit(0 if len(sys.argv) >= 2 else 2)
    sys.exit(_self_test(sys.argv[1:]))
