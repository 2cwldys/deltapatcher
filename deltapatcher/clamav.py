"""ClamAV for the file check (filecheck.py): fetched when a person asks for it, kept up to date, removed again.

ClamAV (https://www.clamav.net, GPL version 2) is a program of its own. DeltaPatcher does not contain it and does not
give it out: `install` downloads its makers' own build from their releases on GitHub, checks it against the SHA-256
below, and keeps the part that scans in the folder clamav beside the settings (Windows and Linux, no administrator
needed). The macOS build runs only from /usr/local/clamav, where its makers' installer puts it: `install` in a terminal
starts that installer, and macOS asks for the password. Its source at this very version is the submodule
tools/submodules/clamav; tools/clamav_pin.py moves both together.

A ClamAV the system has already is used as it is. The signatures `install` fetches are DeltaPatcher's own copy, so they
need no service and no administrator either.
"""

import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import zipfile

from . import config, selfupdate

NOWINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0

# written by tools/clamav_pin.py: the release, its commit (the submodule's), and its builds: name, bytes, SHA-256
VERSION = "1.5.5"
COMMIT = "fef3d620025bbf4342535157fe553bd37c5fa801"
BUILDS = {
    "windows-x64": ("clamav-1.5.5.win.x64.zip", 225800047,
        "90169f5e551010bfbd0208b50d9b2fa8988ef396cccbd46b0cc8cae03e22a4a4"),
    "windows-arm64": ("clamav-1.5.5.win.arm64.zip", 202359162,
        "e930d55a682128f44d0330b847503323c2174bebee1a18caf394a163d86c9003"),
    "linux-x64": ("clamav-1.5.5.linux.x86_64.deb", 107577342,
        "fff17fb1f8917d1ea1308c9736dabe376077458aba000a5dadcce7193a8c538c"),
    "linux-arm64": ("clamav-1.5.5.linux.aarch64.deb", 110267244,
        "3df976260dd631936f945c7b92e32bf530f43dab05a8a469b3a8cbb5d83b6100"),
    "macos-x64": ("clamav-1.5.5.macos.universal.pkg", 153556707,
        "b69eecbfc4eba394d7ee44b07abe9d0215801c14819465876b6e5c739205fb51"),
    "macos-arm64": ("clamav-1.5.5.macos.universal.pkg", 153556707,
        "b69eecbfc4eba394d7ee44b07abe9d0215801c14819465876b6e5c739205fb51"),
}
ADDRESS = "https://github.com/Cisco-Talos/clamav/releases/download/clamav-%s/%s"
MAC = "/usr/local/clamav/bin"                   # where the macOS installer puts the programs

SIGNATURES = "signatures"
MOST_FILE, MOST_ALL = 200 << 20, 400 << 20      # what one file, and all that is kept of a build, may take unpacked
SIGNATURE_BYTES = 110 << 20                     # about what they add to the download
FRESH = 24 * 3600                               # signatures older than this are renewed before a scan
AGAIN = 3600                                    # after a try that failed, the next one waits this long
SETTINGS = "DatabaseMirror database.clamav.net\nConnectTimeout 20\nReceiveTimeout 120\n"


class ClamAVError(Exception):
    pass


def folder():
    return os.path.join(os.path.dirname(config.path()), "clamav")


def exe(name):
    return name + (".exe" if os.name == "nt" else "")


def on_mac():
    return sys.platform == "darwin"


def build():
    """This system's build (name, bytes, SHA-256), or None."""
    return BUILDS.get("-".join(selfupdate.system()))


# ---- what is here ---------------------------------------------------------------------------------------------------

def own():
    """The folder of the ClamAV DeltaPatcher unpacked here, or ''. This version's first, else an older one."""
    base = folder()
    try:
        names = sorted((n for n in os.listdir(base) if re.fullmatch(r"\d+\.\d+\.\d+", n)),
                       key=lambda n: (n == VERSION, [int(x) for x in n.split(".")]), reverse=True)
    except OSError:
        return ""
    for n in names:
        if os.path.isfile(os.path.join(base, n, exe("clamscan"))):
            return os.path.join(base, n)
    return ""


def outdated():
    """The version DeltaPatcher unpacked here, when it knows a newer one (VERSION); else ''."""
    here = os.path.basename(own())
    return here if here != VERSION else ""


def system_one(name="clamscan"):
    """The system's own clamscan (or freshclam), or ''."""
    found = shutil.which(name)
    if found:
        return found
    places = [os.path.join(b, "ClamAV") for b in (os.environ.get("ProgramW6432"), os.environ.get("ProgramFiles")) if b] \
        if os.name == "nt" else [MAC] if on_mac() else []
    for place in places:
        if os.path.isfile(os.path.join(place, exe(name))):
            return os.path.join(place, exe(name))
    return ""


def signatures():
    return os.path.join(folder(), SIGNATURES)


def signed():
    """When the signatures here were last renewed (a time), or 0 when they are not all there."""
    base = signatures()
    for name in ("main", "daily"):
        if not any(os.path.isfile(os.path.join(base, name + ext)) for ext in (".cvd", ".cld")):
            return 0
    try:
        return os.path.getmtime(os.path.join(base, "renewed"))
    except OSError:
        return 1


def program(name):
    """How clamscan or freshclam is started, the one here first; [] when there is none."""
    found = os.path.join(own(), exe(name)) if own() else system_one(name)
    return [found] if found else []


def command():
    """How a scan is started, or [] when there is no ClamAV that can: the one here first, with its signatures."""
    if own() and not signed():
        found = system_one()
        return [found] if found else []
    scan = program("clamscan")
    return scan + ["--database=" + signatures()] if scan and signed() else scan


def environment(command):
    """The environment `command` (program(), command()) runs in. The one unpacked here finds its certificates and, on
    Linux, its libraries beside it: CVD_CERTS_DIR and not --cvdcertsdir, which freshclam does not hand on to its own test
    of new signatures. A system's must not find those, nor what a built DeltaPatcher carries for itself (PyInstaller sets
    LD_LIBRARY_PATH)."""
    env = dict(os.environ)
    ours = bool(own()) and os.path.dirname(command[0]) == own()
    if ours:
        env["CVD_CERTS_DIR"] = os.path.join(own(), "certs")
    if sys.platform.startswith("linux"):
        if getattr(sys, "frozen", False):
            before = env.pop("LD_LIBRARY_PATH_ORIG", None)
            env.pop("LD_LIBRARY_PATH", None)
            if before:
                env["LD_LIBRARY_PATH"] = before
        if ours:
            env["LD_LIBRARY_PATH"] = own()
    return env


def how_to():
    """How this system gets a ClamAV, in words."""
    if on_mac():
        return "brew install clamav, or in a terminal: deltapatcher clamav install"
    return "deltapatcher clamav install" if build() else "your package manager (Debian and Ubuntu: sudo apt install clamav)"


def status():
    here, when, system = own(), signed(), system_one()
    asset = build()
    return {"installed": bool(command()), "own": bool(here), "version": os.path.basename(here) if here else "",
            "newest": VERSION, "system": system, "signatures": int(when) if when > 1 else 0,
            # on macOS it takes the installer, which asks for a password: a terminal's work, not the app's
            "can_install": bool(asset) and not on_mac(), "download_bytes": asset[1] + SIGNATURE_BYTES if asset else 0, "how": how_to()}


# ---- fetching it ----------------------------------------------------------------------------------------------------

NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.+-]*")


def unpack(archive, out):
    """What scanning needs of ClamAV's build, into `out`, all in one folder: the two programs, their libraries, the
    certificates the signatures are checked with, and the licences the build has."""
    take = _from_deb if archive.endswith(".deb") else _from_zip
    total, links = 0, []
    try:
        for parts, size, source in take(archive):
            if isinstance(source, str):
                links.append((parts, source))
                continue
            total += size
            if size > MOST_FILE or total > MOST_ALL:
                raise ClamAVError("the ClamAV build is bigger than it should be: not used")
            path = os.path.join(out, *parts)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as b:
                shutil.copyfileobj(source, b)
            if parts[0] in PROGRAMS:
                os.chmod(path, 0o755)
    except (zipfile.BadZipFile, tarfile.TarError, EOFError, ValueError, NotImplementedError) as e:
        raise ClamAVError("the ClamAV build could not be unpacked: %s" % e)
    for (name,), to in links:                   # libclamav.so.12 is the name libclamav.so.12.1.0 is looked for by
        if NAME.fullmatch(to) and os.path.isfile(os.path.join(out, to)) and not os.path.exists(os.path.join(out, name)):
            os.replace(os.path.join(out, to), os.path.join(out, name))
    for name in PROGRAMS:
        if not os.path.isfile(os.path.join(out, name)):
            raise ClamAVError("the ClamAV build has no %s" % name)


PROGRAMS = (exe("clamscan"), exe("freshclam"))


def _from_zip(archive):
    """The Windows build: one folder with everything in it."""
    with zipfile.ZipFile(archive) as z:
        for i in z.infolist():
            parts = i.filename.split("/")[1:]
            if i.is_dir() or not parts or not all(NAME.fullmatch(p) for p in parts):
                continue
            if len(parts) == 1 and (parts[0].lower().endswith(".dll") or parts[0] in PROGRAMS + ("COPYING.txt", "README.md")) \
                    or len(parts) == 2 and parts[0] in ("certs", "COPYING"):
                with z.open(i) as f:
                    yield parts, i.file_size, f


def _from_deb(archive):
    """The Linux build: a Debian package (an ar archive) whose data.tar.gz has it under usr/local."""
    with open(archive, "rb") as f:
        if f.read(8) != b"!<arch>\n":
            raise ValueError("not a Debian package")
        while True:
            head = f.read(60)
            if len(head) < 60:
                raise ValueError("the package has no data")
            if head.startswith(b"data.tar.gz"):
                break
            size = int(head[48:58])
            f.seek(size + size % 2, os.SEEK_CUR)
        with tarfile.open(fileobj=f, mode="r|gz") as tar:
            for m in tar:
                where, name = os.path.split(m.name.lstrip("./"))
                if not NAME.fullmatch(name):
                    continue
                if where == "usr/local/bin" and name in PROGRAMS and m.isreg():
                    yield (name,), m.size, tar.extractfile(m)
                elif where == "usr/local/lib" and re.fullmatch(r"lib[a-z_]+\.so\.[0-9.]+", name):
                    if m.issym():
                        yield (name,), 0, m.linkname
                    elif m.isreg():
                        yield (name,), m.size, tar.extractfile(m)
                elif where == "usr/local/etc/certs" and m.isreg():
                    yield ("certs", name), m.size, tar.extractfile(m)


def install(log, progress=None, terminal=False):
    """Fetches ClamAV, unless the system has one, and its signatures. Safe to run again: what is there already is kept,
    and an older version goes. terminal: someone is there to give macOS's installer the password."""
    asset, base = build(), folder()
    place = os.path.join(base, VERSION)
    if own() != place and (own() or not system_one()):
        if not asset or on_mac() and not terminal:
            raise ClamAVError("DeltaPatcher cannot install ClamAV here by itself. Get it with %s" % how_to())
        name, size, sha = asset
        log("ClamAV %s comes from its makers (Cisco Talos), as a program of its own under the GNU GPL version 2: %s"
            % (VERSION, ADDRESS % (VERSION, name)))
        os.makedirs(base, exist_ok=True)
        for left in os.listdir(base):               # by a fetch that was cut off: DeltaPatcher was closed, say
            full = os.path.join(base, left)
            if left.startswith("fetch-") and time.time() - os.path.getmtime(full) > 3600:
                shutil.rmtree(full, ignore_errors=True)
        with tempfile.TemporaryDirectory(prefix="fetch-", dir=base) as tmp:
            try:
                archive = selfupdate.download({"name": name, "size": size, "sha256": sha, "url": ADDRESS % (VERSION, name)},
                                              tmp, progress)
            except selfupdate.UpdateCheckError as e:
                raise ClamAVError(str(e))
            if on_mac():
                _mac_installer(archive, log)
            else:
                new = os.path.join(tmp, "new")
                unpack(archive, new)
                shutil.rmtree(place, ignore_errors=True)
                os.replace(new, place)
                _starts(place)
    log("Fetching ClamAV's signatures")
    renew()
    if own() == place:
        for old in os.listdir(base):
            if old != VERSION and re.fullmatch(r"\d+\.\d+\.\d+", old):
                shutil.rmtree(os.path.join(base, old), ignore_errors=True)
    return status()


def _mac_installer(package, log):
    log("macOS installs it into /usr/local/clamav, and asks for your password")
    p = subprocess.run(["sudo", "installer", "-pkg", package, "-target", "/"])
    if p.returncode or not system_one():
        raise ClamAVError("macOS did not install ClamAV")


def _starts(place):
    """A build that does not run on this system (an older Linux) goes again."""
    scan = [os.path.join(place, exe("clamscan"))]
    try:
        p = subprocess.run(scan + ["--version"], stdin=subprocess.DEVNULL, timeout=60, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, creationflags=NOWINDOW, env=environment(scan))
        why = "" if p.returncode == 0 else p.stdout.decode("utf-8", "replace").strip()[:300] or "it ended with %d" % p.returncode
    except (OSError, subprocess.TimeoutExpired) as e:
        why = str(e)
    if why:
        shutil.rmtree(place, ignore_errors=True)
        raise ClamAVError("ClamAV's build does not run on this system (%s). Get it with your package manager instead (Debian "
                          "and Ubuntu: sudo apt install clamav)" % why)


def renew(timeout=900):
    """The newest signatures, by ClamAV's own freshclam, which checks who signed them. ClamAVError when it could not."""
    fresh = program("freshclam")
    if not fresh:
        raise ClamAVError("this system has clamscan without freshclam, which fetches its signatures (Debian and Ubuntu: sudo "
                          "apt install clamav-freshclam)" if system_one() else "ClamAV is not installed: %s" % how_to())
    base = signatures()
    os.makedirs(base, exist_ok=True)
    conf = os.path.join(base, "freshclam.conf")
    with open(conf, "w", encoding="utf-8", newline="\n") as f:
        f.write(SETTINGS)
        if hasattr(os, "geteuid") and os.geteuid() == 0:       # else it becomes the user clamav, who may not write here
            f.write("DatabaseOwner root\n")
    try:
        p = subprocess.run([*fresh, "--config-file=" + conf, "--datadir=" + base, "--stdout"], stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout, creationflags=NOWINDOW,
                           env=environment(fresh))
    except (OSError, subprocess.TimeoutExpired) as e:
        raise ClamAVError("ClamAV's signatures could not be fetched: %s" % e)
    if p.returncode or not signed():
        lines = [x.strip() for x in re.split(r"[\r\n]+", p.stdout.decode("utf-8", "replace")) if x.strip()]
        said = " ".join([x for x in lines if "ERROR" in x] or lines[-2:])
        raise ClamAVError("ClamAV's signatures could not be fetched: %s" % (said[:300] or "freshclam ended with %d" % p.returncode))
    with open(os.path.join(base, "renewed"), "w", encoding="ascii"):
        pass


def keep_fresh(log):
    """Before a scan: signatures a day old are renewed. One that fails is said, and the scan uses what is there."""
    if not signed() or time.time() - signed() < FRESH:
        return
    tried = os.path.join(signatures(), "tried")
    try:
        if time.time() - os.path.getmtime(tried) < AGAIN:
            return
    except OSError:
        pass
    try:
        with open(tried, "w", encoding="ascii"):
            pass
        renew(timeout=300)
    except (OSError, ClamAVError) as e:
        log("Warning: %s. The ones from %s are used" % (e, time.strftime("%Y-%m-%d", time.localtime(signed()))))


def remove():
    """Takes away what DeltaPatcher fetched, the program and the signatures; True when there was something. A ClamAV of
    the system stays."""
    base = folder()
    if not os.path.isdir(base):
        return False
    try:
        shutil.rmtree(base)
    except OSError as e:
        raise ClamAVError("ClamAV could not be removed: %s (is a check running?)" % (e.strerror or e))
    return True
