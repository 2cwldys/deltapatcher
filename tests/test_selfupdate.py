"""DeltaPatcher's own updates, against a stand-in for GitHub's releases API on this machine."""

import hashlib
import http.server
import io
import json
import os
import sys
import tarfile
import subprocess
import threading
import unittest
import urllib.parse
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from helpers import TempCase, read, write  # noqa: E402  (first: settings and logs go to a sandbox)
from deltapatcher import REPO, __version__, backup, cli, config, selfupdate, sourcecopy  # noqa: E402

OLD, NEW, OTHER = "a" * 40, "b" * 40, "c" * 40            # commits


class FakeGitHub(object):
    """GET /repos/<REPO>/releases/latest, /releases/tags/<tag>, /compare/<base>...<head>, and the files they name;
    counts the API calls."""

    def __init__(self):
        self.files = {}
        self.release = None
        self.tags = {}               # {tag: a branch's pre-release}
        self.compare = {}            # {(base, head): status}; anything else is a commit GitHub does not have
        self.api_calls = 0
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                if self.path == "/repos/%s/releases/latest" % REPO:
                    outer.api_calls += 1
                    if outer.release is None:
                        self.send_error(404)
                        return
                    body = json.dumps(outer.release).encode()
                elif self.path.startswith("/repos/%s/" % REPO):
                    outer.api_calls += 1
                    what = urllib.parse.unquote(self.path.split("?")[0][len("/repos/%s/" % REPO):])
                    doc = None
                    if what.startswith("releases/tags/"):
                        doc = outer.tags.get(what[len("releases/tags/"):])
                    elif what.startswith("compare/"):
                        status = outer.compare.get(tuple(what[len("compare/"):].split("...")))
                        doc = {"status": status} if status else None
                    if doc is None:
                        self.send_error(404)
                        return
                    body = json.dumps(doc).encode()
                elif self.path in outer.files:
                    body = outer.files[self.path]
                else:
                    self.send_error(404)
                    return
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.base = "http://127.0.0.1:%d" % self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def publish_branch(self, branch, commit, version=__version__, files=()):
        release, self.release = self.release, None
        self.publish(version, dict(files))
        self.release["body"] = "The newest build.\r\n\r\n```\r\nBranch: %s\r\nCommit: %s\r\nVersion: %s\r\nRun: 7\r\n```\r\n" % (
            branch, commit, version)
        self.release["tag_name"] = selfupdate.branch_tag(branch)
        self.tags[selfupdate.branch_tag(branch)], self.release = self.release, release

    def publish(self, version, files):
        assets = []
        for name, data in files.items():
            self.files["/dl/" + name] = data
            assets.append({"name": name, "browser_download_url": self.base + "/dl/" + name, "size": len(data),
                           "digest": "sha256:" + hashlib.sha256(data).hexdigest()})
        self.release = {"tag_name": "v" + version, "html_url": "https://github.com/%s/releases/v%s" % (REPO, version),
                        "body": "What is new", "assets": assets}

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()


def cli_tar(data):
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:gz") as tar:
        info = tarfile.TarInfo("deltapatcher-cli")
        info.size = len(data)
        info.mode = 0o755
        tar.addfile(info, io.BytesIO(data))
    return out.getvalue()


class SelfUpdate(TempCase):
    def setUp(self):
        TempCase.setUp(self)
        self.gh = FakeGitHub()
        self.addCleanup(self.gh.close)
        patcher = mock.patch.object(selfupdate, "API", self.gh.base)
        patcher.start()
        self.addCleanup(patcher.stop)

    def built(self, branch, commit):
        """This DeltaPatcher as a program built from that branch and commit."""
        for name, value in (("BRANCH", branch), ("COMMIT", commit)):
            p = mock.patch.object(selfupdate, name, value)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(sourcecopy, "root", return_value="")
        p.start()
        self.addCleanup(p.stop)

    def offer(self, update_from=""):
        out = selfupdate.offer(update_from)
        return out["newer"], out["current"], out["latest"], out["from"]

    def test_versions_are_compared_by_number(self):
        self.assertTrue(selfupdate.is_newer("0.10.0", "0.9.9"))
        self.assertTrue(selfupdate.is_newer("v1.0.0", "0.99.0"))
        self.assertFalse(selfupdate.is_newer("v0.2.0", "0.2.0"))
        self.assertFalse(selfupdate.is_newer("0.1.9", "0.2.0"))
        self.assertFalse(selfupdate.is_newer("", "0.2.0"))
        self.assertFalse(selfupdate.is_newer("nightly", "0.2.0"))

    def test_the_file_for_each_system(self):
        names = ["DeltaPatcher-0.3.0-setup.exe", "DeltaPatcher-0.3.0-windows-x64.zip", "DeltaPatcher-0.3.0.AppImage",
                 "DeltaPatcher-0.3.0-arm64.dmg", "DeltaPatcher-0.3.0-arm64-mac.zip", "deltapatcher-0.3.0-cli-windows-x64.exe",
                 "deltapatcher-0.3.0-cli-linux-x64.tar.gz", "deltapatcher-0.3.0-cli-macos-arm64.tar.gz"]
        assets = [{"name": n} for n in names]
        cases = {("windows", "x64"): {"cli": "deltapatcher-0.3.0-cli-windows-x64.exe", "setup": "DeltaPatcher-0.3.0-setup.exe",
                                      "zip": "DeltaPatcher-0.3.0-windows-x64.zip"},
                 ("linux", "x64"): {"cli": "deltapatcher-0.3.0-cli-linux-x64.tar.gz", "appimage": "DeltaPatcher-0.3.0.AppImage"},
                 ("macos", "arm64"): {"cli": "deltapatcher-0.3.0-cli-macos-arm64.tar.gz", "dmg": "DeltaPatcher-0.3.0-arm64.dmg"}}
        for sysarch, kinds in cases.items():
            with mock.patch.object(selfupdate, "system", return_value=sysarch):
                for kind, name in kinds.items():
                    self.assertEqual(selfupdate.pick(assets, kind)["name"], name, (sysarch, kind))
        with mock.patch.object(selfupdate, "system", return_value=("linux", "arm64")):
            self.assertIsNone(selfupdate.pick(assets, "cli"))                  # none built for it

    def test_latest_and_a_checked_download(self):
        self.assertIsNone(selfupdate.latest())                                 # no release yet
        self.gh.publish("9.9.9", {"deltapatcher-9.9.9-cli-windows-x64.exe": b"new program"})
        found = selfupdate.latest()
        self.assertEqual((found["version"], found["tag"]), ("9.9.9", "v9.9.9"))
        asset = found["assets"][0]
        self.assertEqual(asset["sha256"], hashlib.sha256(b"new program").hexdigest())
        path = selfupdate.download(asset, folder=self.p("dl"))
        self.assertEqual(read(path), b"new program")

        bad = dict(asset, sha256="0" * 64)                                     # changed on the way: not used
        with self.assertRaises(selfupdate.UpdateCheckError):
            selfupdate.download(bad, folder=self.p("dl2"))
        self.assertEqual(os.listdir(self.p("dl2")), [])
        short = dict(asset, size=asset["size"] + 1)
        with self.assertRaises(selfupdate.UpdateCheckError):
            selfupdate.download(short, folder=self.p("dl3"))

    def test_the_running_program_is_replaced(self):
        program = self.p("bin", "deltapatcher-cli.exe" if os.name == "nt" else "deltapatcher-cli")
        write(program, b"old program")
        write(self.p("dl", "new"), b"new program")
        selfupdate.replace_running_program(self.p("dl", "new"), program)
        self.assertEqual(read(program), b"new program")
        if os.name == "nt":
            self.assertEqual(read(program + ".old"), b"old program")           # Windows: renamed, removed later
            selfupdate.remove_leftover(program)
        self.assertFalse(os.path.exists(program + ".old"))
        write(self.p("dl", "deltapatcher-9.9.9-cli-linux-x64.tar.gz"), cli_tar(b"from the archive"))
        self.assertEqual(read(selfupdate.cli_from(self.p("dl", "deltapatcher-9.9.9-cli-linux-x64.tar.gz"))), b"from the archive")

    @unittest.skipIf(os.name == "nt", "Windows has no modes")
    def test_a_replaced_program_runs_for_whom_the_old_one_did(self):
        program = self.p("bin", "deltapatcher-cli")
        write(self.p("dl", "new"), b"new program")
        for mode in (0o700, 0o750):
            write(program, b"old program")
            os.chmod(program, mode)
            selfupdate.replace_running_program(self.p("dl", "new"), program)
            self.assertEqual((read(program), os.stat(program).st_mode & 0o777), (b"new program", mode))

    def test_the_daily_check_asks_once(self):
        self.gh.publish("9.9.9", {})
        out = {"current": __version__, "latest": "9.9.9"}
        self.assertEqual(selfupdate.cached_check(self.p("cfg")), out)
        self.assertEqual(selfupdate.cached_check(self.p("cfg")), out)
        self.assertEqual(self.gh.api_calls, 1)
        self.assertIsNone(selfupdate.cached_check(self.p("cfg2"), enabled=False))
        self.assertEqual(self.gh.api_calls, 1)

    def test_the_daily_check_asks_again_for_another_setting_or_build(self):
        self.built("", OLD)
        self.gh.publish(__version__, {})
        self.gh.publish_branch("main", NEW)
        self.gh.compare[(OLD, NEW)] = "ahead"
        folder = self.p("cfg")
        self.assertIsNone(selfupdate.cached_check(folder))
        self.assertEqual(selfupdate.cached_check(folder, update_from="main"), {"current": __version__, "latest": "main bbbbbbb"})
        self.built("main", NEW)                                                # updated: not offered what it is
        self.assertIsNone(selfupdate.cached_check(folder, update_from="main"))
        calls = self.gh.api_calls
        self.assertIsNone(selfupdate.cached_check(folder, update_from="main"))
        self.assertEqual(self.gh.api_calls, calls)
        for kept in (b"not json", b"[]", b'{"checked": 99999999999, "latest": "0.3.0"}'):       # an older version's, or broken
            write(os.path.join(folder, selfupdate.CHECK_FILE), kept)
            self.assertIsNone(selfupdate.cached_check(folder, update_from="main"))

    def test_the_setting(self):
        for text, want in (("", ""), (" Releases ", "releases"), ("main", "main"), ("feature/x-1", "feature/x-1")):
            self.assertEqual(selfupdate.setting(text), want)
        for bad in ("two words", "-x", "../main", "a..b", "a//b", "a/.b", "a/", "a.", "a.lock", "x" * 101, "a\nb", "main\n.",
                    "a?b", "a:b", "https://example.com"):
            with self.assertRaises(ValueError):
                selfupdate.setting(bad)
        self.assertEqual(config._convert("update_from", "two words"), "releases")                # written by hand
        rc, last = self.run_json(["config", "set", "update_from=two words"])
        self.assertEqual((rc, last["code"]), (1, "bad-setting"))
        rc, last = self.run_json(["config", "set", "update_from=main"])
        self.assertEqual((rc, last["data"]["settings"]["update_from"]), (0, "main"))

    def test_a_release_is_never_offered_a_branch(self):
        # its files come from a build of main: the release's tag contains its commit
        self.built("main", OLD)
        self.gh.publish(__version__, {})
        self.gh.publish_branch("main", NEW)
        self.gh.compare[(OLD, NEW)] = "ahead"
        for how in ("identical", "behind"):                                     # behind: the tag is on a later commit
            self.gh.compare[("v" + __version__, OLD)] = how
            for chosen in ("", "releases"):
                self.assertEqual(self.offer(chosen), (False, __version__, __version__, "releases"))
        self.gh.publish("9.9.9", {})
        self.assertEqual(self.offer(), (True, __version__, "9.9.9", "releases"))
        self.assertEqual(self.offer("main"), (True, "main aaaaaaa", "main bbbbbbb", "main"))      # only when chosen

    def test_a_branch_build_follows_its_branch(self):
        self.built("main", OLD)
        self.gh.publish("0.0.1", {})
        self.gh.publish_branch("main", NEW)
        for tag_says in ("ahead", "diverged", None):                            # after the release, or none of it yet
            self.gh.compare = {("v" + __version__, OLD): tag_says}
            for how, newer in (("ahead", True), ("diverged", True), ("behind", False)):
                self.gh.compare[(OLD, NEW)] = how
                for chosen in ("", "main"):
                    self.assertEqual(self.offer(chosen), (newer, "main aaaaaaa", "main bbbbbbb", "main"), (how, chosen))
        self.gh.publish_branch("main", OLD)
        self.assertFalse(self.offer("main")[0])                                 # what this is already

    def test_a_build_of_commits_github_does_not_have(self):
        self.built("main", OTHER)
        self.gh.publish(__version__, {})
        self.gh.publish_branch("main", NEW)
        self.assertEqual(self.offer("main")[0], False)
        self.assertIn("not on GitHub", selfupdate.offer("main")["why"])
        self.assertEqual(self.offer()[0], False)                                # nor the release it came after
        self.gh.publish("9.9.9", {})
        self.assertEqual(self.offer(), (True, "main ccccccc", "9.9.9", "releases"))               # a newer release, as ever

    def test_another_branch(self):
        self.built("main", OLD)
        self.gh.publish(__version__, {})
        self.gh.publish_branch("feature/x", NEW)
        self.assertEqual(self.offer("feature/x"), (True, "main aaaaaaa", "feature/x bbbbbbb", "feature/x"))
        out = selfupdate.offer("feature-x")                                     # the same tag, another branch
        self.assertEqual((out["newer"], out["latest"]), (False, ""))
        self.assertIn("no build of the branch feature-x", out["why"])
        self.gh.tags["branch-odd"] = dict(self.gh.tags["branch-feature-x"], body="Branch: odd\nCommit: 12\nVersion: 1.2.3\n")
        with self.assertRaises(selfupdate.UpdateCheckError):
            selfupdate.offer("odd")

    def test_a_branch_without_a_build(self):
        self.built("local", OLD)
        self.gh.publish(__version__, {})
        self.assertEqual(self.offer(), (False, "local aaaaaaa", __version__, "releases"))         # as before
        self.assertIn("no build of the branch local", selfupdate.offer("local")["why"])

    def test_back_to_the_releases(self):
        self.built("main", OLD)
        self.gh.compare[("v" + __version__, OLD)] = "ahead"
        for version, newer in (("9.9.9", True), (__version__, True), ("0.0.1", False)):
            self.gh.publish(version, {})
            out = selfupdate.offer("releases")
            self.assertEqual((out["newer"], out["current"], out["latest"]), (newer, "main aaaaaaa", version))
            self.assertEqual(bool(out["why"]), not newer)

    def test_a_release_takes_up_a_branch(self):
        for commit in ("", OLD):                                                # an older build says no commit
            self.built("", commit)
            self.gh.publish_branch("main", NEW)
            self.gh.compare = {(OLD, NEW): "ahead"}
            self.assertEqual(self.offer("main"), (True, __version__, "main bbbbbbb", "main"))
            self.assertEqual(self.offer("releases")[0], False)

    def test_the_branch_builds_own_files(self):
        label = selfupdate.build_label("feature/x", NEW)
        self.assertEqual(label, "feature-x-bbbbbbb")
        names = ["DeltaPatcher-1.2.3-%s-setup.exe", "DeltaPatcher-1.2.3-%s-windows-x64.zip", "deltapatcher-1.2.3-%s-cli-windows-x64.exe"]
        old = [{"name": n % "feature-x-aaaaaaa"} for n in names]                # the build before, not gone yet
        new = [{"name": n % label} for n in names]
        with mock.patch.object(selfupdate, "system", return_value=("windows", "x64")):
            for kind, i in (("setup", 0), ("zip", 1), ("cli", 2)):
                self.assertEqual(selfupdate.pick(old + new, kind, "1.2.3", label), new[i])
                self.assertIsNone(selfupdate.pick(old + new, kind, "1.2.3"))    # a release has none of them
                self.assertIsNone(selfupdate.pick(old, kind, "1.2.3", label))

    def test_the_command_downloads_a_branch_build(self):
        self.built("main", OLD)
        self.gh.publish(__version__, {})
        name = "DeltaPatcher-%s-main-bbbbbbb-setup.exe" % __version__
        self.gh.publish_branch("main", NEW, files={name: b"the branch's setup"})
        self.gh.compare = {(OLD, NEW): "ahead"}
        self.run_json(["config", "set", "update_from=main"])
        with mock.patch.object(selfupdate.tempfile, "gettempdir", return_value=self.p("tmp")):
            rc, last = self.run_json(["self-update", "--app", "setup"])
        self.assertEqual((rc, last["data"]["latest"]), (0, "main bbbbbbb"))
        self.assertEqual(os.path.basename(last["data"]["file"]), name)
        self.assertEqual(read(last["data"]["file"]), b"the branch's setup")

    def test_the_names_of_a_program(self):
        self.built("main", OLD)
        release, build = ("9.9.9",), ("9.9.9", "main-bbbbbbb", NEW)
        for name, to, want in (
                ("deltapatcher-0.3.1-cli-windows-x64.exe", release, "deltapatcher-9.9.9-cli-windows-x64.exe"),
                ("deltapatcher-0.3.1-cli-linux-x64", build, "deltapatcher-9.9.9-main-bbbbbbb-cli-linux-x64"),
                ("deltapatcher-0.3.1-main-%s-cli" % OLD[:7], build, "deltapatcher-9.9.9-main-bbbbbbb-cli"),
                ("deltapatcher-0.3.1-feature-x-%s-cli" % OLD[:7], release, "deltapatcher-9.9.9-cli"),
                ("deltapatcher-%s-cli.exe" % OLD[:7], build, "deltapatcher-bbbbbbb-cli.exe"),        # the commit alone
                ("deltapatcher-%s-cli.exe" % OLD[:7], release, "deltapatcher-9.9.9-cli.exe"),
                ("deltapatcher-0.3.1-cli (1).exe", release, "deltapatcher-9.9.9-cli (1).exe"),
                ("deltapatcher-cli.exe", release, "deltapatcher-cli.exe"),                            # none: it stays
                ("deltapatcher-cli", build, "deltapatcher-cli"),
                ("tool-10.0.3.1.exe", release, "tool-10.0.3.1.exe")):
            self.assertEqual(selfupdate.build_name(name, *to), want)
        self.assertEqual(selfupdate.own_name("deltapatcher-0.0.1-cli.exe"), "deltapatcher-%s-cli.exe" % __version__)
        self.assertEqual(selfupdate.own_name("deltapatcher-0.0.1-main-1234567-cli"),
                         "deltapatcher-%s-main-%s-cli" % (__version__, OLD[:7]))
        self.assertEqual(selfupdate.own_name("deltapatcher-cli.exe"), "deltapatcher-cli.exe")
        self.assertEqual(cli.bare_name("/opt/deltapatcher-0.3.1-cli-linux-x64"), "deltapatcher-0.3.1-cli-linux-x64")
        self.assertEqual(cli.bare_name("deltapatcher-0.3.1-cli.EXE"), "deltapatcher-0.3.1-cli")

    def program(self, name, started=None):
        """This DeltaPatcher as a built program of that name; its path."""
        path = self.p("bin", name)
        write(path, b"old program")
        for target, key, value in ((sys, "frozen", True), (sys, "executable", path), (sys, "argv", [started or path]),
                                   (selfupdate, "UPDATED", False)):
            p = mock.patch.object(target, key, value, create=True)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(backup, "program_moved")
        self.moved = p.start()
        self.addCleanup(p.stop)
        return path

    def published(self, version, label="", commit=""):
        system, arch = selfupdate.system()
        name = "deltapatcher-%s%s-cli-%s-%s" % (version, label and "-" + label, system, arch)
        files = {name + ".exe": b"new program"} if system == "windows" else {name + ".tar.gz": cli_tar(b"new program")}
        if commit:
            self.gh.publish_branch("main", commit, files=files)
        else:
            self.gh.publish(version, files)

    def update(self):
        with mock.patch.object(selfupdate.tempfile, "gettempdir", return_value=self.p("tmp")):
            rc, last = self.run_json(["self-update"])
        self.assertEqual(rc, 0, last)
        return os.path.basename(last["data"]["program"])

    def there(self):
        return sorted(os.listdir(self.p("bin")))

    def test_an_updated_program_is_named_for_its_version(self):
        path = self.program("deltapatcher-0.0.1-cli.exe")
        self.published("9.9.9")
        self.assertEqual(self.update(), "deltapatcher-9.9.9-cli.exe")
        left = ["deltapatcher-9.9.9-cli.exe.old"] if os.name == "nt" else []          # found again by the next start
        self.assertEqual(self.there(), ["deltapatcher-9.9.9-cli.exe"] + left)
        self.assertEqual(read(self.p("bin", "deltapatcher-9.9.9-cli.exe")), b"new program")
        self.moved.assert_called_once_with(path, self.p("bin", "deltapatcher-9.9.9-cli.exe"))
        self.assertTrue(selfupdate.UPDATED)

    def test_an_updated_program_is_named_for_its_commit(self):
        self.built("main", OLD)
        self.gh.compare = {(OLD, NEW): "ahead"}
        self.program("deltapatcher-%s-main-%s-cli.exe" % (__version__, OLD[:7]))
        self.gh.publish(__version__, {})
        self.published(__version__, "main-bbbbbbb", NEW)
        self.run_json(["config", "set", "update_from=main"])
        self.assertEqual(self.update(), "deltapatcher-%s-main-bbbbbbb-cli.exe" % __version__)

    def test_a_program_that_keeps_its_name(self):
        self.published("9.9.9")
        self.program("deltapatcher-cli.exe")                                           # no version in it
        self.assertEqual(self.update(), "deltapatcher-cli.exe")
        self.assertEqual(read(self.p("bin", "deltapatcher-cli.exe")), b"new program")

    def test_a_program_started_by_a_link_keeps_its_name(self):
        self.published("9.9.9")
        self.program("deltapatcher-0.0.1-cli.exe", started="/usr/local/bin/deltapatcher")
        self.assertEqual(self.update(), "deltapatcher-0.0.1-cli.exe")
        self.assertEqual(read(self.p("bin", "deltapatcher-0.0.1-cli.exe")), b"new program")

    def test_a_name_that_is_taken_or_scheduled_stays(self):
        self.published("9.9.9")
        self.program("deltapatcher-0.0.1-cli.exe")
        write(self.p("bin", "deltapatcher-9.9.9-cli.exe"), b"someone's own")
        self.assertEqual(self.update(), "deltapatcher-0.0.1-cli.exe")                  # updated all the same
        self.assertEqual(read(self.p("bin", "deltapatcher-0.0.1-cli.exe")), b"new program")
        self.assertEqual(read(self.p("bin", "deltapatcher-9.9.9-cli.exe")), b"someone's own")
        os.remove(self.p("bin", "deltapatcher-9.9.9-cli.exe"))
        self.moved.side_effect = backup.BackupError("no", "schedule-failed")
        self.assertEqual(self.update(), "deltapatcher-0.0.1-cli.exe")
        self.assertNotIn("deltapatcher-9.9.9-cli.exe", self.there())

    def test_a_name_an_older_version_kept_is_put_right(self):
        mine = "deltapatcher-%s-cli.exe" % __version__
        self.program("deltapatcher-0.0.1-cli.exe")
        cli.settle_name()                                                                # a script runs it: left alone
        self.assertEqual(self.there(), ["deltapatcher-0.0.1-cli.exe"])
        tty = mock.Mock(isatty=lambda: True)
        with mock.patch.object(sys, "stdin", tty), mock.patch.object(sys, "stdout", tty), mock.patch.object(cli, "say"):
            selfupdate.UPDATED = True                                                    # the old program, still running
            cli.settle_name()
            self.assertEqual(self.there(), ["deltapatcher-0.0.1-cli.exe"])
            selfupdate.UPDATED = False
            cli.settle_name()
        self.assertEqual(self.there(), [mine])

    def test_only_a_built_program_reads_its_stamp(self):
        stamp = mock.Mock(BRANCH="main", COMMIT=OLD)
        with mock.patch.dict(sys.modules, {"deltapatcher._build": stamp}), \
                mock.patch("deltapatcher._build", stamp, create=True):
            self.assertEqual(selfupdate._stamp(), ("", ""))
            with mock.patch.object(sys, "frozen", True, create=True):
                self.assertEqual(selfupdate._stamp(), ("main", OLD))
                stamp.BRANCH = "no branch at all"
                self.assertEqual(selfupdate._stamp(), ("", OLD))
                stamp.COMMIT = "1234"
                self.assertEqual(selfupdate._stamp(), ("", ""))

    def run_json(self, argv):
        out = io.StringIO()
        real = sys.stdout
        sys.stdout = out
        try:
            rc = cli.main(["--json", "--no-log"] + argv)
        finally:
            sys.stdout = real
        return rc, [json.loads(x) for x in out.getvalue().splitlines() if x.strip()][-1]

    def test_the_command(self):
        rc, last = self.run_json(["self-update", "--check"])
        self.assertEqual((rc, last["data"]["newer"]), (0, False))              # nothing published
        self.gh.publish(__version__, {})
        rc, last = self.run_json(["self-update", "--check"])
        self.assertEqual((rc, last["data"]["newer"]), (0, False))              # the same version
        self.gh.publish("9.9.9", {})
        rc, last = self.run_json(["self-update", "--check"])
        self.assertEqual((rc, last["data"]["newer"], last["data"]["latest"]), (2, True, "9.9.9"))
        rc, last = self.run_json(["self-update"])                              # from source: not replaced
        self.assertEqual((rc, last["code"]), (1, "from-source"))
        rc, last = self.run_json(["self-update", "--app", "dmg"])              # no such file in the release
        self.assertEqual((rc, last["code"]), (1, "no-asset"))


@unittest.skipUnless(sourcecopy.shutil.which("git"), "git is not installed")
class SourceCopy(TempCase):
    """A DeltaPatcher run from a git clone, following a branch of its origin."""

    def setUp(self):
        TempCase.setUp(self)
        self.maker, self.clone = self.p("maker"), self.p("clone")
        os.makedirs(self.maker)
        self.git(self.maker, "init", "-q", "-b", "main")
        self.commit(self.maker, "one.txt", "1")
        self.git(self.p(), "clone", "-q", self.maker, self.clone)
        p = mock.patch.object(sourcecopy, "ROOT", self.clone)
        p.start()
        self.addCleanup(p.stop)

    def git(self, folder, *args):
        env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        return subprocess.run(["git", "-C", folder, "-c", "user.name=Test", "-c", "user.email=test@example.com",
                               "-c", "core.autocrlf=false"] + list(args),
                              check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env).stdout.decode().strip()

    def commit(self, folder, name, text):
        write(os.path.join(folder, name), text)
        self.git(folder, "add", "-A")
        self.git(folder, "commit", "-q", "-m", name)
        return self.git(folder, "rev-parse", "HEAD")

    def refused(self, words, branch="main"):
        before = self.git(self.clone, "rev-parse", "HEAD"), self.git(self.clone, "status", "--porcelain")
        with self.assertRaises(sourcecopy.SourceCopyError) as e:
            sourcecopy.update(branch)
        self.assertIn(words, str(e.exception))
        self.assertEqual((self.git(self.clone, "rev-parse", "HEAD"), self.git(self.clone, "status", "--porcelain")), before)

    def test_only_when_a_branch_is_chosen(self):
        self.assertEqual(sourcecopy.root(), self.clone)
        with mock.patch.object(selfupdate, "latest", return_value=None) as asked:
            for chosen in ("", "releases"):
                self.assertFalse(selfupdate.offer(chosen)["source"])
            self.assertEqual(asked.call_count, 2)
            self.assertTrue(selfupdate.offer("main")["source"])
            self.assertEqual(asked.call_count, 2)
        with mock.patch.object(sys, "frozen", True, create=True):
            self.assertEqual(sourcecopy.root(), "")

    def test_moved_forward(self):
        self.assertFalse(sourcecopy.offer("main")["newer"])
        write(os.path.join(self.clone, "mine.txt"), "not tracked: in nobody's way")
        self.commit(self.maker, "requirements.txt", "x")
        new = self.commit(self.maker, "two.txt", "2")
        out = selfupdate.offer("main")
        self.assertEqual((out["newer"], out["latest"], out["from"]), (True, "main " + new[:7], "main"))
        done = sourcecopy.update("main")
        self.assertEqual(self.git(self.clone, "rev-parse", "HEAD"), new)
        self.assertEqual(done["current"], "main " + new[:7])
        self.assertEqual(len(done["then"]), 1)                                  # its packages changed
        self.assertFalse(sourcecopy.offer("main")["newer"])

    def test_nothing_is_changed_when_something_is_in_the_way(self):
        self.commit(self.maker, "two.txt", "2")
        write(os.path.join(self.clone, "one.txt"), "edited here")
        self.refused("changed files")
        self.git(self.clone, "checkout", "-q", "--", "one.txt")
        self.git(self.clone, "switch", "-q", "-c", "mine")
        self.refused("has the branch mine checked out")
        self.git(self.clone, "checkout", "-q", "--detach")                      # as a submodule is
        self.refused("no branch checked out")
        self.git(self.clone, "switch", "-q", "main")
        self.commit(self.clone, "three.txt", "3")                               # both went on: git would have to merge
        self.assertTrue(sourcecopy.offer("main")["newer"])
        self.refused("could not move forward")

    def test_commits_of_its_own_are_not_behind(self):
        self.commit(self.clone, "three.txt", "3")
        self.assertFalse(sourcecopy.offer("main")["newer"])

    def test_a_branch_origin_does_not_have(self):
        out = sourcecopy.offer("nowhere")
        self.assertEqual((out["newer"], out["why"]), (False, "origin has no branch nowhere"))

    def test_a_password_in_an_address_is_never_said(self):
        self.git(self.clone, "remote", "set-url", "origin", "http://someone:hunter2@127.0.0.1:9/x.git")
        with self.assertRaises(sourcecopy.SourceCopyError) as e:
            sourcecopy.offer("main")
        self.assertNotIn("hunter2", str(e.exception))
        self.assertIsNone(selfupdate.cached_check(self.p("cfg"), update_from="main"))            # and a notice stops nothing


if __name__ == "__main__":
    unittest.main()
