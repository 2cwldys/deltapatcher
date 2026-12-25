"""A branch's newest build, published for the DeltaPatchers that follow the branch (the Builds workflow runs it).

    python tools/publish_branch.py --repo OWNER/NAME --branch main --commit ID --run 142 FOLDER

FOLDER holds every system's release files (dist/release/ of each build). They are published as a pre-release tagged
branch-<name>, never as the latest release, under names that say the build after the version:
DeltaPatcher-1.2.3-main-1a2b3c4-setup.exe. Its text says the branch, commit, version and run, which is what
deltapatcher/selfupdate.py reads.

The new files go up first, then the text names them, then the tag moves, then the old files go: whoever asks in
between is given a whole build, the old one or the new one. A run older than the published one changes nothing.
Needs GitHub's gh, signed in (GH_TOKEN).
"""

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from deltapatcher import __version__  # noqa: E402
from deltapatcher.selfupdate import COMMIT_ID, branch_problem, branch_tag, build_facts, build_label, RELEASES  # noqa: E402

SYSTEMS = ("windows", "linux", "macos")
TEXT = """The newest build of the branch `%(branch)s`, made after its tests passed. It is newer than a release and less tested.

To follow this branch, choose it in DeltaPatcher: Settings, **Updates come from**, or
`deltapatcher config set update_from=%(branch)s`. To go back: `update_from=releases`.

```
Branch: %(branch)s
Commit: %(commit)s
Version: %(version)s
Run: %(run)d
```
"""


def gh(*args):
    """(exit code, output, what went wrong)"""
    r = subprocess.run(["gh"] + list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace").strip()


def must(*args):
    code, out, wrong = gh(*args)
    if code:
        sys.exit("gh %s failed: %s" % (" ".join(args[:2]), wrong or out or code))
    return out


def published(repo, tag):
    """The pre-release as GitHub has it, or None. Anything but "there is none" stops: never published over blindly."""
    code, out, wrong = gh("api", "repos/%s/releases/tags/%s" % (repo, tag))
    if code == 0:
        return json.loads(out)
    if "HTTP 404" in wrong:
        return None
    sys.exit("could not ask GitHub for %s: %s" % (tag, wrong or code))


def labelled(name, version, label):
    """A release file's name with the build after the version; None when it is no release file of this version."""
    m = re.match(r"^((?:DeltaPatcher|deltapatcher)-%s)([-.].+)$" % re.escape(version), name)
    return "%s-%s%s" % (m.group(1), label, m.group(2)) if m else None


def gather(folder, version, label):
    """Every file in `folder` renamed for this build, their paths. All three systems have to be there."""
    names = sorted(n for n in os.listdir(folder) if os.path.isfile(os.path.join(folder, n)))
    missing = [s for s in SYSTEMS if not any("-cli-%s-" % s in n for n in names)]
    if missing:
        sys.exit("no files for %s in %s: nothing was published" % (", ".join(missing), folder))
    odd = [n for n in names if not labelled(n, version, label)]
    if odd:
        sys.exit("not release files of %s: %s" % (version, ", ".join(odd)))
    out = []
    for n in names:
        new = os.path.join(folder, labelled(n, version, label))
        os.replace(os.path.join(folder, n), new)
        out.append(new)
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description="publish a branch's newest build")
    p.add_argument("--repo", required=True)
    p.add_argument("--branch", required=True)
    p.add_argument("--commit", required=True)
    p.add_argument("--run", required=True, type=int)
    p.add_argument("folder")
    a = p.parse_args(argv)
    if branch_problem(a.branch) or a.branch.lower() == RELEASES:
        sys.exit("DeltaPatchers cannot follow a branch called %s" % a.branch)
    if not COMMIT_ID.match(a.commit):
        sys.exit("not a whole commit id: %s" % a.commit)

    tag = branch_tag(a.branch)
    there = published(a.repo, tag)
    if there:
        facts = build_facts(there.get("body"))
        if facts.get("Branch") != a.branch:
            sys.exit("%s is already the build of the branch %s: rename one of them" % (tag, facts.get("Branch") or "(not said)"))
        if int(facts.get("Run", "0") if facts.get("Run", "0").isdigit() else 0) > a.run:
            print("%s already has the build of a newer run: nothing changed" % tag)
            return
    files = gather(a.folder, __version__, build_label(a.branch, a.commit))
    title = "%s, newest build (%s, %s)" % (a.branch, __version__, a.commit[:7])
    fd, notes = tempfile.mkstemp(suffix=".md")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(TEXT % {"branch": a.branch, "commit": a.commit, "version": __version__, "run": a.run})
        about = ["--repo", a.repo, "--title", title, "--notes-file", notes, "--prerelease", "--latest=false"]
        if not there:
            # gh makes it a draft, uploads, and only then publishes it
            must("release", "create", tag, *(files + about + ["--target", a.commit]))
        else:
            must("release", "upload", tag, *(files + ["--clobber", "--repo", a.repo]))
            must("release", "edit", tag, *about)
    finally:
        os.remove(notes)
    if there:
        # the tag only shows where the build is from (its text says it to DeltaPatcher): no reason to fail
        code, _out, wrong = gh("api", "-X", "PATCH", "repos/%s/git/refs/tags/%s" % (a.repo, tag), "-f", "sha=" + a.commit,
                               "-F", "force=true")
        if code:
            print("warning: the tag %s was not moved: %s" % (tag, wrong))
        new = {os.path.basename(f) for f in files}
        for name in [x["name"] for x in there.get("assets") or [] if x["name"] not in new]:
            must("release", "delete-asset", tag, name, "--yes", "--repo", a.repo)
    print("%s: %s, %d files" % (tag, title, len(files)))


if __name__ == "__main__":
    main()
