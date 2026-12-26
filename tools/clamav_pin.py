"""Moves DeltaPatcher to another ClamAV release: the submodule tools/submodules/clamav, and in deltapatcher/clamav.py
the version, its commit, and the name, size and SHA-256 of the builds `deltapatcher clamav install` fetches.

    python tools/clamav_pin.py            say which release is pinned and which is the newest
    python tools/clamav_pin.py 1.5.5      pin that one, then look at the change, run the tests and commit both files
"""

import json
import os
import re
import subprocess
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILE = os.path.join(ROOT, "deltapatcher", "clamav.py")
SUB = os.path.join(ROOT, "tools", "submodules", "clamav")
API = "https://api.github.com/repos/Cisco-Talos/clamav/releases/"
BUILDS = {"windows-x64": "clamav-%s.win.x64.zip", "windows-arm64": "clamav-%s.win.arm64.zip",
          "linux-x64": "clamav-%s.linux.x86_64.deb", "linux-arm64": "clamav-%s.linux.aarch64.deb",
          "macos-x64": "clamav-%s.macos.universal.pkg", "macos-arm64": "clamav-%s.macos.universal.pkg"}


def ask(path):
    req = urllib.request.Request(API + path, headers={"User-Agent": "deltapatcher", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def git(*args):
    return subprocess.run(["git", "-C", SUB, *args], check=True, capture_output=True, text=True).stdout.strip()


def main(argv):
    with open(FILE, "r", encoding="utf-8", newline="") as f:
        text = f.read()
    if not argv:
        print("pinned: %s\nnewest: %s" % (re.search(r'^VERSION = "(.+)"', text, re.M)[1], ask("latest")["tag_name"].replace("clamav-", "")))
        return 0
    version = argv[0]
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise SystemExit("a version, such as 1.5.5")
    assets = {a["name"]: a for a in ask("tags/clamav-" + version)["assets"]}
    rows = []
    for system, name in BUILDS.items():
        a = assets[name % version]
        kind, _, sha = (a.get("digest") or "").partition(":")
        if kind != "sha256" or not re.fullmatch(r"[0-9a-f]{64}", sha):
            raise SystemExit("GitHub gives no SHA-256 for %s" % a["name"])
        rows.append('    "%s": ("%s", %d,\n        "%s"),' % (system, a["name"], a["size"], sha))
    if not os.path.exists(os.path.join(SUB, ".git")):       # .gitmodules leaves it out of a clone (update = none)
        subprocess.run(["git", "-C", ROOT, "submodule", "update", "--init", "--checkout", "--depth", "1", "tools/submodules/clamav"], check=True)
    git("fetch", "-q", "--depth", "1", "origin", "tag", "clamav-" + version)
    git("checkout", "-q", "clamav-" + version)
    nl = "\r\n" if "\r\n" in text else "\n"
    text = re.sub(r'^VERSION = ".*"', 'VERSION = "%s"' % version, text, count=1, flags=re.M)
    text = re.sub(r'^COMMIT = ".*"', 'COMMIT = "%s"' % git("rev-parse", "HEAD"), text, count=1, flags=re.M)
    text = re.sub(r"^BUILDS = \{.*?^\}", lambda _: "BUILDS = {" + nl + nl.join(rows).replace("\n", nl).replace("\r\r", "\r") + nl + "}", text, count=1, flags=re.M | re.S)
    with open(FILE, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    print("pinned: ClamAV %s, %s" % (version, git("rev-parse", "--short", "HEAD")))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
