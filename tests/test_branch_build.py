"""The branch and commit a build is made from, as tools/stamp_build.py writes them."""

import contextlib
import io
import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from helpers import TempCase  # noqa: E402
import stamp_build  # noqa: E402  (tools/stamp_build.py)

NEW = "b" * 40


class Stamp(TempCase):
    def stamped(self, *args):
        out = self.p("_build.py")
        with mock.patch.object(stamp_build, "OUT", out), contextlib.redirect_stdout(io.StringIO()):
            stamp_build.main(list(args))
        values = {}
        with open(out, encoding="utf-8") as f:
            exec(f.read(), values)
        return values["BRANCH"], values["COMMIT"]

    def test_as_given(self):
        self.assertEqual(self.stamped("--branch", "main", "--commit", NEW), ("main", NEW))
        self.assertEqual(self.stamped("--branch", "", "--commit", NEW), ("", NEW))       # a tag, a pull request
        self.assertEqual(self.stamped("--branch", "it's \"odd\"", "--commit", NEW), ("it's \"odd\"", NEW))
        for bad in (["--branch", "main"], ["--branch", "main", "--commit", "1234"]):
            with self.assertRaises(SystemExit):
                self.stamped(*bad)

    def test_a_folder_that_is_no_clone(self):
        with mock.patch.object(stamp_build, "ROOT", self.p("unpacked")):
            self.assertEqual(self.stamped(), ("", ""))


if __name__ == "__main__":
    unittest.main()
