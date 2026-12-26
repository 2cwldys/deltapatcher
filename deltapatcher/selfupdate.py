"""DeltaPatcher's own updates: is a newer one out, and the file to download for this system.

The setting update_from says where they come from: the GitHub repository's (REPO) releases, or the newest build
of one of its branches. Releases are compared by number (0.2.0 < 0.3.0 < 0.10.0), never by file. A branch's builds
are compared by commit: every build carries the branch and the commit it was made from (_build.py, written by
tools/stamp_build.py), and GitHub says which of two commits is ahead. offer() is the one place that decides.
A downloaded file is checked against the SHA-256 GitHub gives for it, and its size, before anything uses it.

A branch's newest build is a pre-release tagged branch-<name> (tools/publish_branch.py makes it), which "latest
release" never means. Its text says the branch, the commit and the version.

What each system gets:
    the app, Windows        DeltaPatcher-<version>-setup.exe   (run it: it installs over the old one)
    the app, Windows zip    DeltaPatcher-<version>-windows-x64.zip
    the app, Linux          DeltaPatcher-<version>.AppImage    (it replaces the old AppImage)
    the app, macOS          DeltaPatcher-<version>-arm64.dmg   (opened: the app is dragged over the old one)
    the command line        deltapatcher-<version>-cli-windows-x64.exe, -linux-x64.tar.gz, -macos-arm64.tar.gz
A branch's files say which build they are after the version: DeltaPatcher-<version>-main-1a2b3c4-setup.exe.
"""

import hashlib
import json
import os
import platform
import re
import shutil
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

from . import REPO, USER_AGENT, __version__

API = os.environ.get("DELTAPATCHER_UPDATE_API", "https://api.github.com")      # tests point it elsewhere
CHECK_FILE = "update-check.json"
CHECK_EVERY = 24 * 3600
RELEASES = "releases"           # update_from: the releases, not a branch
BRANCH_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,99}$")
COMMIT_ID = re.compile(r"^[0-9a-f]{40}$")
# a version in a program's file name, with the branch's build after it when there is one: 0.4.0, 0.4.0-main-1a2b3c4
NAMED_VERSION = re.compile(r"(?<![0-9.])\d+\.\d+\.\d+(-[A-Za-z0-9._-]+?-[0-9a-f]{7}(?![A-Za-z0-9]))?(?!\.?\d)")
UPDATED = False                 # this program's file was replaced while it runs: what runs is no longer what is there


class UpdateCheckError(Exception):
    pass


def _stamp():
    """(branch, commit) this program was built from, each '' when not known. Only a built program has them: a
    _build.py left in the repository by a build says nothing about the source beside it."""
    if not getattr(sys, "frozen", False):
        return "", ""
    try:
        from . import _build
    except ImportError:
        return "", ""
    branch, commit = str(_build.BRANCH), str(_build.COMMIT)
    if not COMMIT_ID.match(commit):
        return "", ""
    return (branch if branch_problem(branch) == "" else ""), commit


def branch_problem(name):
    """Why `name` cannot be a branch to update from; '' when it can."""
    if not BRANCH_NAME.match(name) or ".." in name or "//" in name or "/." in name or name.endswith(("/", ".", ".lock")):
        return "a branch's name: letters, digits and . _ - / only, such as main"
    return ""


def setting(text):
    """update_from as it is used: '' (what this copy was built from), 'releases', or a branch's name. ValueError
    when it is none of them."""
    text = str(text or "").strip()
    if text.lower() == RELEASES:
        return RELEASES
    if text and branch_problem(text):
        raise ValueError("%s, %s, or empty" % (RELEASES, branch_problem(text)))
    return text


def branch_slug(branch):
    """The branch's name as it stands in a tag and in file names: feature/x is feature-x."""
    return re.sub(r"[^A-Za-z0-9._]+", "-", branch)


def branch_tag(branch):
    return "branch-" + branch_slug(branch)


def build_label(branch, commit):
    """What a branch build's files say after the version: main-1a2b3c4."""
    return "%s-%s" % (branch_slug(branch), commit[:7])


BRANCH, COMMIT = _stamp()


def numbers(version):
    """(major, minor, patch) of 'v1.2.3' or '1.2.3-beta'; None when it is not a version."""
    m = re.match(r"^v?(\d+)\.(\d+)\.(\d+)", str(version or "").strip())
    return tuple(int(x) for x in m.groups()) if m else None


def is_newer(latest, current=__version__):
    a, b = numbers(latest), numbers(current)
    return bool(a and b and a > b)


def system():
    """('windows' | 'linux' | 'macos', 'x64' | 'arm64')"""
    name = {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")
    machine = platform.machine().lower()
    return name, {"x86_64": "x64", "amd64": "x64", "aarch64": "arm64", "arm64": "arm64"}.get(machine, machine)


def _ask(what, timeout):
    """GitHub's answer about the repository, or None when it has no such thing."""
    req = urllib.request.Request("%s/repos/%s/%s" % (API, REPO, what),
                                 headers={"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            doc = json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise UpdateCheckError("GitHub answered %d %s" % (e.code, e.reason))
    except (OSError, ValueError) as e:
        raise UpdateCheckError("could not ask GitHub: %s" % e)
    if not isinstance(doc, dict):
        raise UpdateCheckError("GitHub's answer was not understood")
    return doc


def _release(doc):
    assets = []
    for a in doc.get("assets") or []:
        digest = str(a.get("digest") or "")
        assets.append({"name": a.get("name", ""), "url": a.get("browser_download_url", ""), "size": a.get("size", 0),
                       "sha256": digest[7:] if digest.startswith("sha256:") else ""})
    tag = str(doc.get("tag_name") or "")
    return {"version": tag.lstrip("v"), "tag": tag, "url": doc.get("html_url", ""), "notes": doc.get("body") or "",
            "assets": assets, "branch": "", "commit": "", "label": ""}


def latest(timeout=15):
    """The newest release: {version, tag, url, notes, assets: [{name, url, size, sha256}], branch, commit, label}
    (the last three are a branch build's, '' here), or None when the repository has no release yet."""
    doc = _ask("releases/latest", timeout)
    return _release(doc) if doc else None


def build_facts(text):
    """{Branch, Commit, Version, Run} from the text of a branch's pre-release: the first line of each."""
    facts = {}
    for key, value in re.findall(r"(?m)^(Branch|Commit|Version|Run): (\S+)\s*$", str(text or "")):
        facts.setdefault(key, value)
    return facts


def latest_build(branch, timeout=15):
    """The branch's newest build, like latest() gives a release, or None when none is published."""
    doc = _ask("releases/tags/" + urllib.parse.quote(branch_tag(branch), safe=""), timeout)
    if not doc:
        return None
    found, facts = _release(doc), build_facts(doc.get("body"))
    if facts.get("Branch") != branch:                       # another branch's name makes the same tag
        return None
    commit, version = facts.get("Commit", ""), facts.get("Version", "")
    if not COMMIT_ID.match(commit) or not re.match(r"^\d+\.\d+\.\d+$", version):
        raise UpdateCheckError("the build of %s does not say which commit it is" % branch)
    found.update(version=version, branch=branch, commit=commit, label=build_label(branch, commit))
    return found


def relation(base, head, timeout=15):
    """How the commit `head` stands to `base` (a commit or a tag): 'identical', 'ahead', 'behind' or 'diverged'; ''
    when GitHub does not have one of them. The second page leaves out the list of changed files."""
    doc = _ask("compare/%s...%s?per_page=1&page=2" % (urllib.parse.quote(base, safe=""), urllib.parse.quote(head, safe="")),
               timeout)
    return str(doc.get("status") or "") if doc else ""


def is_branch_build(timeout=15):
    """Whether this program is a branch's build rather than a release. A release's files come from a build of main
    too, so the branch alone does not say it: a commit its own version's release tag contains is that release."""
    return bool(BRANCH and COMMIT) and relation("v" + __version__, COMMIT, timeout) not in ("identical", "behind")


def named(branch, commit, version):
    """A build in a few characters: 'main 1a2b3c4', or a release's version."""
    return "%s %s" % (branch, commit[:7]) if branch and commit else version


def offer(update_from="", timeout=15):
    """What update_from ('' , 'releases' or a branch) offers this copy:

        newer     whether there is something to update to
        current   this copy, and
        latest    the newest one ('' when there is none), in words: '0.3.1', 'main 1a2b3c4'
        why       when nothing is offered although something else is out: the reason
        from      where it looked: 'releases' or the branch
        url, notes, found (latest()'s or latest_build()'s answer), source (this copy is a git clone, updated by git)
    """
    from . import sourcecopy
    chosen = setting(update_from)
    if chosen not in ("", RELEASES) and sourcecopy.root():
        return sourcecopy.offer(chosen, timeout)
    own_branch = is_branch_build(timeout) if chosen in ("", RELEASES) else False
    if chosen == "" and own_branch:
        answer = _branch_offer(BRANCH, timeout)
        if answer["found"] and not answer["unknown"]:
            return answer
    elif chosen not in ("", RELEASES):
        return _branch_offer(chosen, timeout)
    found = latest(timeout)
    out = _answer(RELEASES, found, named(BRANCH if own_branch else "", COMMIT, __version__))
    if found:
        out["newer"] = is_newer(found["version"])
        if own_branch and chosen == RELEASES and not out["newer"]:
            # from a branch back to the releases: the same number is the release this build came after; a lower one
            # would be a step back
            if numbers(found["version"]) == numbers(__version__):
                out["newer"] = True
            else:
                out["why"] = ("this build of %s is %s, and the newest release is %s: the next release from %s on is offered"
                              % (BRANCH, __version__, found["version"], __version__))
    return out


def _answer(where, found, current):
    return {"from": where, "found": found, "current": current, "newer": False, "why": "", "source": False, "unknown": False,
            "latest": named(found["branch"], found["commit"], found["version"]) if found else "",
            "url": found["url"] if found else "", "notes": found["notes"] if found else ""}


def _branch_offer(branch, timeout):
    """The branch's newest build against this copy. unknown: this copy's commit is not on GitHub."""
    found = latest_build(branch, timeout)
    out = _answer(branch, found, named(BRANCH, COMMIT, __version__))
    if not found:
        out["why"] = "no build of the branch %s is published" % branch
    elif COMMIT == found["commit"]:
        pass
    elif not COMMIT or (BRANCH and BRANCH != branch):       # not known what this is, or another branch: take it
        out["newer"] = True
    else:
        how = relation(COMMIT, found["commit"], timeout)
        out["newer"] = how in ("ahead", "diverged")
        if how == "behind":
            out["why"] = "this copy already has everything in the newest build of %s" % branch
        elif not how:
            out["unknown"] = True
            out["why"] = "this copy was built from a commit that is not on GitHub"
    return out


def build_name(name, version, label="", commit=""):
    """The program's file name for that version (and branch build): the version it carries is changed, or the commit
    this build is from when that is what it carries. A name with neither, such as deltapatcher-cli, stays."""
    new = version + ("-" + label if label else "")
    if NAMED_VERSION.search(name):
        return NAMED_VERSION.sub(lambda m: new, name, count=1)
    if COMMIT:
        return re.sub(r"(?<![A-Za-z0-9])%s(?![A-Za-z0-9])" % COMMIT[:7], lambda m: commit[:7] or version, name, count=1)
    return name


def own_name(name):
    """The name this version's own file has: another one than `name` when an older DeltaPatcher, which kept the name,
    put this one in its place."""
    m = NAMED_VERSION.search(name)
    return build_name(name, __version__, build_label(BRANCH, COMMIT) if m and m.group(1) and BRANCH and COMMIT else "") if m else name


def pick(assets, kind, version=None, label=""):
    """The asset for `kind`: 'cli', or the app as 'setup', 'zip', 'appimage' or 'dmg'; None when there is none for
    this system. version and label: the release's own, so only its own files count (no version: any)."""
    name, arch = system()
    number = (re.escape(version) if version else r"\d+\.\d+\.\d+") + (re.escape("-" + label) if label else "")
    wanted = {
        "cli": r"deltapatcher-%s-cli-%s-%s%s" % (number, name, arch, r"\.exe" if name == "windows" else r"\.tar\.gz"),
        "setup": r"DeltaPatcher-%s-setup\.exe" % number,
        "zip": r"DeltaPatcher-%s-windows-%s\.zip" % (number, arch),
        "appimage": r"DeltaPatcher-%s\.AppImage" % number,
        "dmg": r"DeltaPatcher-%s-%s\.dmg" % (number, arch),
    }[kind]
    for a in assets:
        if re.match("^" + wanted + "$", a["name"]):
            return a
    return None


def download(asset, folder=None, progress=None):
    """The asset, downloaded into `folder` (a temp folder by default) and checked; its path."""
    folder = folder or os.path.join(tempfile.gettempdir(), "deltapatcher-update")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, os.path.basename(asset["name"]))
    req = urllib.request.Request(asset["url"], headers={"User-Agent": USER_AGENT})
    h = hashlib.sha256()
    got = 0
    try:
        with urllib.request.urlopen(req, timeout=60) as r, open(path + ".part", "wb") as f:
            total = int(asset.get("size") or r.headers.get("Content-Length") or 0)
            while True:
                block = r.read(1 << 16)
                if not block:
                    break
                f.write(block)
                h.update(block)
                got += len(block)
                if progress:
                    progress(got, total, "downloading")
    except OSError as e:
        raise UpdateCheckError("the download of %s stopped: %s" % (asset["name"], e))
    if asset.get("size") and got != int(asset["size"]):
        os.remove(path + ".part")
        raise UpdateCheckError("%s arrived with %d bytes, not %d: not used" % (asset["name"], got, asset["size"]))
    if asset.get("sha256") and h.hexdigest() != asset["sha256"].lower():
        os.remove(path + ".part")
        raise UpdateCheckError("%s does not match the SHA-256 GitHub gives for it: not used" % asset["name"])
    os.replace(path + ".part", path)
    return path


def replace_running_program(new_file, program=None):
    """Put `new_file` where this program is. It is copied beside the program first (the download may be on
    another drive). Windows lets a running program be renamed but not replaced, so the old one becomes
    <name>.old, removed by the next start; elsewhere the file is simply replaced."""
    program = program or sys.executable
    beside = program + ".new"
    shutil.copyfile(new_file, beside)
    if os.name != "nt":
        shutil.copymode(program, beside)                   # it runs for whoever the program before it ran for
        os.replace(beside, program)
        return
    old = program + ".old"
    if os.path.exists(old):
        os.remove(old)
    os.replace(program, old)
    try:
        os.replace(beside, program)
    except OSError:
        os.replace(old, program)                           # put the running one back
        raise


def rename_program(name, program=None):
    """Give this program's file another name in its folder, and the scheduled backups that start it with it; its path.
    UpdateCheckError, and nothing is changed, when that name is taken or a backup's entry could not be changed."""
    from . import backup
    program = program or sys.executable
    new = os.path.join(os.path.dirname(program), name)
    if os.path.lexists(new):
        raise UpdateCheckError("there is a %s beside it already" % name)
    try:
        os.rename(program, new)
    except OSError as e:
        raise UpdateCheckError(e.strerror or str(e))
    try:
        backup.program_moved(program, new)
    except backup.BackupError as e:
        os.rename(new, program)
        raise UpdateCheckError("the scheduled backups start it by this name, and could not be changed: %s" % e)
    if os.path.exists(program + ".old"):                    # what Windows keeps until the next start: found by its name
        try:
            os.replace(program + ".old", new + ".old")
        except OSError:
            pass
    return new


def remove_leftover(program=None):
    """The <name>.old a Windows update left behind, now that it no longer runs."""
    old = (program or sys.executable) + ".old"
    if os.path.exists(old):
        try:
            os.remove(old)
        except OSError:
            pass


def cli_from(downloaded):
    """The command-line program itself: the .exe as downloaded, or deltapatcher-cli out of the .tar.gz."""
    if not downloaded.endswith(".tar.gz"):
        return downloaded
    with tarfile.open(downloaded, "r:gz") as tar:
        member = tar.getmember("deltapatcher-cli")
        data = tar.extractfile(member).read()
    out = downloaded[:-len(".tar.gz")] + ".new"
    with open(out, "wb") as f:
        f.write(data)
    return out


def cached_check(folder, enabled=True, update_from="", timeout=4):
    """{current, latest} when a newer DeltaPatcher is out, in offer()'s words, asked at most once a day (the answer is
    kept in `folder`; another setting, or another build of DeltaPatcher, asks again); None when there is none, or
    unknown, switched off or offline. Never raises: a notice must not stop anything."""
    if not enabled:
        return None
    path = os.path.join(folder, CHECK_FILE)
    about = {"from": str(update_from or ""), "build": "%s %s" % (__version__, COMMIT)}
    try:
        with open(path, "r", encoding="utf-8") as f:
            kept = json.load(f)
        if time.time() - float(kept.get("checked", 0)) < CHECK_EVERY and all(kept.get(k) == v for k, v in about.items()):
            return {"current": str(kept["current"]), "latest": str(kept["latest"])} if kept.get("newer") else None
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        pass
    try:
        found = offer(update_from, timeout=timeout)
    except (UpdateCheckError, ValueError):
        return None
    try:
        os.makedirs(folder, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(dict(about, checked=time.time(), newer=found["newer"], current=found["current"],
                           latest=found["latest"]), f)
    except OSError:
        pass
    return {"current": found["current"], "latest": found["latest"]} if found["newer"] else None
