"""The file check (filecheck.py): what it refuses, and that a refused file is neither published nor put in place."""

import io
import os
import random
import struct
import subprocess
import sys
import threading
import unittest
import zipfile
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from helpers import TempCase, read, snapshot, write  # noqa: E402

from deltapatcher import clamav, client, config, filecheck, publish  # noqa: E402

PE = b"MZ" + bytes(58) + struct.pack("<I", 64) + b"PE\0\0" + bytes(64)


def model(**change):
    """A small, right GoldSrc model: one bone, one hitbox, one animation, one texture, one triangle. `change` puts
    other numbers at: bone_parent, seq_frames, texture_width, corner, body_base, length."""
    at = {}
    data = bytearray(244)

    def put(name, raw):
        at[name] = len(data)
        data.extend(raw)
    put("bone", struct.pack("<32s8i12f", b"root", change.get("bone_parent", -1), 0, *[-1] * 6, *[0] * 12))
    put("box", struct.pack("<2i6f", 0, 0, *[0] * 6))
    put("anim", struct.pack("<6H", 12, 0, 0, 0, 0, 0) + struct.pack("<BBh", 1, 2, 5))
    seq = bytearray(176)
    struct.pack_into("<i", seq, 56, change.get("seq_frames", 2))
    struct.pack_into("<2i", seq, 120, 1, at["anim"])
    put("seq", seq)
    put("group", bytes(104))
    put("skin", struct.pack("<2h", 0, 0))
    put("pixels", bytes(4 * 4 + 768))
    put("texture", struct.pack("<64s4i", b"skin.bmp", 0, change.get("texture_width", 4), 4, at["pixels"]))
    put("vert_bone", bytes(4))
    put("verts", bytes(3 * 12))
    put("triangles", struct.pack("<h", 3) + struct.pack("<12h", 0, 0, 0, 0, 1, 1, 0, 0, change.get("corner", 2), 2, 0, 0) +
        struct.pack("<h", 0))
    put("mesh", struct.pack("<5i", 1, at["triangles"], 0, 3, 0))
    shape = bytearray(112)
    struct.pack_into("<8i", shape, 72, 1, at["mesh"], 3, at["vert_bone"], at["verts"], 3, at["vert_bone"], at["verts"])
    put("shape", shape)
    put("part", struct.pack("<64s3i", b"body", 1, change.get("body_base", 1), at["shape"]))
    data[0:8] = b"IDST" + struct.pack("<i", 10)
    struct.pack_into("<i", data, 72, change.get("length", len(data)))
    struct.pack_into("<20i", data, 140, 1, at["bone"], 0, 0, 1, at["box"], 1, at["seq"], 1, at["group"], 1, at["texture"], 0,
                     1, 1, at["skin"], 1, at["part"], 0, 0)
    return bytes(data)


def zipped(name):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr(name, "x")
    return out.getvalue()


def level(offset=124, version=30):
    return struct.pack("<i", version) + struct.pack("<2I", offset, 10) + bytes(14 * 8) + bytes(10)


class OneFile(TempCase):
    def why(self, name, data):
        write(self.p("f"), data)
        return filecheck.problem(name, self.p("f"))

    def test_right_files_pass(self):
        for name, data in (("a.mdl", model()), ("a.bsp", level()), ("a.zip", zipped("maps/a.bsp")), ("a.wad", b"WAD3" + struct.pack("<2I", 0, 12)),
                           ("a.txt", b"MZ is how a program begins"), ("a.txt", b""), ("a.mdl", b""), ("a.zip", b"PK\x03\x04 cut"),
                           ("game.exe", PE), ("a.dll", PE), ("run", b"\x7fELF"), ("a.mdl", b"IDPO" + bytes(200)), ("a.bsp", b"VBSP" + bytes(200))):
            self.assertEqual(self.why(name, data), "", name)

    def test_a_program_is_no_picture(self):
        for name in ("skin.PNG", "a/b/step.wav", "map.bsp", "player.mdl", "read.txt", "maps.zip"):
            self.assertIn("program", self.why(name, PE), name)
        self.assertIn("program", self.why("a.ogg", b"\x7fELF" + bytes(60)))

    def test_damaged_models(self):
        for change in ({"bone_parent": 0}, {"bone_parent": 7}, {"seq_frames": 9000}, {"texture_width": 1 << 20}, {"texture_width": -4},
                       {"corner": 3}, {"corner": -1}, {"body_base": 0}, {"length": 1 << 30}, {"length": 10}):
            self.assertIn("model", self.why("a.mdl", model(**change)), change)
        self.assertIn("cut off", self.why("a.mdl", model()[:200]))

    def test_no_damage_crashes_it(self):
        rnd, good = random.Random(9), model()
        for i in range(3000):
            data = bytearray(good)
            for _ in range(rnd.randint(1, 4)):
                struct.pack_into("<i", data, rnd.randrange(8, len(data) - 4), rnd.choice((-1, 0, 1, 0x7fffffff, -0x80000000, rnd.getrandbits(31))))
            self.why("a.mdl", bytes(data[:rnd.choice((len(data), rnd.randrange(8, len(data))))]))

    def test_maps_and_textures(self):
        self.assertIn("table 0", self.why("a.bsp", level(offset=5000)))
        self.assertIn("table 0", self.why("a.bsp", level(offset=0xfffffff0, version=29)))
        self.assertIn("cut off", self.why("a.bsp", level()[:50]))
        self.assertIn("list", self.why("a.wad", b"WAD3" + struct.pack("<2I", 0x7fffffff, 12)))
        self.assertIn("entry 0", self.why("a.wad", b"WAD3" + struct.pack("<2I", 1, 12) + struct.pack("<2I", 9999, 5) + bytes(24)))

    def test_a_zip_stays_in_its_folder(self):
        for name in ("../a.txt", "maps/../../a.txt", "/etc/a", "C:/a.txt", "..\\a.txt"):
            self.assertIn("outside", self.why("a.pk3", zipped(name)), name)


class Clam(TempCase):
    """clamscan is a stand-in: `answers` is what it ends with and what it writes."""

    def look(self, setting, code=0, found=(), there=True, said=""):
        self.asked = []

        def start(argv, **kw):
            listed = [a for a in argv if a.startswith("--file-list=")][0].partition("=")[2]
            with open(listed, encoding="utf-8") as f:
                self.asked = f.read().splitlines()
            kw["stdout"].write((said + "".join("%s: Test.Thing FOUND\n" % p for p in self.asked if os.path.basename(p) in found)).encode())
            return mock.Mock(poll=lambda: code, returncode=code)
        write(self.p("a.txt"), "a")
        write(self.p("b.txt"), "b")
        self.log = []
        with mock.patch.object(clamav, "command", lambda: ["clamscan"] if there else []), \
                mock.patch.object(subprocess, "Popen", side_effect=start):
            return filecheck.Check(setting).look([("x/a.txt", self.p("a.txt")), ("x/b.txt", self.p("b.txt"))], self.log.append)

    def test_what_it_finds_is_refused(self):
        self.assertEqual(self.look("auto", 1, ("b.txt",)), [("x/b.txt", "ClamAV: Test.Thing")])
        self.assertEqual(len(self.asked), 2)
        self.assertEqual(self.look("yes"), [])

    def test_when_it_is_not_there_or_fails(self):
        self.assertEqual(self.look("auto", there=False), [])
        self.assertEqual(self.look("auto", 2, said="no database"), [])
        self.assertIn("no database", self.log[-1])
        for bad in ({"there": False}, {"code": 2}, {"code": 1}):
            with self.assertRaises(filecheck.CheckError):
                self.look("yes", **bad)
        self.assertEqual(self.look("no", 1, ("a.txt",)), [])
        self.assertEqual(self.asked, [])


class InARelease(TempCase):
    def setUp(self):
        super().setUp()
        self.src, self.store, self.game = self.p("src"), self.p("store"), self.p("game")
        write(self.p("src", "a.txt"), "one")
        write(self.p("src", "player.mdl"), model())

    def publish(self, check=True, **kw):
        return publish.publish(self.src, self.store, "Game", "1", check=filecheck.Check("no") if check else None, **kw)

    def update(self, check=True, **kw):
        return client.update(self.store, self.game, check=filecheck.Check("no") if check else None, **kw)

    def test_a_refused_file_is_not_published(self):
        self.publish()
        before = snapshot(self.store)
        write(self.p("src", "player.mdl"), model(corner=3))
        write(self.p("src", "new.txt"), "new")
        with self.assertRaises(publish.PublishError) as e:
            self.publish()
        self.assertIn("player.mdl", str(e.exception))
        self.assertIn("--no-file-check", str(e.exception))
        after = snapshot(self.store)
        for gone in (publish.HASH_CACHE,):                      # what the publish knows of the files' hashes
            before.pop(gone, None), after.pop(gone, None)
        self.assertEqual({k: v for k, v in after.items() if k in before or k.startswith("blobs/")}, before)
        with self.assertRaises(publish.PublishError):           # and not at the second try either
            self.publish()
        self.publish(check=False)

    def test_only_what_is_new_is_looked_at(self):
        write(self.p("src", "old.mdl"), model(corner=3))
        self.publish(check=False)
        write(self.p("src", "a.txt"), "two")
        self.publish()

    def test_a_stop_is_a_stop(self):
        stop = threading.Event()
        stop.set()
        with self.assertRaises(publish.PublishError) as e:
            self.publish(cancel=stop)
        self.assertEqual(str(e.exception), publish.STOPPED)

    def test_a_refused_file_is_not_put_in_place(self):
        self.publish()
        self.update()
        before = snapshot(self.game)
        write(self.p("src", "player.mdl"), model(corner=3))
        write(self.p("src", "a.txt"), "two")
        self.publish(check=False)
        with self.assertRaises(client.UpdateError) as e:
            self.update()
        self.assertIn("player.mdl", str(e.exception))
        self.assertEqual(snapshot(self.game), before)
        cache = self.p("game", ".deltapatcher", "cache")
        self.assertEqual([read(os.path.join(cache, f)) for f in os.listdir(cache)], [b"two"])
        self.update(check=False)
        self.assertEqual(read(self.p("game", "a.txt")), b"two")

    def test_the_settings(self):
        cfg = config.load()
        self.assertEqual(filecheck.of(cfg).clamav, "auto")
        self.assertIsNone(filecheck.of(cfg, off=True))
        self.assertIsNone(filecheck.of({**cfg, "check_files": False}))
        self.assertEqual(filecheck.of({**cfg, "clamav": "yes"}).clamav, "yes")


if __name__ == "__main__":
    unittest.main()
