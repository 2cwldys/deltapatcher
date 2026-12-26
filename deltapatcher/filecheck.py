"""The file check: what a release holds, looked at before it is published and before an update puts it in place.

A blob's SHA-256 says that it is the file the publisher released. This says something about the file itself:

- a file whose name says picture, sound, map, model or text and that is a program inside is refused;
- a GoldSrc model (.mdl) or a map or texture file (.bsp, .wad) of GoldSrc or Quake with a number that leads out of the
  file is refused: a game follows those numbers without asking, which is how a file made for it can take a game over;
- a zip (.zip, .pk3, .pk4 and the like) that names a file outside the folder it is unpacked into is refused;
- ClamAV, when it is installed, looks at every file (the setting clamav). It is a program of its own, which
  DeltaPatcher fetches when it is asked to (clamav.py) and does not contain.

Only the files a release adds or changes are looked at. Nothing in them is run, unpacked or repaired, and any file of
another kind passes: this cannot say that a file is safe, only that it is not one of the above. Python's standard
library only.
"""

import os
import struct
import subprocess
import tempfile
import time
import zipfile

from . import clamav as clam

NOWINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
CLAMAV = ("auto", "yes", "no")
SCAN_MOST = 2000 << 20              # ClamAV itself looks at no file of 2 GB or more
MODEL_MOST = 256 << 20              # a model is read into memory: a larger one is no model a game loads
FOUND = "ClamAV: "                  # what the reason of a file ClamAV names begins with
SHOWN = 8                           # how many refused files a message names

PICTURES = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tga", ".dds", ".webp", ".ico", ".pcx", ".tif", ".tiff")
SOUNDS = (".wav", ".mp3", ".ogg", ".flac", ".opus", ".mid", ".avi", ".mp4", ".webm", ".mkv", ".bik")
GAME_DATA = (".mdl", ".bsp", ".wad", ".spr", ".md2", ".md3", ".md5mesh", ".md5anim", ".vtf", ".vmt", ".nav", ".wpt", ".rad",
             ".pak", ".pk3", ".pk4", ".zip", ".7z", ".rar", ".gz", ".tar", ".vpk")
TEXTS = (".txt", ".cfg", ".ini", ".json", ".xml", ".csv", ".md", ".res", ".lst", ".log", ".yml", ".yaml", ".toml",
         ".map", ".vmf", ".ent", ".fgd", ".shader", ".ttf", ".otf")
DATA = frozenset(PICTURES + SOUNDS + GAME_DATA + TEXTS)
ZIPS = (".zip", ".pk3", ".pk4", ".kpf", ".ipk3", ".pkz")


class CheckError(Exception):
    """Files that were refused, or a scan that was asked for and could not be done. `files`: [(path, why)]."""

    def __init__(self, text, files=()):
        super().__init__(text)
        self.files = list(files)


class Bad(Exception):
    pass


# ---- one file -------------------------------------------------------------------------------------------------------

def is_program(f, head):
    """Whether an open file is a program of Windows, Linux or macOS."""
    if head[:4] in (b"\x7fELF", b"\xce\xfa\xed\xfe", b"\xcf\xfa\xed\xfe", b"\xfe\xed\xfa\xce", b"\xfe\xed\xfa\xcf"):
        return True
    if head[:2] == b"MZ" and len(head) >= 64:
        f.seek(struct.unpack_from("<I", head, 60)[0])
        mark = f.read(4)
        return mark == b"PE\0\0" or mark[:2] in (b"NE", b"LE", b"LX")
    return False


def problem(rel, full):
    """What is wrong with the file at `full`, released as `rel`, or ''. OSError when it cannot be read."""
    ext = os.path.splitext(rel)[1].lower()
    if ext not in DATA and ext not in ZIPS:
        return ""
    try:
        with open(full, "rb") as f:
            size = os.fstat(f.fileno()).st_size
            head = f.read(128)
            if is_program(f, head):
                return "it is a program, whatever its name says"
            if ext == ".mdl" and head[:4] == b"IDST" and head[4:8] == b"\x0a\0\0\0" and size <= MODEL_MOST:
                f.seek(0)
                Model(f.read()).follow()
            elif ext == ".bsp" and head[:4] in (b"\x1d\0\0\0", b"\x1e\0\0\0"):
                bsp(head, size)
            elif ext == ".wad" and head[:4] in (b"WAD2", b"WAD3"):
                wad(f, head, size)
            elif ext in ZIPS and head[:4] == b"PK\x03\x04":
                f.seek(0)
                archive(f)
    except Bad as e:
        return str(e)
    return ""


def bsp(head, size):
    """A map of Quake or GoldSrc: its 15 tables lie in the file."""
    if len(head) < 124:
        raise Bad("the map is cut off")
    for i in range(15):
        at, n = struct.unpack_from("<2I", head, 4 + i * 8)
        if n and at + n > size:
            raise Bad("the map is damaged: its table %d leads out of the file" % i)


def wad(f, head, size):
    count, at = struct.unpack_from("<2I", head, 4)
    if at + count * 32 > size:
        raise Bad("the texture file is damaged: its list leads out of the file")
    f.seek(at)
    for i, (pos, n) in enumerate(struct.iter_unpack("<2I24x", f.read(count * 32))):
        if pos + n > size:
            raise Bad("the texture file is damaged: its entry %d leads out of the file" % i)


def archive(f):
    """No file of a zip goes outside the folder it is unpacked into. A zip that cannot be read is no concern here."""
    try:
        names = zipfile.ZipFile(f).namelist()
    except (zipfile.BadZipFile, ValueError, OSError, struct.error, NotImplementedError, UnicodeDecodeError):
        return
    for name in names:
        parts = name.replace("\\", "/").split("/")
        if ".." in parts or parts[0] == "" and len(parts) > 1 or parts[0][1:2] == ":":
            raise Bad("a file in the archive goes outside its folder: %s" % ascii(name[:120]))


class Model:
    """A GoldSrc studio model, followed to its ends as a game follows it: every table and index, the animations and
    the triangle lists."""

    HEADER, SEQUENCE, SHAPE, STEPS = 244, 176, 112, 40000000

    def __init__(self, data):
        if len(data) < self.HEADER:
            raise Bad("the model is cut off")
        self.data, self.steps = data, 0
        self.length = struct.unpack_from("<i", data, 72)[0]
        if not self.HEADER <= self.length <= len(data):
            raise Bad("the model is damaged: it says it has %d bytes and has %d" % (self.length, len(data)))

    def table(self, at, count, size, what):
        """The places of `count` things of `size` bytes from `at`, all of them inside the file."""
        if count < 0 or count and not (0 < at and at + count * size <= self.length):
            raise Bad("the model is damaged: its %s lead out of the file" % what)
        return range(at, at + count * size, size) if count else ()

    def among(self, value, count, what, none=False):
        if not (0 <= value < count or none and value == -1):
            raise Bad("the model is damaged: %s %d does not exist" % (what, value))

    def follow(self):
        try:
            self._follow()
        except (struct.error, IndexError, OverflowError):
            raise Bad("the model is damaged: its tables do not fit together")

    def _follow(self):
        d = self.data
        get = lambda at, n=1: struct.unpack_from("<%di" % n, d, at)         # noqa: E731
        (bones, bone_at, ctrls, ctrl_at, boxes, box_at, seqs, seq_at, groups, group_at, texs, tex_at, _, refs, fams,
         skin_at, parts, part_at, atts, att_at) = get(140, 20)
        if bones > 128 or boxes > 128 or atts > 64:
            raise Bad("the model has more bones, hitboxes or attachments than a game has room for")
        for i, at in enumerate(self.table(bone_at, bones, 112, "bones")):
            if not -1 <= get(at + 32)[0] < i:
                raise Bad("the model is damaged: bone %d hangs on one that does not come before it" % i)
            for n in get(at + 40, 6):
                self.among(n, ctrls, "bone controller", none=True)
        for at in self.table(ctrl_at, ctrls, 24, "bone controllers"):
            self.among(get(at)[0], bones, "bone", none=True)
        for at in self.table(box_at, boxes, 32, "hitboxes"):
            self.among(get(at)[0], bones, "bone")
        for at in self.table(att_at, atts, 88, "attachments"):
            self.among(get(at + 36)[0], bones, "bone")
        self.table(group_at, groups, 104, "sequence groups")
        for i, at in enumerate(self.table(tex_at, texs, 80, "textures")):
            w, h, pixels = get(at + 68, 3)
            if w < 0 or h < 0:
                raise Bad("the model is damaged: texture %d is %d x %d" % (i, w, h))
            self.table(pixels, 1, w * h + 768, "textures")
        if texs:
            if fams < 0 or refs < 0:
                raise Bad("the model is damaged: its skins do not fit together")
            self.table(skin_at, fams * refs, 2, "skins")
            for (n,) in struct.iter_unpack("<h", d[skin_at:skin_at + fams * refs * 2]):
                self.among(n, texs, "texture")
        self.sequences(self.table(seq_at, seqs, self.SEQUENCE, "animations"), bones, get)
        for at in self.table(part_at, parts, 76, "body parts"):
            models, base, model_at = get(at + 64, 3)
            if models < 1 or base < 1:                          # a game divides by both
                raise Bad("the model is damaged: a body part is empty")
            for m in self.table(model_at, models, self.SHAPE, "shapes"):
                self.shape(m, bones, refs if texs else None, get)

    def sequences(self, places, bones, get):
        seen = set()
        for at in places:
            events, event_at, frames, pivots, pivot_at = get(at + 48, 5)
            blends, anim_at = get(at + 120, 2)
            self.table(event_at, events, 76, "events")
            self.table(pivot_at, pivots, 20, "pivots")
            if get(at + 156)[0]:
                continue                                        # its frames are in another file (name01.mdl)
            for base in self.table(anim_at, blends * bones, 12, "animations"):
                for offset in struct.unpack_from("<6H", self.data, base):
                    if offset and (base + offset, frames) not in seen:
                        seen.add((base + offset, frames))
                        self.channel(base + offset, frames)

    def channel(self, at, frames):
        left = max(frames, 1)
        while left > 0:
            if at + 2 > self.length:
                raise Bad("the model is damaged: an animation leads out of the file")
            valid, total = self.data[at], self.data[at + 1]
            at += 2 + 2 * valid
            if at > self.length or not total:
                raise Bad("the model is damaged: an animation leads out of the file")
            left -= total
            self.step(1)

    def shape(self, at, bones, refs, get):
        meshes, mesh_at, verts, vert_bone, vert_at, norms, norm_bone, norm_at = get(at + 72, 8)
        for count, bone_at, where in ((verts, vert_bone, vert_at), (norms, norm_bone, norm_at)):
            self.table(bone_at, count, 1, "points")
            self.table(where, count, 12, "points")
            if count:
                self.among(max(self.data[bone_at:bone_at + count]), bones, "bone")
        for m in self.table(mesh_at, meshes, 20, "meshes"):
            _, tri_at, ref = get(m, 3)
            if refs is not None:
                self.among(ref, refs, "skin")
            self.triangles(tri_at, verts, norms)

    def triangles(self, at, verts, norms):
        while True:
            if at <= 0 or at + 2 > self.length:
                raise Bad("the model is damaged: its triangles lead out of the file")
            n = abs(struct.unpack_from("<h", self.data, at)[0])
            at += 2
            if not n:
                return
            if at + n * 8 > self.length:
                raise Bad("the model is damaged: its triangles lead out of the file")
            row = struct.unpack_from("<%dh" % (n * 4), self.data, at)
            at += n * 8
            if min(row[0::4]) < 0 or max(row[0::4]) >= verts or min(row[1::4]) < 0 or max(row[1::4]) >= norms:
                raise Bad("the model is damaged: a triangle has a corner that does not exist")
            self.step(n)

    def step(self, n):
        self.steps += n
        if self.steps > self.STEPS:
            raise Bad("the model takes too long to read")


# ---- ClamAV ---------------------------------------------------------------------------------------------------------

def scan(program, files, cancel=None):
    """program: clamav.command(). {file: the name ClamAV gives what it found in it}. CheckError when it could
    not look at all of them, or when `cancel` was set."""
    with tempfile.TemporaryDirectory(prefix="deltapatcher-scan-") as tmp:
        listed, said = os.path.join(tmp, "files.txt"), os.path.join(tmp, "said.txt")
        with open(listed, "w", encoding="utf-8", newline="\n") as f:
            f.write("".join(p + "\n" for p in files))
        with open(said, "wb") as out:
            try:
                p = subprocess.Popen([*program, "--no-summary", "--infected", "--stdout", "--max-filesize=2000M",
                                      "--max-scansize=2000M", "--file-list=" + listed],
                                     stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, creationflags=NOWINDOW,
                                     env=clam.environment(program))
            except OSError as e:
                raise CheckError("ClamAV did not start: %s" % (e.strerror or e))
            try:
                while p.poll() is None:
                    if cancel is not None and cancel.is_set():
                        raise CheckError("stopped")
                    time.sleep(0.1)
            finally:
                if p.poll() is None:
                    p.kill()
                    p.wait()
        with open(said, "r", encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
    found, known = {}, set(files)
    for line in lines:
        path, _, name = line.rpartition(": ")
        if name.endswith(" FOUND") and path in known:
            found[path] = name[:-len(" FOUND")]
    # 0: nothing found, 1: something found, anything else: it did not do its work
    if p.returncode not in (0, 1) or bool(found) != (p.returncode == 1):
        raise CheckError("ClamAV could not look at the files: %s"
                         % (" ".join(x for x in lines if x.strip())[:300] or "it ended with %d" % p.returncode))
    return found


# ---- a release ------------------------------------------------------------------------------------------------------

def uses_clamav(cfg):
    """Whether the settings let ClamAV look at files, when it is there; a project may still leave it out."""
    return bool(cfg.get("check_files", True)) and cfg.get("clamav") != "no"


class Check:
    """How files are looked at: `clamav` auto (when it is installed), yes (always: without it nothing passes) or no."""

    def __init__(self, clamav="auto"):
        self.clamav = clamav if clamav in CLAMAV else "auto"

    def look(self, items, log, cancel=None):
        """[(path, why)] of the files that are refused. items: [(path in the release, the file)]. CheckError when
        ClamAV must look and cannot, or on a stop."""
        bad = {}
        for rel, full in items:
            if cancel is not None and cancel.is_set():
                raise CheckError("stopped")
            why = problem(rel, full)
            if why:
                bad[rel] = why
        if self.clamav != "no" and items:
            self._scan([(r, f) for r, f in items if r not in bad], bad, log, cancel)
        return sorted(bad.items())

    def _scan(self, items, bad, log, cancel):
        program = clam.command()
        if not program:
            if self.clamav == "yes":
                raise CheckError("ClamAV is not installed, and the setting clamav = yes wants every file looked at by it. "
                                 "Get it with %s" % clam.how_to())
            return
        big = [r for r, f in items if os.path.getsize(f) >= SCAN_MOST]
        if big:
            log("Warning: ClamAV looks at no file of 2 GB or more: %s" % shown([(r, "") for r in big]))
        paths = {}
        for rel, full in items:
            if rel not in big:
                paths.setdefault(os.path.abspath(full), []).append(rel)
        if not paths:
            return
        clam.keep_fresh(log)
        log("ClamAV looks at %d file%s" % (len(paths), "" if len(paths) == 1 else "s"))
        try:
            found = scan(program, sorted(paths), cancel)
        except CheckError as e:
            if self.clamav == "yes" or cancel is not None and cancel.is_set():
                raise
            log("Warning: %s. Going on without it (clamav = yes would stop here)" % e)
            return
        for full, name in found.items():
            for rel in paths[full]:
                bad[rel] = FOUND + name


def shown(files):
    """Refused files as a message names them: the first few, each with why."""
    text = "; ".join(("%s (%s)" % (rel, why)) if why else rel for rel, why in files[:SHOWN])
    return text + ("; and %d more" % (len(files) - SHOWN) if len(files) > SHOWN else "")


def way_out(files):
    """What a person who knows that these refused files are right can do: no more than it takes."""
    if all(why.startswith(FOUND) for _rel, why in files):
        return ("If you trust where they come from, turn ClamAV off for this project (the setting project_clamav = no): "
                "the other checks stay on")
    return ("If you know the files are right, --no-file-check goes on without this check once, and the setting "
            "check_files = no turns it off")


def of(cfg, off=False):
    """The Check a project's settings ask for (check_files, clamav, project_clamav), or None."""
    if off or not cfg.get("check_files", True):
        return None
    return Check(str(cfg.get("clamav") or "auto") if cfg.get("project_clamav", True) else "no")
