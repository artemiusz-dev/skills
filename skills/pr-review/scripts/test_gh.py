"""Tests for the temp-dir lookup in _gh.py. No network, no `gh`.

  python3 -m unittest discover -s skills/pr-review/scripts -p 'test_*.py'
"""

import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _gh import out_dir  # noqa: E402


class OutDirTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(tmp.name)
        os.mkdir(".claude")
        env = {k: v for k, v in os.environ.items() if k != "PR_REVIEW_TEMP_DIR"}
        patcher = mock.patch.dict(os.environ, env, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_default(self):
        self.assertEqual(out_dir(7), os.path.join(".claude", "temp", "pr-review", "7"))

    def test_environment_override(self):
        os.environ["PR_REVIEW_TEMP_DIR"] = "env"
        self.assertEqual(out_dir(7), os.path.join("env", "pr-review", "7"))


if __name__ == "__main__":
    unittest.main()
