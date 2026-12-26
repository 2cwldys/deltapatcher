"""What the Builds workflow publishes: a branch's builds (what tools/stamp_build.py writes into one, and
tools/publish_branch.py) and the release of a new version (tools/publish_release.py)."""

import contextlib
import io
import json
import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from helpers import TempCase, write  # noqa: E402
from deltapatcher import __version__, selfupdate  # noqa: E402
import publish_branch  # noqa: E402  (tools/publish_branch.py)
import publish_release  # noqa: E402  (tools/publish_release.py)
import stamp_build  # noqa: E402  (tools/stamp_build.py)

OLD, NEW = "a" * 40, "b" * 40
NAMES = ["DeltaPatcher-%s-setup.exe", "DeltaPatcher-%s-windows-x64.zip", "DeltaPatcher-%s-portable.exe",
         "deltapatcher-%s-cli-windows-x64.exe", "DeltaPatcher-%s.AppImage", "DeltaPatcher-%s-linux-x64.tar.gz",
         "deltapatcher-%s-cli-linux-x64.tar.gz", "DeltaPatcher-%s-arm64.dmg", "DeltaPatcher-%s-arm64-mac.zip",
         "deltapatcher-%s-cli-macos-arm64.tar.gz"]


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
        self.assertEqual(self.stamped("--branch", "", "--commit", NEW), ("", NEW))       # a pull request
        self.assertEqual(self.stamped("--branch", "it's \"odd\"", "--commit", NEW), ("it's \"odd\"", NEW))
        for bad in (["--branch", "main"], ["--branch", "main", "--commit", "1234"]):
            with self.assertRaises(SystemExit):
                self.stamped(*bad)

    def test_a_folder_that_is_no_clone(self):
        with mock.patch.object(stamp_build, "ROOT", self.p("unpacked")):
            self.assertEqual(self.stamped(), ("", ""))


class FakeGh(object):
    """gh, for one repository's one pre-release: the calls in order, and what is published after each."""

    def __init__(self, release=None, fail=""):
        self.release, self.fail, self.calls = release, fail, []

    def names(self):
        return [a["name"] for a in self.release["assets"]]

    def whole(self):
        """Whoever asks now is given a whole build: every file its text names is there."""
        facts = selfupdate.build_facts(self.release["body"])
        label = selfupdate.build_label(facts["Branch"], facts["Commit"])
        return all(publish_branch.labelled(n % facts["Version"], facts["Version"], label) in self.names() for n in NAMES)

    def __call__(self, *args):
        what = "tag" if "PATCH" in args else " ".join(args[:2]) if args[0] == "release" else "look"
        self.calls.append(what)
        if what == self.fail:
            return 1, "", "HTTP 500"
        if what == "look":
            return (0, json.dumps(self.release), "") if self.release else (1, "", "gh: Not Found (HTTP 404)")
        files = [os.path.basename(x) for x in args[3:] if os.path.isfile(x) and not x.endswith(".md")]
        if "--notes-file" in args:
            with open(args[args.index("--notes-file") + 1], encoding="utf-8") as f:
                body = f.read()
            assert "--prerelease" in args and "--latest=false" in args
        if what == "release create":
            self.release = {"body": body, "assets": [{"name": n} for n in files]}
        elif what == "release upload":
            self.release["assets"] += [{"name": n} for n in files if n not in self.names()]
        elif what == "release edit":
            self.release["body"] = body
        elif what == "release delete-asset":
            self.release["assets"] = [a for a in self.release["assets"] if a["name"] != args[3]]
        if self.release:
            assert self.whole(), "%s left half a build" % what
        return 0, "", ""


class Release(TempCase):
    BEFORE = {"tag_name": "v0.0.9"}

    def release(self, there=None, before=BEFORE, tagged=OLD, leave_out=(), more=(), commit=NEW):
        """What gh is asked to do for a push of `commit`: `there` is this version's release, `tagged` its tag's commit, and
        `before` the newest release."""
        self.runs = getattr(self, "runs", 0) + 1
        folder = self.p("files-%d" % self.runs)
        for n in [n % __version__ for n in NAMES if n not in leave_out] + list(more):
            write(os.path.join(folder, n), n)
        calls = []

        def gh(*args):
            calls.append(args)
            if args[0] != "api":
                return 0, "", ""
            answer = before if args[1].endswith("/latest") else {"object": {"sha": tagged}} if "/git/ref/" in args[1] else there
            return (0, json.dumps(answer), "") if answer else (1, "", "gh: Not Found (HTTP 404)")
        with mock.patch.object(publish_branch, "gh", gh), contextlib.redirect_stdout(io.StringIO()):
            publish_release.main(["--repo", "o/r", "--commit", commit, folder])
        return [(c[:3], sorted(os.path.basename(x) for x in c[3:] if x.startswith(folder)), c) for c in calls if c[0] == "release"]

    def test_a_higher_version_makes_the_release_with_every_file(self):
        for before in (self.BEFORE, None):                                           # None: the first release of all
            (what, files, args), = self.release(before=before)
            self.assertEqual(what, ("release", "create", "v" + __version__))
            self.assertEqual(files, sorted(n % __version__ for n in NAMES))          # under their own names
            self.assertEqual(args[args.index("--target") + 1], NEW)                  # the tag goes on the commit that was built
            self.assertFalse({"--prerelease", "--draft"} & set(args))

    def test_any_other_push_changes_nothing(self):
        there = {"assets": [{"name": NAMES[0] % __version__}]}
        self.assertEqual(self.release(there), [])                                    # released, from an earlier commit
        self.assertEqual(self.release(before={"tag_name": "v99.0.0"}), [])           # below the newest release

    def test_a_release_made_by_hand_is_given_what_it_lacks(self):
        there = {"body": "their own text", "assets": [{"name": NAMES[0] % __version__}]}
        (what, files, _args), = self.release(there, tagged=NEW)
        self.assertEqual(what, ("release", "upload", "v" + __version__))
        self.assertEqual(files, sorted(n % __version__ for n in NAMES[1:]))
        self.assertEqual(self.release({"assets": [{"name": n % __version__} for n in NAMES]}, tagged=NEW), [])

    def test_nothing_is_published_when_something_is_wrong(self):
        for wrong in ({"commit": "1234"}, {"leave_out": NAMES[3:4]}, {"more": ["notes.txt"]},
                      {"more": ["DeltaPatcher-0.0.1-setup.exe"]}):
            with self.assertRaises(SystemExit, msg=wrong):
                self.release(**wrong)

    def test_github_does_not_answer(self):
        def gh(*args):
            return 1, "", "HTTP 404" if "/tags/" in args[1] else "HTTP 500"
        with mock.patch.object(publish_branch, "gh", gh), self.assertRaises(SystemExit):
            publish_release.main(["--repo", "o/r", "--commit", NEW, self.p("none")])


class Publish(TempCase):
    def publish(self, gh, commit, run, branch="main", leave_out=()):
        self.runs = getattr(self, "runs", 0) + 1
        folder = self.p("files-%d" % self.runs)                          # as each run of the workflow has its own
        for n in NAMES:
            if n not in leave_out:
                write(os.path.join(folder, n % __version__), n)
        out = io.StringIO()
        with mock.patch.object(publish_branch, "gh", gh), contextlib.redirect_stdout(out):
            publish_branch.main(["--repo", "o/r", "--branch", branch, "--commit", commit, "--run", str(run), folder])
        return out.getvalue()

    def test_the_first_and_the_next(self):
        gh = FakeGh()
        self.publish(gh, OLD, 1)
        self.assertEqual(gh.calls, ["look", "release create"])
        self.publish(gh, NEW, 2)
        self.assertEqual(gh.calls[2:6], ["look", "release upload", "release edit", "tag"])
        self.assertEqual(set(gh.calls[6:]), {"release delete-asset"})
        self.assertEqual(len(gh.names()), len(NAMES))
        self.assertTrue(all("-main-bbbbbbb" in n for n in gh.names()))
        # and DeltaPatcher reads it, and finds its file on every system
        with mock.patch.object(selfupdate, "_ask", return_value=gh.release):
            found = selfupdate.latest_build("main")
        self.assertEqual((found["commit"], found["version"]), (NEW, __version__))
        for system, kinds in ((("windows", "x64"), ("cli", "setup", "zip")), (("linux", "x64"), ("cli", "appimage")),
                              (("macos", "arm64"), ("cli", "dmg"))):
            with mock.patch.object(selfupdate, "system", return_value=system):
                for kind in kinds:
                    self.assertTrue(selfupdate.pick(found["assets"], kind, found["version"], found["label"]), (system, kind))

    def test_the_same_run_again(self):
        gh = FakeGh()
        self.publish(gh, NEW, 2)
        self.publish(gh, NEW, 2)
        self.assertEqual(len(gh.names()), len(NAMES))

    def test_an_older_run_changes_nothing(self):
        gh = FakeGh()
        self.publish(gh, NEW, 10)
        self.assertIn("nothing changed", self.publish(gh, OLD, 9))
        self.assertEqual(gh.calls[2:], ["look"])

    def test_stopped_halfway_the_old_build_stands(self):
        gh = FakeGh()
        self.publish(gh, OLD, 1)
        gh.fail = "release edit"
        with self.assertRaises(SystemExit):
            self.publish(gh, NEW, 2)
        self.assertIn(OLD, gh.release["body"])
        self.assertTrue(gh.whole())
        gh.fail = ""
        self.publish(gh, "c" * 40, 3)                                   # the next run clears what was left
        self.assertEqual(len(gh.names()), len(NAMES))

    def test_the_tag_alone_is_no_reason_to_fail(self):
        gh = FakeGh()
        self.publish(gh, OLD, 1)
        gh.fail = "tag"
        self.assertIn("warning", self.publish(gh, NEW, 2))
        self.assertEqual(len(gh.names()), len(NAMES))

    def test_refused(self):
        gh = FakeGh()
        self.publish(gh, OLD, 1, branch="feature/x")
        for args in (dict(branch="feature-x"), dict(branch="releases"), dict(branch="no good"),
                     dict(branch="new", leave_out=NAMES[-1:])):                 # the same tag; no macOS build
            calls = len(gh.calls)
            g = gh if args["branch"] != "new" else FakeGh()
            with self.assertRaises(SystemExit):
                self.publish(g, NEW, 2, **args)
            self.assertNotIn("release upload", gh.calls[calls:])
            self.assertNotIn("release create", g.calls[calls:] if g is gh else g.calls)
        with self.assertRaises(SystemExit):                                     # GitHub down is not "none there"
            self.publish(FakeGh(fail="look"), NEW, 2)


if __name__ == "__main__":
    unittest.main()
