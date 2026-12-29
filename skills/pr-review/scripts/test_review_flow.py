"""Tests for check_comments.py and post_review.py end to end. `gh` is replaced: nothing is sent."""

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import check_comments  # noqa: E402
import post_review  # noqa: E402
from _gh import GhError  # noqa: E402
from test_diff_anchors import comment, pr_file  # noqa: E402

SHA = "a" * 40


class ReviewFlow(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.write("files.json", [pr_file()])
        self.write("anchors.json", {"head_sha": SHA, "pr": 7, "files": {}})
        self.context()
        self.head = SHA
        self.post_error = None
        self.calls = []

    def write(self, name, data):
        with open(os.path.join(self.dir, name), "w", encoding="utf-8") as fh:
            json.dump(data, fh)

    def read(self, name):
        with open(os.path.join(self.dir, name), encoding="utf-8") as fh:
            return json.load(fh)

    def context(self, **extra):
        self.write("context.json", {"number": 7, "repo": "o/r", "author": "ann", "viewer": "bob",
                                    "can_approve": True, **extra})

    def fake_gh(self, *args):
        self.calls.append(args)
        if "--method" not in args:
            return self.head + "\n"
        if self.post_error:
            raise self.post_error
        return json.dumps({"id": 1, "state": "COMMENTED"})

    def posts(self):
        return [c for c in self.calls if "POST" in c]

    def run_main(self, module, *argv):
        self.output = io.StringIO()
        with mock.patch.object(sys, "argv", [module.__name__, *argv]), \
                mock.patch.object(post_review, "gh", self.fake_gh), \
                contextlib.redirect_stdout(self.output), contextlib.redirect_stderr(self.output):
            try:
                return module.main()
            except SystemExit as e:
                return e.code

    def check(self, comments, body="overview", **extra):
        self.write("review.draft.json", {"event": "COMMENT", "body": body, "comments": comments, **extra})
        return self.run_main(check_comments, "--anchors", os.path.join(self.dir, "anchors.json"),
                             "--comments", os.path.join(self.dir, "review.draft.json"))

    def post(self, *argv):
        return self.run_main(post_review, "--pr", "7", "--dir", self.dir, *argv)


class CheckTest(ReviewFlow):
    def test_valid_draft(self):
        self.assertEqual(self.check([comment(severity="high")]), 0)
        self.assertEqual(self.read("review.valid.json")["comments"], [comment()])
        self.assertEqual(self.read("report.json")["anchors"][0]["kind"], "added")

    def test_some_rejected_keeps_the_valid_subset(self):
        self.assertEqual(self.check([comment(), comment(line=12), comment(line=25)]), 1)
        self.assertEqual(len(self.read("review.valid.json")["comments"]), 2)

    def test_mostly_rejected_stops(self):
        self.assertEqual(self.check([comment(), comment(line=25), comment(line=26)]), 2)

    def test_nothing_to_post_stops(self):
        self.assertEqual(self.check([], body=" "), 2)

    def test_unknown_event_is_a_usage_error(self):
        self.assertEqual(self.check([comment()], event="MERGE"), 3)


class PostTest(ReviewFlow):
    def setUp(self):
        super().setUp()
        self.assertEqual(self.check([comment()]), 0)

    def test_posts_the_checked_review_pinned_to_the_commit(self):
        self.assertEqual(self.post("--event", "COMMENT"), 0)
        self.assertEqual(len(self.posts()), 1)
        self.assertIn("repos/o/r/pulls/7/reviews", self.posts()[0])
        self.assertEqual(self.read("payload.json"), {
            "commit_id": SHA, "body": "overview", "comments": [comment()], "event": "COMMENT"})

    def test_dry_run_contacts_nothing(self):
        self.assertEqual(self.post("--dry-run"), 0)
        self.assertEqual(self.calls, [])
        self.assertIn("new11", self.output.getvalue())

    def test_pending_review_carries_no_event(self):
        self.assertEqual(self.post("--pending"), 0)
        self.assertNotIn("event", self.read("payload.json"))

    def test_refuses_when_the_head_moved(self):
        self.head = "b" * 40
        self.assertEqual(self.post(), 2)
        self.assertEqual(self.posts(), [])

    def test_refuses_an_anchor_edited_in_after_the_check(self):
        review = self.read("review.valid.json")
        review["comments"][0]["line"] = 25
        self.write("review.valid.json", review)
        self.assertEqual(self.post(), 1)
        self.assertEqual(self.calls, [])

    def test_refuses_to_approve_your_own_pr(self):
        self.context(can_approve=False)
        for event in ("APPROVE", "REQUEST_CHANGES"):
            self.assertEqual(self.post("--event", event), 2)
        self.assertEqual(self.posts(), [])

    def test_shows_the_github_error_verbatim(self):
        self.post_error = GhError(["api"], 1, "HTTP 422", '{"errors":["comments[0] line"]}')
        self.assertEqual(self.post(), 4)
        self.assertIn("comments[0] line", self.output.getvalue())
        self.assertFalse(os.path.exists(os.path.join(self.dir, "response.json")))


if __name__ == "__main__":
    unittest.main()
