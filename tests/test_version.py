"""tools/version.py: every copy of the version agrees, and setting it writes them all and nothing else."""

import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import version as tool  # noqa: E402  (tools/version.py)


class Version(unittest.TestCase):
    def test_every_copy_agrees(self):
        found = tool.copies()
        self.assertEqual(len(set(found.values())), 1, found)
        self.assertRegex(found["deltapatcher/__init__.py"], r"^\d+\.\d+\.\d+$")
        # pyproject.toml has no copy of its own: it reads the package's
        with open(os.path.join(ROOT, "pyproject.toml"), encoding="utf-8") as f:
            text = f.read()
        self.assertIn('dynamic = ["version"]', text)
        self.assertIn('attr = "deltapatcher.__version__"', text)

    def test_the_app_and_the_engine_name_the_same_repository(self):
        import deltapatcher
        with open(os.path.join(ROOT, "app", "src", "shared", "project.ts"), encoding="utf-8") as f:
            self.assertIn("export const REPO = '%s'" % deltapatcher.REPO, f.read())

    def test_the_next_version(self):
        self.assertEqual(tool.bumped("0.2.0", "1.4.2"), "1.4.2")
        self.assertEqual(tool.bumped("0.2.0", "v1.4.2"), "1.4.2")
        self.assertEqual(tool.bumped("0.2.0", "patch"), "0.2.1")
        self.assertEqual(tool.bumped("0.2.9", "minor"), "0.3.0")
        self.assertEqual(tool.bumped("0.3.4", "major"), "1.0.0")
        for bad in ("1.4", "1.4.2-beta", "latest"):
            with self.assertRaises(SystemExit):
                tool.bumped("0.2.0", bad)

    def test_a_release_needs_its_text(self):
        now = tool.current()
        self.assertEqual(tool.check(text=True), now)                                # this version's own is written
        with tempfile.TemporaryDirectory() as tmp:
            there = os.path.join(tmp, "text.md")
            with mock.patch.object(tool, "notes", return_value=there):
                for text in (None, tool.TEXT % {"new": now, "old": "0.0.1", "to_write": tool.TO_WRITE}):
                    if text:
                        tool.write(there, text)
                    with self.assertRaises(SystemExit):
                        tool.check(text=True)
                    self.assertEqual(tool.check(), now)
                tool.write(there, text.replace(tool.TO_WRITE, "it is faster"))
                self.assertEqual(tool.check(text=True), now)

    def test_a_bump_starts_the_text_and_keeps_one_that_is_there(self):
        with tempfile.TemporaryDirectory() as tmp:
            there = os.path.join(tmp, "text.md")
            with mock.patch.object(tool, "notes", return_value=there), mock.patch.object(tool, "set_version"), \
                    contextlib.redirect_stdout(io.StringIO()):
                tool.main(["98.0.1"])
                text = tool.read(there)
                self.assertIn("### **v98.0.1**", text)
                self.assertIn("compare/v%s...v98.0.1" % tool.current(), text)
                tool.write(there, "written already")
                tool.main(["98.0.1"])
                self.assertEqual(tool.read(there), "written already")

    def test_setting_it_writes_every_copy_and_nothing_else(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        paths = {}
        for name in ("INIT", "PACKAGE", "LOCK"):
            real = getattr(tool, name)
            paths[name] = os.path.join(tmp, os.path.basename(real))
            shutil.copyfile(real, paths[name])
        with mock.patch.multiple(tool, **paths):
            before = {k: tool.read(p) for k, p in paths.items()}
            tool.set_version("9.8.7")
            self.assertEqual(set(tool.copies().values()), {"9.8.7"})
            for k, p in paths.items():
                old, new = before[k].splitlines(), tool.read(p).splitlines()
                self.assertEqual(len(old), len(new), k)
                changed = [a for a, b in zip(old, new) if a != b]
                self.assertEqual(len(changed), 2 if k == "LOCK" else 1, (k, changed))
            json.loads(tool.read(paths["LOCK"]))
            self.assertEqual(tool.check(), "9.8.7")


if __name__ == "__main__":
    unittest.main()
