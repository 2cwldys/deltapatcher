"""ClamAV as DeltaPatcher fetches it (clamav.py). Its build, its download and its programs are stand-ins."""

import contextlib
import hashlib
import io
import os
import re
import shutil
import subprocess
import sys
import tarfile
import time
import unittest
import zipfile
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from helpers import TempCase, read, write  # noqa: E402

from deltapatcher import clamav, cli, client, filecheck, publish  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def built(extra=()):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name in ("clamscan.exe", "freshclam.exe", "libclamav.dll", "libclamav.pdb", "clamd.exe", "COPYING.txt",
                     "certs/clamav.crt", "COPYING/COPYING.zlib", "UserManual/a.html", *extra):
            z.writestr("clamav-x/" + name, name)
    return out.getvalue()


@unittest.skipUnless(os.name == "nt", "the Windows build")
class Fetched(TempCase):
    def setUp(self):
        super().setUp()
        self.data, self.runs, self.log = built(), [], []
        self.fails, self.starts = b"", True
        for what, value in (("build", lambda: ("clamav-x.zip", len(self.data), hashlib.sha256(self.data).hexdigest())),
                            ("system_one", lambda name="clamscan": "")):
            p = mock.patch.object(clamav, what, value)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(clamav.selfupdate.urllib.request, "urlopen", side_effect=lambda *a, **kw: Answer(self.data))
        self.asked = p.start()
        self.addCleanup(p.stop)
        p = mock.patch.object(clamav.subprocess, "run", side_effect=self.freshclam)
        p.start()
        self.addCleanup(p.stop)

    def freshclam(self, argv, **kw):
        if "--version" in argv:
            return subprocess.CompletedProcess(argv, 0 if self.starts else 1, b"needs a newer system")
        self.runs.append(argv)
        if self.fails:
            return subprocess.CompletedProcess(argv, 1, self.fails)
        for name in ("main.cvd", "daily.cld"):
            write(os.path.join(clamav.signatures(), name), "x")
        return subprocess.CompletedProcess(argv, 0, b"")

    def install(self):
        return clamav.install(self.log.append)

    def test_only_what_scans_is_kept(self):
        self.assertEqual(clamav.command(), [])
        self.assertTrue(self.install()["installed"])
        here = os.path.join(clamav.folder(), clamav.VERSION)
        kept = sorted(os.path.relpath(os.path.join(d, f), here).replace("\\", "/") for d, _s, fs in os.walk(here) for f in fs)
        self.assertEqual(kept, ["COPYING.txt", "COPYING/COPYING.zlib", "certs/clamav.crt", "clamscan.exe", "freshclam.exe",
                                "libclamav.dll"])
        self.assertEqual(clamav.command()[0], os.path.join(here, "clamscan.exe"))
        self.assertIn("GNU GPL version 2", self.log[0])
        self.install()
        self.assertEqual((self.asked.call_count, len(self.runs)), (1, 2))       # again: only the signatures
        self.assertTrue(clamav.remove())
        self.assertFalse(clamav.remove())
        self.assertEqual(clamav.command(), [])

    def test_another_file_than_the_pinned_one_is_not_used(self):
        good = self.data
        with mock.patch.object(clamav, "build", lambda: ("clamav-x.zip", len(good), hashlib.sha256(b"other").hexdigest())):
            with self.assertRaises(clamav.ClamAVError):
                self.install()
        self.assertEqual((clamav.own(), self.runs, os.listdir(clamav.folder())), ("", [], []))

    def test_a_build_that_does_not_run_goes_again(self):
        self.starts = False
        with self.assertRaises(clamav.ClamAVError) as e:
            self.install()
        self.assertIn("needs a newer system", str(e.exception))
        self.assertEqual(clamav.own(), "")

    def test_nothing_is_unpacked_outside(self):
        self.data = built(("../evil.dll", "certs/../../evil.crt", "certs\\..\\evil.dll", "C:evil.dll"))
        self.install()
        names = [f for _d, _s, fs in os.walk(self.tmp) for f in fs]
        self.assertFalse([n for n in names if "evil" in n])

    def test_what_a_fetch_that_was_cut_off_left_goes(self):
        cut, running = (os.path.join(clamav.folder(), n) for n in ("fetch-cut", "fetch-running"))
        for d in (cut, running):
            write(os.path.join(d, "clamav.zip.part"), "x")
        os.utime(cut, (time.time() - 7200,) * 2)
        self.install()
        self.assertEqual((os.path.isdir(cut), os.path.isdir(running)), (False, True))

    def test_an_older_version_goes_when_the_new_one_is_ready(self):
        old = os.path.join(clamav.folder(), "1.0.0")
        write(os.path.join(old, "clamscan.exe"), "old")
        self.fails = b"ERROR: no connection"
        with self.assertRaises(clamav.ClamAVError):
            self.install()
        self.assertTrue(os.path.isdir(old))
        self.fails = b""
        self.assertEqual(self.install()["version"], clamav.VERSION)
        self.assertFalse(os.path.isdir(old))

    def test_a_terminal_says_and_fetches_a_newer_version(self):
        old = os.path.join(clamav.folder(), "1.0.0")

        def run(*argv, answer=None):
            write(os.path.join(old, "clamscan.exe"), "old")
            shutil.rmtree(os.path.join(clamav.folder(), clamav.VERSION), ignore_errors=True)
            out, asked = io.StringIO(), []
            with mock.patch.object(cli, "interactive", lambda: answer is not None), contextlib.redirect_stdout(out), \
                    contextlib.redirect_stderr(io.StringIO()), \
                    mock.patch("builtins.input", lambda q: asked.append(q) or answer):
                self.assertEqual(cli.main(["--no-log", "clamav", *argv]), 0)
            return out.getvalue(), asked, os.path.basename(clamav.own())

        text, asked, now = run()                                                # a script is told, never asked
        self.assertIn(clamav.VERSION + " is out", text)
        self.assertEqual((asked, now), ([], "1.0.0"))
        text, asked, now = run(answer="n")
        self.assertIn("ClamAV 1.0.0 is here, and %s is out." % clamav.VERSION, asked[0])
        self.assertEqual(now, "1.0.0")
        self.assertEqual(run(answer="")[2], clamav.VERSION)
        for uses, says in ({}, True), ({"clamav": "no"}, False), ({"check_files": False}, False):
            run()
            with mock.patch.object(cli, "say") as said, mock.patch.object(cli.sys, "stdout", mock.Mock(isatty=lambda: True)), \
                    mock.patch.object(cli.selfupdate, "cached_check", lambda *a, **kw: None):
                cli.update_notice(dict(cli.config.load(), **uses))
            self.assertEqual(any("ClamAV %s is out (you have 1.0.0)" % clamav.VERSION in c.args[0] for c in said.mock_calls), says)
        text, asked, now = run("update")
        self.assertEqual((asked, now, os.path.isdir(old)), ([], clamav.VERSION, False))

    def test_signatures_are_renewed_once_a_day(self):
        self.install()
        renewed = os.path.join(clamav.signatures(), "renewed")
        clamav.keep_fresh(self.log.append)
        self.assertEqual(len(self.runs), 1)
        os.utime(renewed, (1, time.time() - 2 * clamav.FRESH))
        self.fails = b"WARNING: slow\r\nERROR: Can't download daily.cvd\n"
        clamav.keep_fresh(self.log.append)
        clamav.keep_fresh(self.log.append)                                      # and not again at once after a failure
        self.assertEqual(len(self.runs), 2)
        self.assertIn("Can't download daily.cvd", self.log[-1])
        self.assertTrue(clamav.command())
        os.remove(os.path.join(clamav.signatures(), "tried"))
        self.fails = b""
        clamav.keep_fresh(self.log.append)
        self.assertGreater(clamav.signed(), time.time() - 60)


class Linux(TempCase):
    def test_the_package(self):
        inner = io.BytesIO()
        with tarfile.open(fileobj=inner, mode="w:gz") as t:
            for name in ("bin/clamscan", "bin/freshclam", "bin/sigtool", "lib/libclamav.so.12.1.0", "etc/certs/clamav.crt",
                         "etc/clamd.conf.sample", "lib/../../../evil.so.1"):
                i = tarfile.TarInfo("./usr/local/" + name)
                i.size = 4
                t.addfile(i, io.BytesIO(b"data"))
            for name, to in (("libclamav.so.12", "libclamav.so.12.1.0"), ("libclamav.so", "libclamav.so.12"),
                             ("libbad.so.1", "../../../etc/passwd")):
                i = tarfile.TarInfo("./usr/local/lib/" + name)
                i.type, i.linkname = tarfile.SYMTYPE, to
                t.addfile(i)
        body = b"".join(b"%-16s%-12d%-6d%-6d%-8s%-10d`\n" % (n, 0, 0, 0, b"100644", len(d)) + d + b"\n" * (len(d) % 2)
                        for n, d in ((b"debian-binary", b"2.0\n"), (b"control.tar.gz", b"odd"), (b"data.tar.gz", inner.getvalue())))
        write(self.p("c.deb"), b"!<arch>\n" + body)
        with mock.patch.object(clamav, "PROGRAMS", ("clamscan", "freshclam")):
            clamav.unpack(self.p("c.deb"), self.p("out"))
            self.assertEqual(sorted(os.path.relpath(os.path.join(d, f), self.tmp).replace("\\", "/") for d, _s, fs in
                                    os.walk(self.p("out")) for f in fs),
                             ["out/certs/clamav.crt", "out/clamscan", "out/freshclam", "out/libclamav.so.12"])
            write(self.p("d.deb"), b"!<arch>\n")
            with self.assertRaises(clamav.ClamAVError):
                clamav.unpack(self.p("d.deb"), self.p("out2"))


    def test_each_clamav_runs_with_its_own_things(self):
        ours, system = self.p("clamav", clamav.VERSION), self.p("usr", "clamscan")
        write(os.path.join(ours, "clamscan"), "x")
        write(system, "x")
        with mock.patch.object(clamav, "folder", lambda: self.p("clamav")), mock.patch.object(clamav, "exe", lambda name: name), \
                mock.patch.object(clamav.shutil, "which", lambda name: system), mock.patch.object(clamav.sys, "platform", "linux"), \
                mock.patch.dict(os.environ):
            for name in ("CVD_CERTS_DIR", "LD_LIBRARY_PATH"):
                os.environ.pop(name, None)
            self.assertEqual(clamav.command(), [system])                        # ours has no signatures yet
            env = clamav.environment(clamav.command())
            self.assertFalse({"CVD_CERTS_DIR", "LD_LIBRARY_PATH"} & set(env))
            env = clamav.environment(clamav.program("clamscan"))
            self.assertEqual((env["CVD_CERTS_DIR"], env["LD_LIBRARY_PATH"]), (os.path.join(ours, "certs"), ours))


class Mac(TempCase):
    def test_only_a_terminal_starts_the_installer(self):
        with mock.patch.object(clamav, "on_mac", lambda: True), mock.patch.object(clamav, "system_one", lambda name="clamscan": ""), \
                mock.patch.object(clamav.selfupdate, "download") as fetched:
            self.assertFalse(clamav.status()["can_install"])
            with self.assertRaises(clamav.ClamAVError) as e:
                clamav.install(lambda s: None)
        self.assertIn("brew install clamav", str(e.exception))
        self.assertFalse(fetched.called)


class Answer(io.BytesIO):
    headers = {}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass


class Found(TempCase):
    """What ClamAV finds stops both ends: the publisher's release, and the player's update by the player's own scan."""

    def test_both_ends(self):
        write(self.p("src", "a.txt"), "good")
        write(self.p("src", "b.txt"), "bad")
        bad = hashlib.sha256(b"bad").hexdigest()
        with mock.patch.object(clamav, "command", lambda: ["clamscan"]), mock.patch.object(clamav, "keep_fresh", lambda log: None), \
                mock.patch.object(filecheck, "scan", lambda program, files, cancel: {f: "Test.Thing" for f in files if bad in f}):
            with self.assertRaises(publish.PublishError) as e:
                publish.publish(self.p("src"), self.p("store"), check=filecheck.Check())
            self.assertIn("b.txt (ClamAV: Test.Thing)", str(e.exception))
            self.assertFalse(os.path.exists(self.p("store", "manifest.json")))
            publish.publish(self.p("src"), self.p("store"))                     # a publisher who does not look
            with self.assertRaises(client.UpdateError) as e:
                client.update(self.p("store"), self.p("game"), check=filecheck.Check())
        self.assertIn("b.txt (ClamAV: Test.Thing)", str(e.exception))
        self.assertEqual([f for f in os.listdir(self.p("game")) if f != ".deltapatcher"], [])
        self.assertEqual(os.listdir(self.p("game", ".deltapatcher", "cache")), [hashlib.sha256(b"good").hexdigest()])


    def test_what_a_torrent_brought_is_looked_at_too(self):
        write(self.p("src", "a.txt"), "good")
        write(self.p("src", "b.txt"), "bad")
        bad, kept = hashlib.sha256(b"bad").hexdigest(), []
        publish.publish(self.p("src"), self.p("store"))
        case = self

        class Swarm(object):
            """An update's BitTorrent side (torrent/session.py), stood in for: it brings every file."""

            def fetch(self, src, need, cdir, progress, cancel, raw=None, signer=None):
                for sha in need:
                    write(os.path.join(cdir, sha), read(case.p("store", "blobs", sha)))

            def needs_keep(self, raw):
                return True

            def keep(self, src, raw, sig, signer):
                kept.append(raw)

        with mock.patch.object(clamav, "command", lambda: ["clamscan"]), mock.patch.object(clamav, "keep_fresh", lambda log: None), \
                mock.patch.object(filecheck, "scan", lambda program, files, cancel: {f: "Test.Thing" for f in files if bad in f}):
            with self.assertRaises(client.UpdateError):
                client.update(self.p("store"), self.p("game"), check=filecheck.Check(), torrent=Swarm())
            self.assertEqual([f for f in os.listdir(self.p("game")) if f != ".deltapatcher"], [])
            self.assertEqual(kept, [])                                          # and nothing of it is seeded
            write(self.p("src", "b.txt"), "fine")
            publish.publish(self.p("src"), self.p("store"))
            client.update(self.p("store"), self.p("game"), check=filecheck.Check(), torrent=Swarm())
        self.assertEqual((read(self.p("game", "b.txt")), len(kept)), (b"fine", 1))


class Pinned(unittest.TestCase):
    def test_the_source_is_that_of_the_builds(self):
        for name, size, sha in clamav.BUILDS.values():
            self.assertIn(clamav.VERSION, name)
            self.assertTrue(size > 1 << 20 and re.fullmatch("[0-9a-f]{64}", sha), name)
        try:
            p = subprocess.run(["git", "-C", ROOT, "ls-files", "-s", "tools/submodules/clamav"], capture_output=True, text=True)
        except OSError:
            self.skipTest("no git")
        if p.returncode or not p.stdout:
            self.skipTest("not a clone")
        self.assertEqual(p.stdout.split()[:2], ["160000", clamav.COMMIT])
        self.assertIn(b"update = none", read(os.path.join(ROOT, ".gitmodules")))


if __name__ == "__main__":
    unittest.main()
