"""DeltaPatcher's version: set it, show it, check it.

    python tools/version.py 1.4.2            set the version to 1.4.2, everywhere it is written
    python tools/version.py                  the version, and a check that every place agrees
    python tools/version.py patch            or minor, or major: the next one (0.2.0 -> 0.2.1, 0.3.0, 1.0.0)
    python tools/version.py --text           the check, and the text of this version's release must be written:
                                             packaging/releases/1.4.2.md (the Builds workflow)

A bump also starts that text, in the form every release has. Once it is written and pushed to main, the Builds workflow
makes the release by itself.

The version lives in deltapatcher/__init__.py (__version__); pyproject.toml reads it from there. The app's
app/package.json and app/package-lock.json carry a copy, because electron-builder names the app's files
after it: a bump writes all three, and the check fails when they differ.
"""

import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INIT = os.path.join(ROOT, "deltapatcher", "__init__.py")
PACKAGE = os.path.join(ROOT, "app", "package.json")
LOCK = os.path.join(ROOT, "app", "package-lock.json")
VERSION = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
INIT_LINE = re.compile(r'^(__version__ = ")([^"]*)(")', re.M)
# package.json's own version, and package-lock.json's two copies of it (the top, and packages[""])
PACKAGE_LINE = re.compile(r'^(  "version": ")([^"]*)(")', re.M)
LOCK_ROOT_PACKAGE = re.compile(r'^(    "": \{\r?\n(?:      .*\r?\n)*?      "version": ")([^"]*)(")', re.M)


def read(path):
    with open(path, "rb") as f:
        return f.read().decode("utf-8")


def write(path, text):
    with open(path, "wb") as f:           # bytes: each file keeps its own line endings
        f.write(text.encode("utf-8"))


def current():
    m = INIT_LINE.search(read(INIT))
    if not m:
        sys.exit("no __version__ = \"...\" line in %s" % INIT)
    return m.group(2)


def copies():
    """Every place that carries the version, and what it says."""
    lock = json.loads(read(LOCK))
    return {
        "deltapatcher/__init__.py": current(),
        "app/package.json": json.loads(read(PACKAGE)).get("version"),
        "app/package-lock.json": lock.get("version"),
        "app/package-lock.json (packages \"\")": lock.get("packages", {}).get("", {}).get("version"),
    }


def bumped(version, how):
    m = VERSION.match(version)
    if not m:
        sys.exit("%s is not a version like 1.2.3" % version)
    major, minor, patch = (int(x) for x in m.groups())
    if how == "major":
        return "%d.0.0" % (major + 1)
    if how == "minor":
        return "%d.%d.0" % (major, minor + 1)
    if how == "patch":
        return "%d.%d.%d" % (major, minor, patch + 1)
    new = how[1:] if how.startswith("v") else how
    if not VERSION.match(new):
        sys.exit("give patch, minor, major or a version like 1.2.3 (not %s)" % how)
    return new


def set_version(new):
    for path, pattern, count in ((INIT, INIT_LINE, 1), (PACKAGE, PACKAGE_LINE, 1), (LOCK, PACKAGE_LINE, 1),
                                 (LOCK, LOCK_ROOT_PACKAGE, 1)):
        text = read(path)
        text, n = pattern.subn(lambda m: m.group(1) + new + m.group(3), text, count=count)
        if n != 1:
            sys.exit("could not find the version in %s" % path)
        write(path, text)


# what every release's text has around what is new; the check refuses it until TO_WRITE is replaced
TO_WRITE = "WRITE WHAT IS NEW HERE"
TEXT = """<img width="64" height="64" alt="logo" src="https://github.com/user-attachments/assets/e1e2adc6-f136-4efc-9d89-2d443c8d9086" />

### **v%(new)s**

Fully functional, self contained Python engine with a TypeScript and JavaScript Electron front end.

You can serve files locally, or set them up on a VPS automatically, and serve updates.
Players only download what changed, and every file is checked by its SHA-256.

</br>

> - %(to_write)s

**Full Changelog**: https://github.com/2cwldys/deltapatcher/compare/v%(old)s...v%(new)s

<img width="1024" height="576" alt="social-preview" src="https://github.com/user-attachments/assets/3ca7155d-d118-4836-8447-47ee97529620" />
"""


def notes(version):
    """The text of a version's release on GitHub."""
    return os.path.join(ROOT, "packaging", "releases", version + ".md")


def check(text=False):
    found = copies()
    version = found["deltapatcher/__init__.py"]
    wrong = {k: v for k, v in found.items() if v != version}
    for k, v in sorted(wrong.items()):
        print("  %s says %s" % (k, v))
    if wrong:
        sys.exit("the version differs from deltapatcher/__init__.py (%s): run  python tools/version.py %s"
                 % (version, version))
    if text and (not os.path.isfile(notes(version)) or TO_WRITE in read(notes(version))):
        sys.exit("write the release's text first: packaging/releases/%s.md" % version)
    return version


def main(argv):
    if argv == ["--text"]:
        print("DeltaPatcher %s" % check(text=True))
        return
    if not argv:
        print("DeltaPatcher %s (every copy agrees)" % check())
        return
    old = check()
    new = bumped(old, argv[0])
    set_version(new)
    check()
    print("DeltaPatcher %s -> %s: deltapatcher/__init__.py, app/package.json, app/package-lock.json" % (old, new))
    if not os.path.exists(notes(new)):
        write(notes(new), TEXT % {"new": new, "old": old, "to_write": TO_WRITE})
    print("Say what is new in packaging/releases/%s.md, then commit and push to main: Builds makes the release." % new)


if __name__ == "__main__":
    main(sys.argv[1:])
