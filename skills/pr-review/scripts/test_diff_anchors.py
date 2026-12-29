"""Tests for the diff-to-anchor map: which lines GitHub accepts a review comment on."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import diff_anchors as da  # noqa: E402

# Two hunks. Old side: 10-13 and 40-41; new side: 10-14 and 41-41.
PATCH = "\n".join([
    "@@ -10,4 +10,5 @@ function a() {",
    " ctx10",
    "-old11",
    "+new11",
    "+new12",
    " ctx12",
    " ctx13",
    "@@ -40,2 +41 @@",
    "-old40",
    " ctx41",
    "\\ No newline at end of file",
])


def pr_file(name="src/a.ts", patch=PATCH, **extra):
    f = {"filename": name, "status": "modified", "changes": 4, "additions": 2, "deletions": 2, **extra}
    if patch is not None:
        f["patch"] = patch
    return f


def comment(**extra):
    return {"path": "src/a.ts", "line": 11, "side": "RIGHT", "body": "x", **extra}


class ParseTest(unittest.TestCase):
    def setUp(self):
        self.fa = da.build_anchor_map([pr_file()])["src/a.ts"]

    def test_ranges_match_the_header(self):
        first, second = self.fa.hunks
        self.assertEqual((first.left, first.right), ([[10, 13]], [[10, 14]]))
        self.assertEqual((second.left, second.right), ([[40, 41]], [[41, 41]]))
        self.assertEqual((first.added_right, first.deleted_left), ([[11, 12]], [[11, 11]]))

    def test_omitted_count_means_one(self):
        self.assertEqual(da.parse_hunk_header("@@ -5 +5,3 @@"), (5, 1, 5, 3, ""))

    def test_heading_may_contain_the_marker(self):
        self.assertEqual(da.parse_hunk_header("@@ -1,2 +1,2 @@ a @@ b")[4], "a @@ b")

    def test_trailing_newline_adds_no_phantom_line(self):
        fa = da.build_anchor_map([pr_file(patch=PATCH.replace("\n\\ No newline at end of file", "\n"))])
        self.assertEqual(fa["src/a.ts"].hunks[1].right, [[41, 41]])

    def test_text_is_read_from_the_requested_side(self):
        self.assertEqual(da.text_at(self.fa, "RIGHT", 11), "new11")
        self.assertEqual(da.text_at(self.fa, "LEFT", 11), "old11")

    def test_files_without_a_patch_say_why(self):
        amap = da.build_anchor_map([
            pr_file("moved.ts", None, status="renamed", changes=0),
            pr_file("logo.PNG", None),
            pr_file("run.sh", None, changes=0),
            pr_file("huge.ts", None),
        ])
        self.assertEqual({p: fa.unaddressable_reason for p, fa in amap.items()}, {
            "moved.ts": da.RENAME_ONLY, "logo.PNG": da.BINARY,
            "run.sh": da.MODE_ONLY, "huge.ts": da.PATCH_ABSENT,
        })


class ValidateTest(unittest.TestCase):
    def setUp(self):
        self.amap = da.build_anchor_map([pr_file(), pr_file("logo.png", None)])

    def code(self, **extra):
        rejection = da.validate_comment(self.amap, comment(**extra), 0)
        return rejection and rejection.code

    def test_accepts_every_kind_of_line(self):
        self.assertIsNone(self.code())
        self.assertIsNone(self.code(side="LEFT"))
        self.assertIsNone(self.code(line=10))
        self.assertIsNone(self.code(line=10, side="LEFT"))
        self.assertIsNone(self.code(path=".\\src\\a.ts"))

    def test_rejects_with_a_stable_code(self):
        for expected, extra in [
            (da.LINE_NOT_IN_DIFF, {"line": 25}),
            (da.LINE_WRONG_SIDE, {"line": 40}),
            (da.PATH_NOT_IN_PR, {"path": "src/b.ts"}),
            (da.PATH_CASE_MISMATCH, {"path": "src/A.ts"}),
            (da.PATH_NO_PATCH, {"path": "logo.png"}),
            (da.SIDE_INVALID, {"side": "right"}),
            (da.BODY_EMPTY, {"body": "  "}),
            (da.MISSING_FIELD, {"path": ""}),
            (da.MISSING_FIELD, {"line": "11"}),
        ]:
            with self.subTest(expected, **extra):
                self.assertEqual(self.code(**extra), expected)

    def test_wrong_side_quotes_the_line_on_the_other_side(self):
        self.assertIn("'old40'", da.validate_comment(self.amap, comment(line=40), 0).detail)

    def test_ranges(self):
        self.assertIsNone(self.code(start_line=11, line=13))
        self.assertEqual(self.code(start_line=11, line=11), da.RANGE_ORDER)
        self.assertEqual(self.code(start_line=13, line=41), da.RANGE_SPANS_HUNKS)
        self.assertEqual(self.code(start_line=2, line=11), da.LINE_NOT_IN_DIFF)

    def test_second_comment_on_one_anchor_is_a_duplicate(self):
        valid, rejected = da.validate_all(self.amap, [comment(), comment(body="y"), comment(side="LEFT")])
        self.assertEqual(len(valid), 2)
        self.assertEqual([(r.index, r.code) for r in rejected], [(1, da.DUPLICATE_ANCHOR)])


class OutputTest(unittest.TestCase):
    def test_wire_comment_drops_private_keys(self):
        wire = da.to_wire({"path": "./src/a.ts", "line": 11, "body": "x", "severity": "high", "start_line": None})
        self.assertEqual(wire, {"path": "src/a.ts", "line": 11, "body": "x", "side": "RIGHT"})

    def test_every_anchor_in_the_digest_is_valid(self):
        files = [pr_file(), pr_file("logo.png", None)]
        amap = da.build_anchor_map(files)
        digest = da.render_digest(amap, files)
        self.assertIn("- `logo.png` — BINARY", digest)
        tokens = [t for line in digest.split("\n") if " |" in line
                  for t in line.split("|")[0].strip().split("/")]
        self.assertEqual(len(tokens), 12)  # 4 context lines on both sides, 4 changed lines on one
        for token in tokens:
            side = da.RIGHT if token[0] == "R" else da.LEFT
            self.assertTrue(da.is_anchor(amap["src/a.ts"], side, int(token[1:])), token)


if __name__ == "__main__":
    unittest.main()
